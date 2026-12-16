"""The tool used to be called Zeus-Agent. What it left on disk and in the environment is adopted under the new name, once, without losing anything:

  * `ZEUS_*` environment variables are read as `SUVAI_*` (an explicit `SUVAI_*` wins);
  * `~/.local/share/zeus` (and `zeus.db`, `zeus.log` inside it) becomes `~/.local/share/suvai`; `~/.zeus` becomes `~/.suvai`;
  * `<project>/.zeus` becomes `<project>/.suvai`.

A folder is moved only when the new one does not exist; if both exist the old one is left alone (nothing is merged or overwritten). Every step is a rename of a folder or file on the same disk,
and a failure is ignored (the old name simply stays unused)."""
from __future__ import annotations

import os
from pathlib import Path

_done: set[str] = set()


def adopt_env(env=None) -> None:
    env = os.environ if env is None else env
    for k in [k for k in env if k.startswith("ZEUS_")]:
        env.setdefault("SUVAI_" + k[5:], env[k])


def _move(old: Path, new: Path) -> bool:
    try:
        if old.exists() and not new.exists():
            new.parent.mkdir(parents=True, exist_ok=True)
            old.rename(new)
            return True
    except OSError:
        pass
    return False


def _move_dir(old: Path, new: Path) -> bool:
    """A folder to its new name. If the new one already exists only because the launcher started a log in it (no database yet), the old contents are moved in beside it."""
    if not old.is_dir():
        return False
    if not new.exists():
        return _move(old, new)
    if (new / "suvai.db").exists():
        return False
    for child in list(old.iterdir()):
        _move(child, new / child.name)
    try:
        old.rmdir()
    except OSError:
        pass
    return True


def move_project(path: str | os.PathLike) -> bool:
    """`<path>/.zeus` -> `<path>/.suvai`, once per process per folder."""
    key = str(path)
    if key in _done:
        return False
    _done.add(key)
    return _move(Path(path) / ".zeus", Path(path) / ".suvai")


def move_tool_folders(data_dir: Path, home: Path | None = None) -> None:
    """The tool's data folder and home folder. Only the default places are moved: a folder named by an environment variable is the user's own choice."""
    user = Path.home()
    if data_dir == user / ".local" / "share" / "suvai":
        old = user / ".local" / "share" / "zeus"
        if _move_dir(old, data_dir):
            for suffix in ("", "-wal", "-shm"):
                _move(data_dir / f"zeus.db{suffix}", data_dir / f"suvai.db{suffix}")
            _move(data_dir / "zeus.log", data_dir / "suvai.log")
    if home is not None and home == user / ".suvai":
        _move(user / ".zeus", home)
