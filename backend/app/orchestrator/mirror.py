"""A copy of every multi-agent plan in the SQLite database: the plan, its tasks, and an event for each change of a task's status (the agent activity). The files in `<project>/.suvai/` stay the source of
truth (they travel with the project and are what the CLI and the desktop app both read through the API); this copy lets the dashboard list every session in every project with one query and keeps
the history after a pipeline is removed. Writing it never raises: a problem here must not stop a run."""
from __future__ import annotations

import json
import logging
import time

from ..core.database import Database

log = logging.getLogger("suvai.mirror")
KEEP_EVENTS = 500                                   # per plan


class PlanMirror:
    def __init__(self, db: Database):
        self.db = db

    def save(self, project_id: int, pipeline: str, view: dict, request: str = "") -> None:
        try:
            now = time.time()
            prog, usage = view["progress"], {u["task"]: u for u in view["usage"]["tasks"]}
            old = {r["task"]: r["status"] for r in self.db.q("SELECT task,status FROM orch_tasks WHERE project_id=? AND pipeline=?", (project_id, pipeline))}
            tot = view["usage"]["total"]
            self.db.x("INSERT OR REPLACE INTO orch_plans(project_id,pipeline,mode,started,paused,max_concurrent,total,done,failed,tokens,elapsed_s,request,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (project_id, pipeline, view["mode"], int(view["started"]), int(view.get("paused", False)), view["max_concurrent"], prog["total"], prog["done"],
                       prog["failed"] + prog["blocked"] + prog["stopped"], tot["tokens"], tot["elapsed_s"], request[:500], now))
            for t in view["tasks"]:
                u = usage.get(t["id"], {})
                self.db.x("INSERT OR REPLACE INTO orch_tasks(project_id,pipeline,task,title,role,model,status,child,branch,depends_on,rounds,prompt_tokens,completion_tokens,elapsed_s,reason,updated) "
                          "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (project_id, pipeline, t["id"], t["title"], t["role"], u.get("model") or t["model"] or None, t["status"], t["child"], t.get("branch"),
                                                                      json.dumps(t["depends_on"]), t["rounds"], u.get("prompt_tokens", 0), u.get("completion_tokens", 0), u.get("elapsed_s", 0), t["reason"], now))
                if old.get(t["id"]) != t["status"]:
                    self.event(project_id, pipeline, t["id"], "status", f"{old.get(t['id'], 'planned')} -> {t['status']}" + (f": {t['reason']}" if t["reason"] else ""))
            self.db.x("DELETE FROM orch_events WHERE project_id=? AND pipeline=? AND id NOT IN (SELECT id FROM orch_events WHERE project_id=? AND pipeline=? ORDER BY id DESC LIMIT ?)",
                      (project_id, pipeline, project_id, pipeline, KEEP_EVENTS))
        except Exception:  # noqa: BLE001
            log.exception("could not mirror the plan")

    def event(self, project_id: int, pipeline: str, task: str | None, kind: str, detail: str) -> None:
        try:
            self.db.x("INSERT INTO orch_events(project_id,pipeline,task,kind,detail,at) VALUES(?,?,?,?,?,?)", (project_id, pipeline, task, kind, detail[:400], time.time()))
        except Exception:  # noqa: BLE001
            log.exception("could not record the event")

    def sessions(self, limit: int = 50) -> list[dict]:
        """Every plan in every project, newest first (the dashboard's list of orchestration sessions)."""
        return self.db.q("SELECT p.*, j.name AS project FROM orch_plans p LEFT JOIN projects j ON j.id=p.project_id ORDER BY p.updated DESC LIMIT ?", (limit,))

    def tasks(self, project_id: int, pipeline: str) -> list[dict]:
        return self.db.q("SELECT * FROM orch_tasks WHERE project_id=? AND pipeline=? ORDER BY rowid", (project_id, pipeline))

    def events(self, project_id: int, pipeline: str, limit: int = 100) -> list[dict]:
        return list(reversed(self.db.q("SELECT * FROM orch_events WHERE project_id=? AND pipeline=? ORDER BY id DESC LIMIT ?", (project_id, pipeline, limit))))
