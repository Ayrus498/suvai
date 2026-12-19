"""Models this computer cannot run. Ollama's MLX builds need Apple-silicon macOS; anywhere else the pull fails with "requires MLX support".

Two sources: a tag that names MLX is refused up front on a non-macOS host, and a pull that failed with the MLX error is remembered (settings key
`incompatible_models`) so the Download button stays disabled for that exact tag, also for tags the name does not give away (e.g. an `nvfp4` build).
"""
from __future__ import annotations

import json
import re
import sys

KEY = "incompatible_models"
MLX_ERROR = re.compile(r"MLX", re.I)
MLX_TAG = re.compile(r"(?:^|[-_:.])mlx(?:$|[-_:.])", re.I)


def host_os() -> str:
    return "macOS" if sys.platform == "darwin" else "Windows" if sys.platform.startswith("win") else "Linux"


def reason() -> str:
    return f"Not compatible with this computer: it needs the MLX runtime, which Ollama only provides on Apple-silicon Macs (this one runs {host_os()})."


def static_reason(tag: str) -> str | None:
    return reason() if sys.platform != "darwin" and MLX_TAG.search(tag or "") else None


def learned(db) -> dict[str, str]:
    try:
        d = json.loads(db.get_setting(KEY) or "{}")
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def remember(db, tag: str) -> None:
    d = learned(db)
    d[tag] = reason()
    db.set_setting(KEY, json.dumps(d))


def why_not(db, tag: str) -> str | None:
    return static_reason(tag) or learned(db).get(tag)
