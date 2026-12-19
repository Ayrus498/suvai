"""The task graph of a multi-agent run: one request broken into small engineering tasks, each with a role, the paths it may write, and the tasks it waits for. Pure (no files, no model):
validation, which tasks may start now, and the plan a model drafts. The three execution modes:

  linear    one task at a time, in the plan's order (what the staged pipeline always did)
  parallel  independent tasks at the same time; a plan with dependencies is refused (use hybrid)
  hybrid    a task starts as soon as the tasks it depends on are done; independent ones run together

The schedule (scheduler.py) turns ready tasks into child pipelines, so worktrees, locks, permissions and the merge approval are the ones the Orchestrator already has."""
from __future__ import annotations

import json
import re

MODES = ("linear", "parallel", "hybrid")
ROLES = {"frontend": "builds the user interface", "backend": "builds the server side, APIs and business logic", "database": "designs the schema, queries and migrations",
         "testing": "writes and runs the tests", "architecture": "decides structure and interfaces, writes the design", "review": "reads finished work for defects and gives feedback",
         "general": "does any engineering task"}
MAX_TASKS = 12
TASK_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,29}$")
ACTIVE = ("running", "queued", "reviewing", "fixing")
DONE = ("done",)
STOPPED = ("failed", "stopped", "blocked")
PERSONAS = {r: f"You are the {r} engineer of a small team: you {d}. Stay within your task and the paths you may write; others handle the rest." for r, d in ROLES.items()}


class PlanError(ValueError):
    """The plan is not usable; the message says what to change."""


def clean_task(raw: dict, n: int) -> dict:
    if not isinstance(raw, dict):
        raise PlanError(f"Task {n} is not an object.")
    tid = str(raw.get("id") or f"t{n}").strip().lower()
    if not TASK_ID.match(tid):
        raise PlanError(f"Task id '{tid}' must be lowercase letters, digits and dashes (at most 30).")
    role = str(raw.get("role") or "general").strip().lower()
    if role not in ROLES:
        raise PlanError(f"Task {tid}: role '{role}' is not one of {', '.join(ROLES)}.")
    request = str(raw.get("request") or "").strip()
    if len(request) < 10:
        raise PlanError(f"Task {tid}: give it a complete request (at least 10 characters): the agent sees nothing else.")
    deps = raw.get("depends_on") or []
    ws = raw.get("write_set") or []
    if not isinstance(deps, list) or not isinstance(ws, list):
        raise PlanError(f"Task {tid}: depends_on and write_set must be lists.")
    return {"id": tid, "title": str(raw.get("title") or tid)[:80], "role": role, "request": request[:4000], "write_set": [str(w)[:200] for w in ws][:20],
            "depends_on": [str(d).strip().lower() for d in deps][:MAX_TASKS], "model": str(raw.get("model") or "")[:120],
            "status": "pending", "child": None, "attempts": 0, "reason": "", "rounds": 0, "reviews": []}


def has_cycle(tasks: list[dict]) -> list[str] | None:
    """The ids on a dependency cycle, or None."""
    deps = {t["id"]: t["depends_on"] for t in tasks}
    state: dict[str, int] = {}

    def visit(i: str, path: list[str]) -> list[str] | None:
        if state.get(i) == 2:
            return None
        if state.get(i) == 1:
            return path[path.index(i):] + [i]
        state[i] = 1
        for d in deps.get(i, []):
            c = visit(d, [*path, i])
            if c:
                return c
        state[i] = 2
        return None

    for t in tasks:
        c = visit(t["id"], [])
        if c:
            return c
    return None


def validate(raw_tasks: list, mode: str) -> list[dict]:
    """The cleaned tasks, in an order that respects the dependencies. Raises PlanError with what to fix."""
    if mode not in MODES:
        raise PlanError(f"Mode must be one of {', '.join(MODES)}.")
    if not isinstance(raw_tasks, list) or not raw_tasks:
        raise PlanError("The plan has no tasks.")
    if len(raw_tasks) > MAX_TASKS:
        raise PlanError(f"A plan may have at most {MAX_TASKS} tasks; merge the small ones.")
    tasks = [clean_task(t, i + 1) for i, t in enumerate(raw_tasks)]
    ids = [t["id"] for t in tasks]
    if len(set(ids)) != len(ids):
        raise PlanError("Two tasks have the same id.")
    for t in tasks:
        for d in t["depends_on"]:
            if d not in ids:
                raise PlanError(f"Task {t['id']} depends on '{d}', which is not in the plan.")
            if d == t["id"]:
                raise PlanError(f"Task {t['id']} depends on itself.")
    cyc = has_cycle(tasks)
    if cyc:
        raise PlanError("The tasks depend on each other in a circle: " + " -> ".join(cyc))
    if mode == "parallel" and any(t["depends_on"] for t in tasks):
        raise PlanError("Parallel mode runs independent tasks; some tasks depend on others. Use hybrid mode, or remove the dependencies.")
    return topological(tasks)


