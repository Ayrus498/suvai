"""Runs a task graph (taskgraph.py) on the Orchestrator's existing machinery: every task becomes a child pipeline (spawner.py), so each gets its own worktree and branch, its write-set lock, the
project's permissions and the owner-approved merge. This module only decides *which* tasks start and *when*, and keeps each task's status in step with its child's."""
from __future__ import annotations

import asyncio
import time
from typing import Awaitable, Callable
from pathlib import Path

from . import children as kids
from . import codereview, gitwork, resources
from ..core.gate import GATE
from . import taskgraph as tg
from .spawner import Spawner
from .state import Store

CHILD_TO_TASK = {"queued": "queued", "running": "running", "done": "done", "failed": "failed", "stopped": "stopped"}


class TaskScheduler:
    def __init__(self, spawner: Spawner):
        self.spawner = spawner
        self._guard = asyncio.Lock()
        spawner.after_finish = self.advance
        # hooks the API layer sets (it knows the models and the computer): which model a task uses, what memory is free, what the tasks cost
        self.resolve: Callable[[Store, dict], Awaitable[tuple[str, str]]] | None = None            # (parent, task) -> (model to force on the child or "", the model it will mainly use)
        self.memory: Callable[[], Awaitable[dict]] | None = None                                   # -> {"sizes": {model: bytes}, "loaded": {models}, "mem": {"gpu":..., "ram_available":...}}
        self.usage: Callable[[Store, list[dict]], list[dict]] | None = None                         # (parent, tasks) -> [{"task", "model", "prompt_tokens", "completion_tokens", "calls", "ms"}]
        self.stopper: Callable[[dict, Store, str], Awaitable[None]] | None = None                  # (proj, parent, child id): stop the child's running work
        self.publish: Callable[[Store, dict], None] | None = None                                  # (parent, view): copy the plan to the database
        self.reviewer: Callable[[dict, Store, dict, dict, str], Awaitable[dict | None]] | None = None      # (proj, parent, task, child record, diff) -> {"verdict", "issues"}; set by the API layer, which knows the models

    # ---- the plan
    def set_plan(self, parent: Store, mode: str, raw_tasks: list, max_concurrent: int = 2, request: str = "", review: bool | None = None, max_fix_rounds: int | None = None, max_inference: int | None = None) -> dict:
        """Validate and save a plan (nothing starts). Raises tg.PlanError. Replacing a plan is refused while its tasks run."""
        state = parent.load()
        if any(t["status"] in tg.ACTIVE for t in state["graph"]["tasks"]):
            raise tg.PlanError("Tasks are running; pause or wait for them before changing the plan.")
        tasks = tg.validate(raw_tasks, mode)
        mc = max(1, min(6, int(max_concurrent)))

        def f(s: dict) -> None:
            old = s["graph"]
            s["graph"] = {"mode": mode, "max_concurrent": mc, "tasks": tasks, "started": False, "review": old["review"] if review is None else review,
                          "max_fix_rounds": old["max_fix_rounds"] if max_fix_rounds is None else max(0, min(5, max_fix_rounds)),
                          "max_inference": old["max_inference"] if max_inference is None else max(0, min(6, max_inference)), "paused": False}
            s["spawn"].update(max_children=12, max_running=tg.limit(mode, mc))
            if request and not s.get("request"):
                s["request"] = request
        parent.mutate(state, f)
        kids.log_event(parent, "plan_saved", mode=mode, tasks=[t["id"] for t in tasks], max_concurrent=mc)
        return self.snapshot(parent)

    def view(self, parent: Store) -> dict:
        g = parent.load()["graph"]
        return {"mode": g["mode"], "paused": g.get("paused", False), "max_concurrent": g["max_concurrent"], "started": g["started"], "review": g["review"], "max_fix_rounds": g["max_fix_rounds"], "max_inference": g["max_inference"], "inference": GATE.stats(), "tasks": g["tasks"], "waves": tg.waves(g["tasks"]) if g["tasks"] else [],
                "progress": tg.progress(g["tasks"]), "usage": self._usage(parent, g["tasks"])}

    def snapshot(self, parent: Store) -> dict:
        """The view, copied to the database when a mirror is set (called after every change)."""
        v = self.view(parent)
        if self.publish:
            try:
                self.publish(parent, v)
            except Exception:  # noqa: BLE001
                pass
        return v

    def _usage(self, parent: Store, tasks: list[dict]) -> dict:
        """Tokens, model calls and time per task (read from the model calls each task's pipeline recorded) and the totals. Time is wall-clock from the task's start to its end (or now)."""
        rows = self.usage(parent, tasks) if self.usage else []
        by = {r["task"]: r for r in rows}
        kids_by = {c["id"]: c for c in parent.load()["children"]}
        now = time.time()
        out = []
        for t in tasks:
            c = kids_by.get(t["child"] or "")
            r = by.get(t["id"], {})
            started = (c or {}).get("started")
            end = (c or {}).get("finished") or (now if t["status"] in tg.ACTIVE else None)
            out.append({"task": t["id"], "model": r.get("model"), "prompt_tokens": r.get("prompt_tokens", 0), "completion_tokens": r.get("completion_tokens", 0), "calls": r.get("calls", 0),
                        "ms": r.get("ms", 0), "elapsed_s": round(end - started) if started and end else 0})
        return {"tasks": out, "total": {**resources.summarize(out), "elapsed_s": sum(o["elapsed_s"] for o in out)}}

    # ---- running it
    async def start(self, proj: dict, parent: Store) -> dict:
        state = parent.load()
        g = state["graph"]
        if not g["tasks"]:
            raise tg.PlanError("There is no plan to start.")
        if not state.get("request"):
            raise tg.PlanError("The pipeline has no request yet.")
        parent.mutate(state, lambda s: s["graph"].update(started=True))
        GATE.set_limit(g["max_inference"] if g["mode"] != "linear" else 0)
        kids.log_event(parent, "plan_started", mode=g["mode"], max_inference=g["max_inference"])
        await self.advance(proj, parent)
        return self.snapshot(parent)

    def _sync(self, parent: Store) -> None:
        """Bring each task's status in line with its child pipeline's. A child that finished goes to review (when review is on) before the task counts as done."""
        state = parent.load()
        by = {c["id"]: c for c in state["children"]}

        def f(s: dict) -> None:
            for t in s["graph"]["tasks"]:
                c = by.get(t["child"] or "")
                if not c or t["status"] not in ("queued", "running", "fixing"):
                    continue
                if c["status"] == "done":
                    t["status"] = "reviewing" if s["graph"]["review"] else "done"
                elif c["status"] in ("failed", "stopped"):
                    t.update(status=c["status"], reason=(c.get("reason") or "")[:300])
                elif c["status"] == "running" and t["status"] == "queued":
                    t["status"] = "running"
            for tid, why in tg.blocked_by_failure(s["graph"]["tasks"]):
                t = next(x for x in s["graph"]["tasks"] if x["id"] == tid)
                t.update(status="blocked", reason=why)
        parent.mutate(state, f)

    # ---- review and the fix loop
    async def _review(self, proj: dict, parent: Store, t: dict) -> None:
        """The tests and the independent reviewer judge a finished task. Approved: the task is done. Not approved: the feedback goes back to the same agent (same branch), up to max_fix_rounds times;
        then the task stops as failed with the feedback, for the owner to retry or reassign."""
        state = parent.load()
        g = state["graph"]
        rec = next((c for c in state["children"] if c["id"] == t["child"]), None)
        if not rec:
            return self._finish_task(parent, t["id"], "failed", "its pipeline is gone")
        result = rec.get("result") or {}
        tests = result.get("tests") or {}
        issues: list[str] = []
        note = ""
        if tests.get("passed") is not True:
            kids.log_event(parent, "task_tests_failed", task=t["id"], failing=tests.get("failing"))
        elif self.reviewer:
            diff = ""
            if rec.get("base") and rec.get("branch"):
                try:
                    diff = await asyncio.to_thread(gitwork.diff_text, proj["path"], rec["base"], rec["branch"])
                except (gitwork.GitError, OSError):
                    diff = ""
            try:
                verdict = await self.reviewer(proj, parent, t, rec, diff)
            except Exception as e:  # noqa: BLE001 - a broken reviewer must not stop the run
                verdict, note = None, f"the reviewer failed: {type(e).__name__}"
            if verdict:
                issues = verdict["issues"] if verdict["verdict"] == "changes" else []
                note = verdict.get("note", note)
                kids.log_event(parent, "task_reviewed", task=t["id"], verdict=verdict["verdict"], issues=len(issues))
        clean = tests.get("passed") is True and not issues
        entry = {"round": t["rounds"] + 1, "verdict": "approved" if clean else "changes", "tests": tests.get("passed"), "issues": issues, "note": note, "at": int(time.time())}
        if clean:
            conflicts = await self._conflicts(proj, parent, t, rec)

            def f(s: dict) -> None:
                x = next(i for i in s["graph"]["tasks"] if i["id"] == t["id"])
                x["reviews"] = [*x["reviews"], {**entry, "conflicts": conflicts}][-6:]
                x.update(status="done", reason="")
            parent.mutate({}, f)
            return
        if t["rounds"] < g["max_fix_rounds"]:
            feedback = codereview.feedback_text(tests, issues, t["rounds"] + 1)
            def g2(s: dict) -> None:
                x = next(i for i in s["graph"]["tasks"] if i["id"] == t["id"])
                x["reviews"] = [*x["reviews"], entry][-6:]
                x.update(status="fixing", rounds=x["rounds"] + 1, reason="")
            parent.mutate({}, g2)
            kids.log_event(parent, "task_sent_back", task=t["id"], round=t["rounds"] + 1, issues=len(issues), tests_passed=tests.get("passed"))
            await self.spawner.resume(proj, parent, t["child"], feedback, t["rounds"] + 1)
            return
        why = (f"still not approved after {t['rounds']} fix round(s): " + ("; ".join(issues) if issues else "the tests did not pass"))[:300]
        parent.mutate({}, lambda s: next(i for i in s["graph"]["tasks"] if i["id"] == t["id"]).__setitem__("reviews", [*t["reviews"], entry][-6:]))
        self._finish_task(parent, t["id"], "failed", why)

    @staticmethod
    def _finish_task(parent: Store, tid: str, status: str, reason: str) -> None:
        parent.mutate({}, lambda s: next(i for i in s["graph"]["tasks"] if i["id"] == tid).update(status=status, reason=reason[:300]))
        kids.log_event(parent, "task_failed", task=tid, reason=reason[:200])

    async def _conflicts(self, proj: dict, parent: Store, t: dict, rec: dict) -> list[dict]:
        """Files this task's branch would conflict on with the branches of tasks already done (told to the owner before the merge; nothing is changed)."""
        if not rec.get("branch"):
            return []
        state = parent.load()
        out = []
        for o in state["graph"]["tasks"]:
            c = next((k for k in state["children"] if k["id"] == o["child"]), None)
            if o["id"] == t["id"] or o["status"] != "done" or not c or not c.get("branch"):
                continue
            try:
                files = await asyncio.to_thread(gitwork.merge_conflicts, proj["path"], rec["branch"], c["branch"])
            except (OSError, Exception):  # noqa: BLE001 - an old git without merge-tree --write-tree: no early warning, the merge step still finds it
                return out
            if files:
                out.append({"with": o["id"], "files": files[:10]})
        if out:
            kids.log_event(parent, "merge_conflict_expected", task=t["id"], conflicts=out)
            parent.say("system", "note", f"Task {t['id']} would conflict with " + ", ".join(f"{c['with']} ({', '.join(c['files'][:3])})" for c in out) + " when merged. The merge will stop there; plan to reorder or resolve it.", status="review")
        return out

    async def advance(self, proj: dict, parent: Store) -> None:
        """Start every task that may start now (see tg.ready). Safe to call at any time."""
        async with self._guard:
            if not parent.load()["graph"]["started"]:
                return
            self._sync(parent)
            if parent.load()["graph"]["paused"]:                                                           # paused: what runs keeps running, nothing new starts, nothing is reviewed or sent back
                self.snapshot(parent)
                return
            for t in [x for x in parent.load()["graph"]["tasks"] if x["status"] == "reviewing"]:
                await self._review(proj, parent, t)
            self._sync(parent)
            g = parent.load()["graph"]
            ready = tg.ready(g["tasks"], g["mode"], g["max_concurrent"], candidates=True)                   # (every task that could start; the computer and the limit choose)
            go, waits = await self._admit(parent, g, ready)
            go = go[: max(0, tg.room(g["tasks"], g["mode"], g["max_concurrent"]))]
            for t in go:
                await self._launch(proj, parent, t)
            self._note_waits(parent, waits)
            self._sync(parent)
            g = parent.load()["graph"]
            if g["tasks"] and all(t["status"] in ("done", *tg.STOPPED) for t in g["tasks"]):
                parent.mutate({}, lambda s: s["graph"].update(started=False))
                GATE.set_limit(0)
                p = tg.progress(g["tasks"])
                kids.log_event(parent, "plan_finished", done=p["done"], total=p["total"])
                parent.say("system", "note", f"The plan finished: {p['done']} of {p['total']} tasks done" + (f", {p['failed'] + p['blocked'] + p['stopped']} did not finish (retry them)." if p["done"] < p["total"] else "."),
                           status="approved" if p["done"] == p["total"] else "failed")
            self.snapshot(parent)

    async def _admit(self, parent: Store, g: dict, ready: list[dict]) -> tuple[list[dict], dict[str, str]]:
        """Which of the ready tasks the computer can take now (resources.decide): those whose model is already in memory first; a task that needs another big model waits for memory."""
        if not ready or not (self.memory and self.resolve):
            return ready, {}
        try:
            mem = await self.memory()
            models = {t["id"]: (await self.resolve(parent, t))[1] for t in ready}
            active = [t for t in g["tasks"] if t["status"] in tg.ACTIVE]
            active_models = {(await self.resolve(parent, t))[1] for t in active}
        except Exception:  # noqa: BLE001 - a failed measurement must never hold work back
            return ready, {}
        go, waits, n_active = [], {}, len(active)
        for t in resources.order(ready, models, mem["loaded"], active_models):
            ok, why = resources.decide(models[t["id"]], mem["sizes"], mem["loaded"], active_models, n_active, mem["mem"])
            if ok:
                go.append(t)
                n_active += 1
                active_models.add(models[t["id"]])
                mem["mem"] = self._reserve(mem["mem"], models[t["id"]], mem)
            else:
                waits[t["id"]] = why
        return go, waits

    @staticmethod
    def _reserve(mem: dict, model: str, info: dict) -> dict:
        """Memory taken by a model that is about to load (so two tasks starting together do not both count the same free space)."""
        if model in info["loaded"] or model not in info["sizes"]:
            return mem
        key = "gpu" if mem.get("gpu") and mem["gpu"].get("free") is not None else None
        need = info["sizes"][model] * resources.MARGIN
        if key:
            return {**mem, "gpu": {**mem["gpu"], "free": max(0, mem["gpu"]["free"] - need)}}
        if mem.get("ram_available") is not None:
            return {**mem, "ram_available": max(0, mem["ram_available"] - need)}
        return mem

    @staticmethod
    def _note_waits(parent: Store, waits: dict[str, str]) -> None:
        """Say on the task why it has not started (shown in the dashboard); clear the note once it can."""
        def f(s: dict) -> None:
            for t in s["graph"]["tasks"]:
                if t["status"] == "pending" and t["reason"].startswith("waiting for memory") and t["id"] not in waits:
                    t["reason"] = ""
                if t["id"] in waits and t["status"] == "pending" and t["reason"] != waits[t["id"]]:
                    t["reason"] = waits[t["id"]]
        before = {t["id"]: t["reason"] for t in parent.load()["graph"]["tasks"]}
        parent.mutate({}, f)
        for tid, why in waits.items():
            if before.get(tid) != why:
                kids.log_event(parent, "task_queued_for_memory", task=tid, why=why)

    async def _launch(self, proj: dict, parent: Store, t: dict) -> None:
        deps = ", ".join(t["depends_on"])
        request = (f"{tg.PERSONAS[t['role']]}\n\nYOUR TASK ({t['title']}):\n{t['request']}"
                   + (f"\n\nThis task builds on the finished tasks: {deps}; their work is merged before yours." if deps else ""))
        name = f"{t['id']}"
        forced = t["model"]
        if not forced and self.resolve:
            try:
                forced = (await self.resolve(parent, t))[0]
            except Exception:  # noqa: BLE001
                forced = ""
        res = await self.spawner.spawn(proj, parent, {"name": name, "request": request, "write_set": t["write_set"], "model": forced})
        def f(s: dict) -> None:
            x = next(i for i in s["graph"]["tasks"] if i["id"] == t["id"])
            x["attempts"] += 1
            if res.get("ok"):
                x.update(child=res["child"], status="running" if res["status"] == "running" else "queued", reason="")
            else:
                x.update(status="failed", reason=str(res.get("message", ""))[:300])
        parent.mutate({}, f)
        kids.log_event(parent, "task_started" if res.get("ok") else "task_refused", task=t["id"], role=t["role"], child=res.get("child"), model=forced or None)

    # ---- the owner's controls
    async def retry(self, proj: dict, parent: Store, task_id: str, model: str = "", role: str = "") -> dict:
        """Run a task that did not finish again (a fresh child; the old one stays in the list). `model` / `role` reassign it."""
        state = parent.load()
        t = next((x for x in state["graph"]["tasks"] if x["id"] == task_id), None)
        if not t:
            raise tg.PlanError(f"There is no task '{task_id}'.")
        if t["status"] == "blocked":
            raise tg.PlanError(f"Task {task_id} is blocked by {', '.join(d for d in t['depends_on'])}: retry the task it waits for.")
        if t["status"] not in ("failed", "stopped"):
            raise tg.PlanError(f"Task {task_id} is {t['status']}; only a task that failed or was stopped can be retried.")
        if role and role not in tg.ROLES:
            raise tg.PlanError(f"Role must be one of {', '.join(tg.ROLES)}.")

        def f(s: dict) -> None:
            x = next(i for i in s["graph"]["tasks"] if i["id"] == task_id)
            x.update(status="pending", reason="", child=None, **({"model": model} if model else {}), **({"role": role} if role else {}))
            for y in s["graph"]["tasks"]:                                                   # tasks blocked only because of this one may run again
                if y["status"] == "blocked":
                    y.update(status="pending", reason="")
            s["graph"]["started"] = True
        parent.mutate(state, f)
        kids.log_event(parent, "task_retry", task=task_id, model=model or None, role=role or None)
        await self.advance(proj, parent)
        return self.snapshot(parent)

    async def pause(self, proj: dict, parent: Store) -> dict:
        """Stop starting new work. Tasks that run keep running; they are reviewed and what waits for them starts after resume."""
        if not parent.load()["graph"]["started"]:
            raise tg.PlanError("The plan is not running.")
        parent.mutate({}, lambda s: s["graph"].update(paused=True))
        kids.log_event(parent, "plan_paused")
        return self.snapshot(parent)

    async def resume(self, proj: dict, parent: Store) -> dict:
        if not parent.load()["graph"]["paused"]:
            raise tg.PlanError("The plan is not paused.")
        parent.mutate({}, lambda s: s["graph"].update(paused=False))
        kids.log_event(parent, "plan_resumed")
        await self.advance(proj, parent)
        return self.snapshot(parent)

    async def cancel(self, proj: dict, parent: Store, task_id: str = "") -> dict:
        """Cancel one task (its running work is stopped; tasks that wait for it are blocked) or, with no task, the whole plan: everything running is stopped and nothing else starts."""
        state = parent.load()
        tasks = state["graph"]["tasks"]
        if task_id and not any(t["id"] == task_id for t in tasks):
            raise tg.PlanError(f"There is no task '{task_id}'.")
        targets = [t for t in tasks if (not task_id or t["id"] == task_id) and t["status"] in ("pending", *tg.ACTIVE)]
        if not targets:
            raise tg.PlanError("Nothing to cancel: the task is not waiting or running.")
        for t in targets:
            if t["child"] and self.stopper and t["status"] in tg.ACTIVE:
                try:
                    await self.stopper(proj, parent, t["child"])
                except Exception as e:  # noqa: BLE001 - the task is marked cancelled even when its work could not be stopped cleanly
                    kids.log_event(parent, "cancel_error", task=t["id"], error=f"{type(e).__name__}")
        ids = {t["id"] for t in targets}

        def f(s: dict) -> None:
            for t in s["graph"]["tasks"]:
                if t["id"] in ids:
                    t.update(status="stopped", reason="You cancelled it.")
            if not task_id:
                s["graph"].update(started=False, paused=False)
        parent.mutate(state, f)
        kids.log_event(parent, "plan_cancelled" if not task_id else "task_cancelled", tasks=sorted(ids))
        if not task_id:
            GATE.set_limit(0)
        else:
            await self.advance(proj, parent)
        return self.snapshot(parent)

    def log(self, parent: Store, task_id: str, limit: int = 60) -> list[dict]:
        """What a task's agent did: the newest steps of its pipeline's run log (tool, short arguments, result, time) and its stage changes."""
        from .runlog import RunLog
        t = next((x for x in parent.load()["graph"]["tasks"] if x["id"] == task_id), None)
        if not t or not t["child"]:
            return []
        child = Store(str(parent.home), t["child"])
        log = RunLog(child.dir)
        rid = child.load().get("current_run")
        evs = log.read(rid) if rid else []
        keep = [e for e in evs if e.get("kind") in ("step", "stage_start", "stage_end", "approved", "sandbox_denied", "write_refused", "repair")]
        return keep[-limit:]
