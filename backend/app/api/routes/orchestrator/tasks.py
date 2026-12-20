"""The multi-agent task plan of a pipeline: draft it with a model (or write it by hand), choose linear / parallel / hybrid, start it, retry a task. Tasks run as child pipelines, so the existing
worktrees, locks, permissions and merge approval apply (see orchestrator/scheduler.py)."""
from __future__ import annotations

import asyncio

from fastapi import HTTPException, Request
from pydantic import BaseModel, Field

from ....orchestrator import taskgraph as tg
from ...guards import require_local_caller


class PlanIn(BaseModel):
    mode: str = Field("hybrid", max_length=10)
    max_concurrent: int = Field(2, ge=1, le=6)
    tasks: list[dict] = Field(..., max_length=tg.MAX_TASKS)
    review: bool | None = None                      # review each finished task (tests + an independent reviewer); on unless switched off
    max_inference: int | None = Field(None, ge=0, le=6)    # model requests at once across all agents (0: no limit)
    max_fix_rounds: int | None = Field(None, ge=0, le=5)   # how often a task is sent back to its agent before it waits for you


class DraftIn(BaseModel):
    request: str = Field("", max_length=6000)       # blank: the pipeline's own request


class CancelIn(BaseModel):
    task: str = Field("", max_length=40)             # blank: the whole plan


class AnswerIn(BaseModel):
    id: str = Field(..., max_length=80)
    decision: str = Field(..., pattern="^(once|session|reject)$")


class RetryIn(BaseModel):
    model: str = Field("", max_length=120)
    role: str = Field("", max_length=20)


