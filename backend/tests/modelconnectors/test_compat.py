import asyncio

from app.core.database import Database
from app.modelconnectors import compat
from app.modelconnectors.base import ConnectorError
from app.modelconnectors.downloads import DownloadManager


def test_mlx_named_tags_are_refused_off_macos(monkeypatch):
    monkeypatch.setattr(compat.sys, "platform", "linux")
    assert "MLX" in compat.static_reason("inkling-2-mini:26b-a5b-mlx-bf16")
    assert compat.static_reason("gpt-oss:20b") is None and compat.static_reason("qwen3:8b") is None
    monkeypatch.setattr(compat.sys, "platform", "darwin")
    assert compat.static_reason("inkling-2-mini:26b-a5b-mlx-bf16") is None


class MlxProvider:
    base_url = "http://fake"

    async def pull_stream(self, model):
        raise ConnectorError("this model requires MLX support, but the MLX runtime is not available")
        yield {}


def test_failed_mlx_pull_is_remembered_and_blocks_the_tag(tmp_path, monkeypatch):
    monkeypatch.setattr(compat.sys, "platform", "linux")
    db = Database(str(tmp_path / "t.db"))
    dm = DownloadManager(db)
    tag = "inkling-2-mini:26b-a5b-dflash2-nvfp4"

    async def go():
        row = dm.start(MlxProvider(), tag)
        await dm.tasks[row["id"]]
        return dm.list()[0]
    row = asyncio.run(go())
    assert row["status"] == "failed" and row["error"].startswith("Not compatible with this computer")
    assert tag in compat.learned(db) and compat.why_not(db, tag)
    assert compat.why_not(db, "qwen3:8b") is None


def test_pull_endpoint_refuses_a_blocked_tag(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from app.api.main import create_app
    monkeypatch.setattr(compat.sys, "platform", "linux")
    c = TestClient(create_app(str(tmp_path / "a.db")))
    r = c.post("/api/ollama/pull", json={"model": "x:7b-mlx-bf16"})
    assert r.status_code == 409 and "MLX" in r.json()["detail"]
    ov = c.get("/api/ollama/overview").json()
    assert ov["platform"] == "Linux" and ov["incompatible"] == {}
