from pathlib import Path

from app.core import legacy


def test_env_old_names_are_read_and_new_names_win():
    env = {"ZEUS_PORT": "1", "ZEUS_HOST": "h", "SUVAI_HOST": "new"}
    legacy.adopt_env(env)
    assert env["SUVAI_PORT"] == "1" and env["SUVAI_HOST"] == "new"


def test_project_folder_is_renamed_once_and_never_overwritten(tmp_path):
    (tmp_path / ".zeus").mkdir()
    (tmp_path / ".zeus" / "memory.md").write_text("m")
    assert legacy.move_project(tmp_path) is True
    assert (tmp_path / ".suvai" / "memory.md").read_text() == "m" and not (tmp_path / ".zeus").exists()
    both = tmp_path / "b"
    (both / ".zeus").mkdir(parents=True)
    (both / ".suvai").mkdir()
    assert legacy.move_project(both) is False and (both / ".zeus").is_dir()


def test_tool_folders_move_with_database_and_log(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    old = tmp_path / ".local/share/zeus"
    old.mkdir(parents=True)
    (old / "zeus.db").write_text("db")
    (old / "zeus.log").write_text("log")
    (tmp_path / ".zeus").mkdir()
    (tmp_path / ".zeus" / "settings.json").write_text("{}")
    new = tmp_path / ".local/share/suvai"
    new.mkdir()
    (new / "suvai.log").write_text("launcher")       # the launcher got there first
    legacy.move_tool_folders(new, tmp_path / ".suvai")
    assert (new / "suvai.db").read_text() == "db" and not old.exists()
    assert (tmp_path / ".suvai" / "settings.json").is_file() and not (tmp_path / ".zeus").exists()
