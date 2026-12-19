import asyncio

import pytest

from app.system import ollama_update as ou


def test_version_compare():
    assert ou.is_newer("0.41.0", "0.40.21")
    assert ou.is_newer("v1.0.0", "0.99.9")
    assert not ou.is_newer("0.40.21", "0.40.21")
    assert not ou.is_newer("0.40.0", "0.40.21")
    assert not ou.is_newer(None, "0.40.21") and not ou.is_newer("0.41.0", None)
    assert ou.is_newer("0.41.0", "0.41.0-rc1") is False


def test_remote_ollama_cannot_auto_update(monkeypatch):
    monkeypatch.setattr(ou.sys, "platform", "linux")
    assert "another computer" in ou.auto_update_blocker("http://10.0.0.5:11434")
    monkeypatch.setattr(ou.sys, "platform", "darwin")
    assert "Linux only" in ou.auto_update_blocker("http://localhost:11434")


class Prov:
    def __init__(self, version="0.40.21"):
        self.version = version

    async def status(self):
        return {"connected": True, "version": self.version, "endpoint": "http://localhost:11434"}


def test_check_reports_update(monkeypatch):
    u = ou.OllamaUpdater()

    async def latest(force=False):
        return "0.41.0"
    monkeypatch.setattr(u, "latest", latest)
    monkeypatch.setattr(ou, "auto_update_blocker", lambda e: None)
    info = asyncio.run(u.check(Prov()))
    assert info["update_available"] and info["can_auto_update"] and info["latest"] == "0.41.0"
    assert not asyncio.run(u.check(Prov("0.41.0")))["update_available"]


def test_update_endpoint_needs_approval(monkeypatch):
    from fastapi.testclient import TestClient
    from app.api.main import create_app
    c = TestClient(create_app(":memory:"))
    assert c.post("/api/ollama/update", json={}).status_code == 400
    assert c.post("/api/ollama/update", json={"approve": "yes"}).status_code == 400


def test_update_check_can_be_switched_off(monkeypatch):
    monkeypatch.setenv("SUVAI_NO_OLLAMA_UPDATE_CHECK", "1")
    assert asyncio.run(ou.OllamaUpdater().latest(force=True)) is None


def test_installer_output_with_carriage_returns_and_no_newlines(monkeypatch, tmp_path):
    """curl's progress bar writes hundreds of KB with only \\r: reading it must not raise 'chunk exceed the limit'."""
    script = tmp_path / "install.sh"
    script.write_text("python3 -c \"import sys; sys.stdout.write(('#' * 200 + '\\\\r') * 2000 + 'Installing Ollama\\\\n')\"\n")

    class Resp:
        content = script.read_bytes()
        def raise_for_status(self): pass

    class Client:
        def __init__(self, *a, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): pass
        async def get(self, url): return Resp()

    monkeypatch.setattr(ou.httpx, "AsyncClient", Client)
    monkeypatch.setattr(ou.os, "geteuid", lambda: 0)
    u = ou.OllamaUpdater()
    asyncio.run(u._run(Prov()))
    assert u.job["state"] == "done", u.job


def test_progress_bar_line_becomes_a_percent(monkeypatch, tmp_path):
    seen = []
    script = tmp_path / "install.sh"
    script.write_text("printf '######### 45.5%%\\r################ 91.0%%\\r\\n>>> Installing\\n'\n")

    class Resp:
        content = script.read_bytes()
        def raise_for_status(self): pass

    class Client:
        def __init__(self, *a, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): pass
        async def get(self, url): return Resp()

    monkeypatch.setattr(ou.httpx, "AsyncClient", Client)
    monkeypatch.setattr(ou.os, "geteuid", lambda: 0)
    u = ou.OllamaUpdater()

    class P(Prov):
        async def status(self_):
            seen.append(dict(u.job))
            return await Prov.status(self_)
    asyncio.run(u._run(P()))
    assert u.job["state"] == "done" and u.job["percent"] is None
    assert "#" not in u.job["message"]