def topological(tasks: list[dict]) -> list[dict]:
    """Tasks ordered so each comes after what it depends on; the plan's own order is kept where it can be."""
    done: list[dict] = []
    left = list(tasks)
    while left:
        placed = {t["id"] for t in done}
        nxt = next(t for t in left if all(d in placed for d in t["depends_on"]))
        done.append(nxt)
        left.remove(nxt)
    return done


def waves(tasks: list[dict]) -> list[list[str]]:
    """The tasks grouped by how many steps of dependencies precede them: each wave can run together."""
    level: dict[str, int] = {}
    for t in topological(tasks):
        level[t["id"]] = 1 + max((level[d] for d in t["depends_on"]), default=-1)
    out: list[list[str]] = []
    for t in tasks:
        while len(out) <= level[t["id"]]:
            out.append([])
        out[level[t["id"]]].append(t["id"])
    return out


def limit(mode: str, max_concurrent: int) -> int:
    """How many tasks may be active at once."""
    return 1 if mode == "linear" else max(1, min(6, max_concurrent))


def room(tasks: list[dict], mode: str, max_concurrent: int) -> int:
    """How many more tasks may start now."""
    return limit(mode, max_concurrent) - sum(1 for t in tasks if t["status"] in ACTIVE)


def ready(tasks: list[dict], mode: str, max_concurrent: int, candidates: bool = False) -> list[dict]:
    """The pending tasks that may start now: every dependency is done, and there is room under the concurrency limit. In linear mode the next task in order only, and none while an earlier one failed."""
    status = {t["id"]: t["status"] for t in tasks}
    room = len(tasks) if candidates else limit(mode, max_concurrent) - sum(1 for s in status.values() if s in ACTIVE)
    out: list[dict] = []
    for t in tasks:
        if room <= 0:
            break
        if t["status"] != "pending":
            if mode == "linear" and t["status"] in STOPPED + ACTIVE:
                break                                               # linear: a stuck or running earlier task holds the rest
            continue
        if all(status.get(d) in DONE for d in t["depends_on"]):
            out.append(t)
            room -= 1
            if mode == "linear":
                break
    return out


def blocked_by_failure(tasks: list[dict]) -> list[tuple[str, str]]:
    """[(pending task id, why)] for the pending tasks that can never start because something they depend on failed or was blocked."""
    status = {t["id"]: t["status"] for t in tasks}
    out = []
    for t in tasks:
        if t["status"] == "pending":
            bad = next((d for d in t["depends_on"] if status.get(d) in STOPPED), None)
            if bad:
                out.append((t["id"], f"it waits for {bad}, which did not finish"))
    return out


def progress(tasks: list[dict]) -> dict:
    n = len(tasks) or 1
    c = {s: sum(1 for t in tasks if t["status"] == s) for s in ("pending", "queued", "running", "reviewing", "fixing", "done", "failed", "stopped", "blocked")}
    return {**c, "total": len(tasks), "percent": round(100 * c["done"] / n)}


# ---- the plan a model drafts
def plan_messages(request: str, roles: list[str] | None = None) -> list[dict]:
    names = ", ".join(roles or list(ROLES))
    system = ("You are the main orchestrator of a team of coding agents. Break the request into the fewest independent engineering tasks that can be done by separate agents "
              "(at most 8). Reply with JSON only, no prose: {\"tasks\":[{\"id\":\"api\",\"title\":\"...\",\"role\":\"backend\",\"request\":\"a complete instruction for the agent\","
              "\"write_set\":[\"src/api/\"],\"depends_on\":[\"schema\"]}]}. "
              f"Roles: {names}. Give each task its own folders in write_set so two tasks never edit the same file; put a dependency only where a task needs another's output. "
              "Put tests in a testing task that depends on what it tests.")
    return [{"role": "system", "content": system}, {"role": "user", "content": request[:6000]}]


def parse_plan(text: str) -> list[dict]:
    """The tasks array from a model's reply (JSON, possibly inside a code fence). Raises PlanError if there is none."""
    m = re.search(r"\{.*\}|\[.*\]", text or "", re.S)
    if not m:
        raise PlanError("The model did not return a plan.")
    try:
        data = json.loads(m.group(0))
    except ValueError as e:
        raise PlanError(f"The model's plan is not valid JSON ({e}).")
    tasks = data.get("tasks") if isinstance(data, dict) else data
    if not isinstance(tasks, list):
        raise PlanError("The model's plan has no tasks list.")
    return tasks
