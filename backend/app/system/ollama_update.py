"""Check whether a newer Ollama exists and, only after the user approved in the app, install it with Ollama's official install script.

Only the public GitHub releases API and ollama.com are contacted; nothing about the user or the project is sent. Installing needs administrator rights, so
it runs through `pkexec` (a system password prompt) unless the backend already runs as root. On Windows/macOS or for a remote Ollama there is no
auto-update: the app shows the download page instead.
"""
from __future__ import annotations

import asyncio
import os
import re
import shutil
import sys
import tempfile
import time
from urllib.parse import urlparse

import httpx

RELEASES_URL = "https://api.github.com/repos/ollama/ollama/releases/latest"
INSTALL_SCRIPT_URL = "https://ollama.com/install.sh"
DOWNLOAD_PAGE = "https://ollama.com/download"
CACHE_SECONDS = 6 * 3600


def parse_version(v: str | None) -> tuple[int, ...] | None:
    m = re.match(r"^v?(\d+)\.(\d+)\.(\d+)", (v or "").strip())
    return tuple(int(x) for x in m.groups()) if m else None


def is_newer(latest: str | None, current: str | None) -> bool:
    a, b = parse_version(latest), parse_version(current)
    return bool(a and b and a > b)


def is_local(endpoint: str) -> bool:
    try:
        return (urlparse(endpoint).hostname or "") in ("localhost", "127.0.0.1", "::1")
    except ValueError:
        return False


def auto_update_blocker(endpoint: str) -> str | None:
    """Why this machine cannot be updated from inside the app (None when it can)."""
    if not sys.platform.startswith("linux"):
        return "Automatic update is available on Linux only. Download the new version from ollama.com/download."
    if not is_local(endpoint):
        return "Ollama runs on another computer, so it has to be updated there."
    if hasattr(os, "geteuid") and os.geteuid() != 0 and not shutil.which("pkexec"):
        return "Updating needs administrator rights and `pkexec` is not installed. Run: curl -fsSL https://ollama.com/install.sh | sh"
    return None


class OllamaUpdater:
    def __init__(self):
        self._latest: tuple[float, str | None] | None = None
        self.job: dict = {"state": "idle", "message": "", "version": None, "started": None, "percent": None}
        self._task: asyncio.Task | None = None

    async def latest(self, force: bool = False) -> str | None:
        if os.environ.get("SUVAI_NO_OLLAMA_UPDATE_CHECK"):          # tests and offline installs: never contact GitHub, never offer an update
            return None
        if self._latest and not force and time.time() - self._latest[0] < CACHE_SECONDS:
            return self._latest[1]
        tag = None
        try:
            async with httpx.AsyncClient(timeout=6.0, headers={"Accept": "application/vnd.github+json", "User-Agent": "suvai-agent"}) as c:
                r = await c.get(RELEASES_URL)
                r.raise_for_status()
                tag = str(r.json().get("tag_name") or "").lstrip("v") or None
        except Exception:
            tag = None                            # offline or rate limited: just no banner
        self._latest = (time.time(), tag)
        return tag

    async def check(self, provider, force: bool = False) -> dict:
        st = await provider.status()
        current = st.get("version") if st.get("connected") else None
        latest = await self.latest(force)
        blocker = auto_update_blocker(st["endpoint"])
        return {"connected": bool(st.get("connected")), "current": current, "latest": latest, "update_available": is_newer(latest, current),
                "can_auto_update": blocker is None, "blocker": blocker, "download_url": DOWNLOAD_PAGE,
                "command": "curl -fsSL https://ollama.com/install.sh | sh", "job": self.job}

    def start(self, provider) -> dict:
        if self._task and not self._task.done():
            return self.job
        self.job = {"state": "running", "message": "Downloading the installer…", "version": None, "started": time.time(), "percent": None}
        self._task = asyncio.create_task(self._run(provider))
        return self.job

    async def _run(self, provider) -> None:
        j = self.job
        path = None
        try:
            async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as c:
                r = await c.get(INSTALL_SCRIPT_URL)
                r.raise_for_status()
            fd, path = tempfile.mkstemp(prefix="ollama-install-", suffix=".sh")
            with os.fdopen(fd, "wb") as f:
                f.write(r.content)
            cmd = ["sh", path] if os.geteuid() == 0 else ["pkexec", "sh", path]
            j["message"] = "Installing. Approve the system password prompt…" if cmd[0] == "pkexec" else "Installing…"
            proc = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
            tail: list[str] = []
            assert proc.stdout is not None
            buf = ""
            while True:                              # the installer's progress bars use \r and no newline: read chunks, not lines
                chunk = await proc.stdout.read(4096)
                if not chunk:
                    break
                buf = (buf + chunk.decode("utf-8", "replace"))[-2000:]
                parts = re.split(r"[\r\n]+", buf)
                buf = parts[-1]
                for line in (x.strip() for x in parts[:-1]):
                    if line:
                        tail = (tail + [line])[-6:]
                        m = re.search(r"(\d{1,3}(?:\.\d+)?)\s*%", line)
                        if m:                                    # curl's "#### 91.0%" bar: keep the number, the app draws its own bar
                            j["percent"] = min(100.0, float(m.group(1)))
                            j["message"] = "Downloading Ollama…"
                        else:
                            j["percent"] = None
                            j["message"] = re.sub(r"[#=]{3,}", "", line).strip()[:160] or j["message"]
            code = await asyncio.wait_for(proc.wait(), 600)
            if code != 0:
                j.update(state="failed", message=("Update cancelled or failed: " + " ".join(tail[-2:]))[:300])
                return
            j["percent"] = None
            j["message"] = "Restarting Ollama…"
            for _ in range(40):                    # the installer restarts the service; wait for it to answer with the new version
                st = await provider.status()
                if st.get("connected"):
                    j.update(state="done", version=st.get("version"), message=f"Ollama {st.get('version')} is ready.")
                    return
                await asyncio.sleep(1.5)
            j.update(state="done", message="Installed. Start Ollama again (ollama serve) if it is not running.")
        except asyncio.TimeoutError:
            j.update(state="failed", message="The update took too long and was stopped.")
        except Exception as e:
            j.update(state="failed", message=f"{type(e).__name__}: {e}"[:300])
        finally:
            if path:
                try:
                    os.unlink(path)
                except OSError:
                    pass