def mount(r, o) -> None:
    ctx, scheduler, store_of = o.ctx, o.scheduler, o.store_of

    def mirror_events(pid: int, pipeline: str) -> list[dict]:
        return o.mirror.events(pid, pipeline, 60)

    @r.get("/api/orchestrator/{pid}/tasks/asks")
    async def task_asks(pid: int, pipeline: str = "main"):
        """The permission questions the tasks' agents wait on. A task's agent runs in a child pipeline of its own, so its questions are not in the open conversation: they are listed here to answer."""
        proj, store = store_of(pid, pipeline)
        out = []
        for t in store.load()["graph"]["tasks"]:
            if t["status"] not in ("running", "fixing") or not t.get("child"):
                continue
            rt = runtime_for(proj, t["child"])
            for _, q in (rt.pending.values() if rt else []):
                out.append({"task": t["id"], "id": q.get("id"), "action": q.get("action"), "target": str(q.get("target", ""))[:300], "child": t["child"]})
        return {"asks": out}

    def runtime_for(proj: dict, child: str):
        from ....orchestrator.state import Store
        sid = o.sid_of(Store(proj["path"], child).load())
        return ctx.runtimes.get(sid) if sid else None

    @r.post("/api/orchestrator/{pid}/tasks/{task_id}/answer")
    async def task_answer(pid: int, task_id: str, b: AnswerIn, pipeline: str = "main"):
        """Answer a task agent's permission question (once, for the session, or reject): the same answer the conversation gives."""
        proj, store = store_of(pid, pipeline)
        t = next((x for x in store.load()["graph"]["tasks"] if x["id"] == task_id), None)
        if not t or not t.get("child"):
            raise HTTPException(404, "That task has no running agent.")
        rt = runtime_for(proj, t["child"])
        if not rt or b.id not in {q.get("id") for _, q in rt.pending.values()}:
            raise HTTPException(404, "That question was already answered.")
        rt.respond(b.id, b.decision)
        return {"ok": True}

    @r.get("/api/orchestrator/{pid}/tasks")
    async def get_tasks(pid: int, pipeline: str = "main"):
        """The plan: mode, concurrency, each task (role, model, depends_on, status, child pipeline) and the waves that can run together."""
        _, store = store_of(pid, pipeline)
        return {**scheduler.view(store), "roles": tg.ROLES, "modes": list(tg.MODES)}

    @r.post("/api/orchestrator/{pid}/tasks/draft")
    async def draft_tasks(pid: int, b: DraftIn, pipeline: str = "main"):
        """Ask the planning model to break the request into tasks. Returns a draft to review and save with PUT; nothing is saved or started."""
        _, store = store_of(pid, pipeline)
        request = (b.request or store.load().get("request") or "").strip()
        if len(request) < 10:
            raise HTTPException(400, "Write the request first: there is nothing to break into tasks.")
        have = await o.installed()
        model = o.model_for(store.load(), "planning", have)
        if not model:
            raise HTTPException(409, "No model is installed to plan with.")
        try:
            reply = await asyncio.wait_for(ctx.ollama.chat_once(model, tg.plan_messages(request), 4096, {"temperature": 0.2}, False), 180)
            tasks = tg.parse_plan(reply)
            ordered = tg.validate(tasks, "hybrid")
        except tg.PlanError as e:
            raise HTTPException(422, f"The model's plan could not be used: {e} Try again, or write the tasks yourself.")
        except asyncio.TimeoutError:
            raise HTTPException(504, "The planning model took too long.")
        return {"model": model, "request": request, "tasks": [{k: t[k] for k in ("id", "title", "role", "request", "write_set", "depends_on")} for t in ordered]}

    @r.put("/api/orchestrator/{pid}/tasks")
    async def put_tasks(pid: int, b: PlanIn, request: Request, pipeline: str = "main"):
        """Save the plan and its mode (nothing starts). 422 says what to fix: a cycle, an unknown dependency, dependencies in parallel mode."""
        require_local_caller(request)
        _, store = store_of(pid, pipeline)
        try:
            return scheduler.set_plan(store, b.mode, b.tasks, b.max_concurrent, review=b.review, max_fix_rounds=b.max_fix_rounds, max_inference=b.max_inference)
        except tg.PlanError as e:
            raise HTTPException(422, str(e))

    @r.post("/api/orchestrator/{pid}/tasks/start")
    async def start_tasks(pid: int, request: Request, pipeline: str = "main"):
        """Start the saved plan: tasks whose dependencies are done start, up to the concurrency limit; the rest wait."""
        require_local_caller(request)
        proj, store = store_of(pid, pipeline)
        try:
            return await scheduler.start(proj, store)
        except tg.PlanError as e:
            raise HTTPException(409, str(e))

    @r.post("/api/orchestrator/{pid}/tasks/{task_id}/retry")
    async def retry_task(pid: int, task_id: str, b: RetryIn, request: Request, pipeline: str = "main"):
        """Run a task that did not finish again, optionally with another model or role."""
        require_local_caller(request)
        proj, store = store_of(pid, pipeline)
        try:
            return await scheduler.retry(proj, store, task_id, b.model, b.role)
        except tg.PlanError as e:
            raise HTTPException(409, str(e))

    @r.post("/api/orchestrator/{pid}/tasks/pause")
    async def pause_tasks(pid: int, request: Request, pipeline: str = "main"):
        """Stop starting new tasks; the ones running finish."""
        require_local_caller(request)
        proj, store = store_of(pid, pipeline)
        try:
            return await scheduler.pause(proj, store)
        except tg.PlanError as e:
            raise HTTPException(409, str(e))

    @r.post("/api/orchestrator/{pid}/tasks/resume")
    async def resume_tasks(pid: int, request: Request, pipeline: str = "main"):
        require_local_caller(request)
        proj, store = store_of(pid, pipeline)
        try:
            return await scheduler.resume(proj, store)
        except tg.PlanError as e:
            raise HTTPException(409, str(e))

    @r.post("/api/orchestrator/{pid}/tasks/cancel")
    async def cancel_tasks(pid: int, b: CancelIn, request: Request, pipeline: str = "main"):
        """Cancel one task (what waits for it is blocked) or, with no task, the whole plan: running work is stopped and nothing else starts."""
        require_local_caller(request)
        proj, store = store_of(pid, pipeline)
        try:
            return await scheduler.cancel(proj, store, b.task)
        except tg.PlanError as e:
            raise HTTPException(409, str(e))

    @r.get("/api/orchestrator/{pid}/tasks/{task_id}/log")
    async def task_log(pid: int, task_id: str, limit: int = 60, pipeline: str = "main"):
        """What a task's agent did, newest last (tool steps, stage changes), and the review rounds."""
        _, store = store_of(pid, pipeline)
        t = next((x for x in store.load()["graph"]["tasks"] if x["id"] == task_id), None)
        if not t:
            raise HTTPException(404, "unknown task")
        return {"task": task_id, "steps": scheduler.log(store, task_id, max(1, min(200, limit))), "reviews": t["reviews"], "events": mirror_events(pid, pipeline)}

    @r.get("/api/orchestrator/team/sessions")
    async def team_sessions():
        """Every multi-agent plan in every project (from the database copy), newest first."""
        return {"sessions": o.mirror.sessions()}

    @r.get("/api/orchestrator/{pid}/tasks/resources")
    async def task_resources(pid: int, pipeline: str = "main"):
        """What the computer has and what the plan is using: free VRAM / RAM, the models loaded in Ollama and the installed sizes, the limit on simultaneous model requests, and tokens and time per task."""
        _, store = store_of(pid, pipeline)
        try:
            m = await scheduler.memory()
        except Exception as e:  # noqa: BLE001 - Ollama may be down: the page still shows the rest
            m = {"sizes": {}, "loaded": set(), "mem": {"gpu": None, "ram_available": None}, "error": f"{type(e).__name__}"}
        v = scheduler.view(store)
        return {"memory": m["mem"], "loaded": sorted(x for x in m["loaded"] if x), "sizes": m["sizes"], "inference": v["inference"], "usage": v["usage"], "waiting": {t["id"]: t["reason"] for t in v["tasks"] if t["status"] == "pending" and t["reason"]}}
