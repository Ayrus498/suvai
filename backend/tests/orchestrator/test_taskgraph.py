"""Multi-agent task plans: validation, the three execution modes, and the scheduler that turns ready tasks into child pipelines (children faked: their own behaviour is tested in test_children)."""
import asyncio

import pytest

from app.orchestrator import children as kids
from app.orchestrator import taskgraph as tg
from app.orchestrator.scheduler import TaskScheduler
from app.orchestrator.state import Store


def T(i, deps=(), role="backend", **kw):
    return {"id": i, "title": i, "role": role, "request": f"do the {i} part of the work", "write_set": [f"src/{i}/"], "depends_on": list(deps), **kw}


def test_validation_names_what_to_fix():
    cases = [([], "hybrid"), ([T("a"), T("a")], "hybrid"), ([T("a", ["zz"])], "hybrid"), ([T("a", ["a"])], "hybrid"), ([T("a", ["b"]), T("b", ["a"])], "hybrid"),
             ([T("a", role="wizard")], "hybrid"), ([{**T("a"), "request": "short"}], "hybrid"), ([T("a"), T("b", ["a"])], "parallel"), ([T("a")], "sideways")]
    for tasks, mode in cases:
        with pytest.raises(tg.PlanError):
            tg.validate(tasks, mode)
    with pytest.raises(tg.PlanError, match="circle"):
        tg.validate([T("a", ["b"]), T("b", ["a"])], "hybrid")


def test_tasks_are_ordered_after_what_they_need_and_waves_group_the_independent():
    tasks = tg.validate([T("ui", ["api"]), T("api", ["db"]), T("db"), T("docs")], "hybrid")
    ids = [t["id"] for t in tasks]
    assert ids.index("db") < ids.index("api") < ids.index("ui")
    assert tg.waves(tasks) == [["db", "docs"], ["api"], ["ui"]] or tg.waves(tasks) == [["docs", "db"], ["api"], ["ui"]]


def with_status(tasks, **st):
    return [{**t, "status": st.get(t["id"], "pending")} for t in tasks]


def test_modes_decide_what_may_start():
    tasks = tg.validate([T("db"), T("api", ["db"]), T("ui", ["db"]), T("docs")], "hybrid")
    ids = lambda ts: [t["id"] for t in ts]  # noqa: E731
    base = with_status(tasks)
    assert ids(tg.ready(base, "linear", 4)) == ["db"]                                      # one at a time, in order
    assert ids(tg.ready(base, "hybrid", 4)) == ["db", "docs"]                              # what depends on nothing
    assert ids(tg.ready(base, "hybrid", 1)) == ["db"]                                      # the limit holds
    after_db = with_status(tasks, db="done")
    assert set(ids(tg.ready(after_db, "hybrid", 4))) == {"api", "ui", "docs"}
    assert ids(tg.ready(with_status(tasks, db="running"), "linear", 4)) == []              # linear waits for the running one
    assert ids(tg.ready(with_status(tasks, db="failed"), "linear", 4)) == []               # ...and stops at a failure
    free = tg.validate([T("a"), T("b"), T("c")], "parallel")
    assert len(tg.ready(with_status(free), "parallel", 6)) == 3 and len(tg.ready(with_status(free), "parallel", 2)) == 2


def test_a_failed_task_blocks_what_depends_on_it():
    tasks = with_status(tg.validate([T("a"), T("b", ["a"]), T("c")], "hybrid"), a="failed")
    assert [i for i, _ in tg.blocked_by_failure(tasks)] == ["b"]


def test_a_models_plan_is_read_from_json_in_prose_or_a_fence():
    reply = 'Here you go:\n```json\n{"tasks":[{"id":"api","role":"backend","request":"build the api endpoints"}]}\n```'
    assert tg.parse_plan(reply)[0]["id"] == "api"
    assert tg.parse_plan('[{"id":"x"}]') == [{"id": "x"}]
    for bad in ("no json here", "{broken", '{"tasks": 3}'):
        with pytest.raises(tg.PlanError):
            tg.parse_plan(bad)


# ------------------------------------------------------------------ the scheduler, with fake children
class FakeSpawner:
    def __init__(self):
        self.after_finish = None
        self.calls = []
        self.resumed = []

    async def resume(self, proj, parent, cid, feedback, rounds):
        self.resumed.append((cid, feedback, rounds))
        kids.update_child(parent, cid, status="running", reason="")
        return True

    async def spawn(self, proj, parent, args):
        cid = f"{args['name']}"
        self.calls.append(args)
        rec = kids.new_record(cid, cid, "r", args["write_set"])
        rec["status"] = "running"
        parent.mutate({}, lambda s: s["children"].append(rec))
        return {"ok": True, "child": cid, "status": "running", "message": "ok"}


def finish(parent, cid, status="done", tests=True):
    kids.update_child(parent, cid, status=status, reason="" if status == "done" else "it broke", branch=f"suvai/main/{cid}", base="b0",
                      result={"tests": {"passed": tests, "failing": [] if tests else ["tests/test_x.py"]}, "changed_files": ["src/x.py"]})


def setup(tmp_path, mode, tasks, mc=2):
    parent = Store(str(tmp_path), "main")
    st = parent.load()
    st["request"] = "build the whole thing please"
    parent.save(st)
    fs = FakeSpawner()
    sch = TaskScheduler(fs)
    sch.set_plan(parent, mode, tasks, mc)
    proj = {"path": str(tmp_path)}
    return parent, fs, sch, proj


def statuses(parent):
    return {t["id"]: t["status"] for t in parent.load()["graph"]["tasks"]}


def test_hybrid_runs_independent_tasks_together_and_the_rest_when_ready(tmp_path):
    parent, fs, sch, proj = setup(tmp_path, "hybrid", [T("db"), T("docs"), T("api", ["db"])], mc=3)
    asyncio.run(sch.start(proj, parent))
    assert statuses(parent) == {"db": "running", "docs": "running", "api": "pending"}
    finish(parent, "db")
    asyncio.run(sch.advance(proj, parent))
    assert statuses(parent)["api"] == "running" and statuses(parent)["db"] == "done"
    finish(parent, "docs"); finish(parent, "api")
    asyncio.run(sch.advance(proj, parent))
    assert set(statuses(parent).values()) == {"done"} and parent.load()["graph"]["started"] is False
    assert parent.load()["spawn"]["max_children"] == 12


def test_linear_never_runs_two_at_once_and_stops_at_a_failure(tmp_path):
    parent, fs, sch, proj = setup(tmp_path, "linear", [T("a"), T("b"), T("c")], mc=6)
    asyncio.run(sch.start(proj, parent))
    assert statuses(parent) == {"a": "running", "b": "pending", "c": "pending"}
    finish(parent, "a")
    asyncio.run(sch.advance(proj, parent))
    assert statuses(parent) == {"a": "done", "b": "running", "c": "pending"}
    finish(parent, "b", "failed")
    asyncio.run(sch.advance(proj, parent))
    assert statuses(parent)["c"] == "pending" and statuses(parent)["b"] == "failed"      # nothing after a failure until the owner retries


def test_retry_runs_a_failed_task_again_with_another_model_and_unblocks_dependents(tmp_path):
    parent, fs, sch, proj = setup(tmp_path, "hybrid", [T("a"), T("b", ["a"])])
    asyncio.run(sch.start(proj, parent))
    finish(parent, "a", "failed")
    asyncio.run(sch.advance(proj, parent))
    assert statuses(parent) == {"a": "failed", "b": "blocked"}
    with pytest.raises(tg.PlanError):
        asyncio.run(sch.retry(proj, parent, "b"))                                          # only a stopped task can be retried
    asyncio.run(sch.retry(proj, parent, "a", model="bigger:70b", role="architecture"))
    assert statuses(parent)["a"] == "running" and statuses(parent)["b"] == "pending"
    assert fs.calls[-1]["model"] == "bigger:70b" and fs.calls[-1]["request"].count("architecture engineer") == 1
    assert next(t for t in parent.load()["graph"]["tasks"] if t["id"] == "a")["attempts"] == 2


def test_each_task_gets_its_role_model_and_dependencies_in_its_request(tmp_path):
    parent, fs, sch, proj = setup(tmp_path, "hybrid", [T("db", role="database", model="coder:7b"), T("ui", ["db"], role="frontend")])
    asyncio.run(sch.start(proj, parent))
    assert fs.calls[0]["model"] == "coder:7b" and "database engineer" in fs.calls[0]["request"] and fs.calls[0]["write_set"] == ["src/db/"]
    finish(parent, "db")
    asyncio.run(sch.advance(proj, parent))
    assert "frontend engineer" in fs.calls[1]["request"] and "builds on the finished tasks: db" in fs.calls[1]["request"]


def test_the_plan_cannot_be_replaced_while_tasks_run_and_a_plan_survives_reload(tmp_path):
    parent, fs, sch, proj = setup(tmp_path, "hybrid", [T("a")])
    asyncio.run(sch.start(proj, parent))
    with pytest.raises(tg.PlanError, match="running"):
        sch.set_plan(parent, "hybrid", [T("z")])
    v = sch.view(parent)
    assert v["tasks"][0]["child"] == "a" and v["progress"]["running"] == 1 and v["mode"] == "hybrid"


def test_without_a_plan_nothing_changes(tmp_path):
    parent = Store(str(tmp_path), "main")
    g = parent.load()["graph"]
    assert g["mode"] == "linear" and g["tasks"] == [] and g["started"] is False
    with pytest.raises(tg.PlanError):
        asyncio.run(TaskScheduler(FakeSpawner()).start({"path": str(tmp_path)}, parent))


def test_the_api_saves_a_plan_and_refuses_a_bad_one(tmp_path):
    from ..workspace.test_layout import make
    client, _ = make(tmp_path)
    proj = tmp_path / "p"
    proj.mkdir()
    pid = client.post("/api/orchestrator/projects", json={"path": str(proj)}).json()["project"]["id"]
    got = client.get(f"/api/orchestrator/{pid}/tasks").json()
    assert got["mode"] == "linear" and got["tasks"] == [] and "frontend" in got["roles"]            # the linear pipeline is the default
    bad = client.put(f"/api/orchestrator/{pid}/tasks", json={"mode": "parallel", "tasks": [T("a"), T("b", ["a"])]})
    assert bad.status_code == 422 and "hybrid" in bad.json()["detail"]
    ok = client.put(f"/api/orchestrator/{pid}/tasks", json={"mode": "hybrid", "max_concurrent": 3, "tasks": [T("a"), T("b", ["a"])]})
    assert ok.status_code == 200 and ok.json()["waves"] == [["a"], ["b"]] and ok.json()["max_concurrent"] == 3
    assert client.get(f"/api/orchestrator/{pid}/tasks").json()["tasks"][1]["depends_on"] == ["a"]
    assert client.post(f"/api/orchestrator/{pid}/tasks/start").status_code == 409                    # no request in the pipeline yet
    assert client.post(f"/api/orchestrator/{pid}/tasks/a/retry", json={}).status_code == 409         # not failed


# ------------------------------------------------------------------ review and the fix loop
def reviewer_says(*verdicts):
    seq = list(verdicts)
    calls = []

    async def rv(proj, parent, task, rec, diff):
        calls.append(task["id"])
        return seq.pop(0) if seq else {"verdict": "approve", "issues": []}
    rv.calls = calls
    return rv


def test_a_task_is_done_only_after_tests_and_review_pass(tmp_path):
    parent, fs, sch, proj = setup(tmp_path, "hybrid", [T("a"), T("b", ["a"])])
    sch.reviewer = reviewer_says({"verdict": "approve", "issues": []})
    asyncio.run(sch.start(proj, parent))
    finish(parent, "a")
    asyncio.run(sch.advance(proj, parent))
    st = statuses(parent)
    assert st["a"] == "done" and st["b"] == "running" and sch.reviewer.calls == ["a"]
    assert parent.load()["graph"]["tasks"][0]["reviews"][0]["verdict"] == "approved"


def test_failed_tests_go_back_to_the_same_agent_without_asking_the_reviewer(tmp_path):
    parent, fs, sch, proj = setup(tmp_path, "hybrid", [T("a")])
    sch.reviewer = reviewer_says()
    asyncio.run(sch.start(proj, parent))
    finish(parent, "a", tests=False)
    asyncio.run(sch.advance(proj, parent))
    t = parent.load()["graph"]["tasks"][0]
    assert t["status"] == "fixing" and t["rounds"] == 1 and sch.reviewer.calls == []
    cid, feedback, rounds = fs.resumed[0]
    assert cid == "a" and rounds == 1 and "tests/test_x.py" in feedback and "REVIEW ROUND 1" in feedback


def test_review_issues_are_sent_back_then_approved_and_the_loop_is_bounded(tmp_path):
    parent, fs, sch, proj = setup(tmp_path, "hybrid", [T("a")])
    sch.reviewer = reviewer_says({"verdict": "changes", "issues": ["src/x.py: no input check"]}, {"verdict": "approve", "issues": []})
    asyncio.run(sch.start(proj, parent))
    finish(parent, "a")
    asyncio.run(sch.advance(proj, parent))
    assert statuses(parent)["a"] == "fixing" and "no input check" in fs.resumed[0][1]
    finish(parent, "a")                                                                   # the agent fixed it
    asyncio.run(sch.advance(proj, parent))
    assert statuses(parent)["a"] == "done" and len(parent.load()["graph"]["tasks"][0]["reviews"]) == 2
    # a task that never gets better stops after max_fix_rounds and waits for the owner
    parent2, fs2, sch2, proj2 = setup(tmp_path / "two", "hybrid", [T("z")])
    sch2.reviewer = reviewer_says(*[{"verdict": "changes", "issues": ["still wrong"]}] * 5)
    asyncio.run(sch2.start(proj2, parent2))
    for _ in range(4):
        finish(parent2, "z")
        asyncio.run(sch2.advance(proj2, parent2))
    t = parent2.load()["graph"]["tasks"][0]
    assert t["status"] == "failed" and t["rounds"] == 2 and "still wrong" in t["reason"] and len(fs2.resumed) == 2


def test_a_reviewer_that_breaks_does_not_stop_the_run_and_review_can_be_switched_off(tmp_path):
    parent, fs, sch, proj = setup(tmp_path, "hybrid", [T("a")])

    async def broken(*a):
        raise RuntimeError("model gone")
    sch.reviewer = broken
    asyncio.run(sch.start(proj, parent))
    finish(parent, "a")
    asyncio.run(sch.advance(proj, parent))
    assert statuses(parent)["a"] == "done"
    parent3, fs3, sch3, proj3 = setup(tmp_path / "off", "hybrid", [T("a")])
    sch3.set_plan(parent3, "hybrid", [T("a")], review=False)
    asyncio.run(sch3.start(proj3, parent3))
    finish(parent3, "a", tests=False)                                                     # (tests are the child's own gate; with review off the result is taken as it is)
    asyncio.run(sch3.advance(proj3, parent3))
    assert statuses(parent3)["a"] == "done"


def test_the_reviewer_reply_is_read_defensively():
    from app.orchestrator import codereview as cr
    assert cr.parse('{"verdict":"changes","issues":["a bug in x.py"]}') == {"verdict": "changes", "issues": ["a bug in x.py"]}
    assert cr.parse("looks fine")["verdict"] == "approve"
    assert cr.parse('{"verdict":"changes","issues":[]}')["verdict"] == "approve"


# ------------------------------------------------------------------ real git: the diff for the reviewer, early conflict detection, and the fix round resuming the same branch
import shutil
import subprocess

needs_git = pytest.mark.skipif(not shutil.which("git"), reason="git is not installed")


def run(cwd, *a):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=cwd, check=True, capture_output=True)


@needs_git
def test_diff_for_the_reviewer_and_conflicts_between_branches(tmp_path):
    from app.orchestrator import gitwork
    run(tmp_path, "init", "-b", "main")
    (tmp_path / "f.txt").write_text("one\ntwo\nthree\n")
    (tmp_path / "g.txt").write_text("g\n")
    run(tmp_path, "add", "."); run(tmp_path, "commit", "-m", "base")
    base = gitwork.git(tmp_path, "rev-parse", "HEAD")
    for name, text in (("a", "ONE\ntwo\nthree\n"), ("b", "uno\ntwo\nthree\n")):
        run(tmp_path, "checkout", "-b", name, base)
        (tmp_path / "f.txt").write_text(text)
        run(tmp_path, "commit", "-am", name)
    run(tmp_path, "checkout", "-b", "c", base)
    (tmp_path / "g.txt").write_text("changed\n")
    run(tmp_path, "commit", "-am", "c")
    assert "-one" in gitwork.diff_text(tmp_path, base, "a") and "+ONE" in gitwork.diff_text(tmp_path, base, "a")
    assert len(gitwork.diff_text(tmp_path, base, "a", limit=20)) < 120
    assert gitwork.merge_conflicts(tmp_path, "a", "b") == ["f.txt"]                  # the same line changed two ways
    assert gitwork.merge_conflicts(tmp_path, "a", "c") == []                         # different files: clean
    assert gitwork.git(tmp_path, "status", "--porcelain") == ""                      # nothing was touched


def test_a_fix_round_runs_the_building_stage_again_on_the_same_child(tmp_path):
    from app.orchestrator.spawner import Spawner
    launched = []

    async def launch(proj, store, n, feedback=""):
        launched.append((store.pipeline, n, feedback))
        return {}
    parent = Store(str(tmp_path), "main")
    from app.orchestrator.state import add_pipeline
    entry = add_pipeline(str(tmp_path), "kid", parent="main")
    child = Store(str(tmp_path), entry["id"])
    cs = child.load()
    for k in ("1", "2", "3", "4", "5", "6", "7"):
        cs["stages"][k]["status"] = "approved"
    child.save(cs)
    rec = {**kids.new_record(entry["id"], "kid", "r", ["src/"]), "status": "done", "branch": "suvai/main/kid", "in_main": True}
    parent.mutate({}, lambda s: s["children"].append(rec))
    sp = Spawner(launch, lambda *_: False)
    assert asyncio.run(sp.resume({"path": str(tmp_path)}, parent, entry["id"], "REVIEW ROUND 1: fix x", 1)) is True
    assert launched == [(entry["id"], 5, "REVIEW ROUND 1: fix x")]
    now = parent.load()["children"][0]
    assert now["status"] == "running" and now["branch"] == "suvai/main/kid" and now["resume"] is None and now["rounds"] == 1
    stages = child.load()["stages"]
    assert [stages[k]["status"] for k in "1234"] == ["approved"] * 4 and [stages[k]["status"] for k in "567"] == ["stale"] * 3     # build, test and verify again
    assert asyncio.run(sp.resume({"path": str(tmp_path)}, parent, entry["id"], "again", 2)) is False                                # only a finished child can be sent back


# ------------------------------------------------------------------ resources: queue for memory, one copy of a model, a limit on requests, tokens per task
from app.orchestrator import resources as res  # noqa: E402

GB = 1e9
SIZES = {"big:70b": 40 * GB, "small:7b": 5 * GB, "other:30b": 18 * GB}


def test_memory_rules_nothing_active_always_starts_a_loaded_model_is_shared_a_new_one_must_fit():
    mem = {"gpu": {"free": 20 * GB, "total": 24 * GB}, "ram_available": 64 * GB}
    assert res.decide("big:70b", SIZES, set(), set(), 0, mem) == (True, "")                              # nothing active: never wait for ever
    assert res.decide("big:70b", SIZES, {"big:70b"}, set(), 1, mem)[0] is True                           # already loaded: one copy serves both
    assert res.decide("big:70b", SIZES, set(), {"big:70b"}, 1, mem)[0] is True                           # an active task uses it
    ok, why = res.decide("big:70b", SIZES, set(), {"small:7b"}, 1, mem)
    assert ok is False and "waiting for memory" in why and "big:70b" in why                              # 46 GB does not fit in 20 GB of VRAM
    assert res.decide("small:7b", SIZES, set(), {"other:30b"}, 1, mem)[0] is True                        # 5.75 GB fits
    assert res.decide("unknown:1b", SIZES, set(), {"small:7b"}, 1, mem)[0] is True                       # not measurable: not held back
    assert res.decide("big:70b", SIZES, set(), {"small:7b"}, 1, {"gpu": None, "ram_available": None})[0] is True


def test_warm_models_are_offered_first():
    tasks = [{"id": "a"}, {"id": "b"}, {"id": "c"}]
    assert [t["id"] for t in res.order(tasks, {"a": "x", "b": "y", "c": "x"}, {"y"}, set())] == ["b", "a", "c"]


def make_hooks(sch, loaded, free_gb, sizes=SIZES, models=None):
    models = models or {}

    async def resolve(parent, t):
        return t["model"], t["model"] or models.get(t["id"], "small:7b")

    async def memory():
        return {"sizes": dict(sizes), "loaded": set(loaded), "mem": {"gpu": {"free": free_gb * GB, "total": 24 * GB}, "ram_available": None}}
    sch.resolve, sch.memory = resolve, memory


def test_a_task_that_needs_another_big_model_waits_until_a_running_task_finishes(tmp_path):
    parent, fs, sch, proj = setup(tmp_path, "parallel", [T("a", model="small:7b"), T("b", model="big:70b")], mc=2)
    make_hooks(sch, {"small:7b"}, free_gb=20)
    asyncio.run(sch.start(proj, parent))
    st = statuses(parent)
    assert st == {"a": "running", "b": "pending"}                                                         # b would need a second, big copy: queued
    assert parent.load()["graph"]["tasks"][1]["reason"].startswith("waiting for memory")
    finish(parent, "a")
    asyncio.run(sch.advance(proj, parent))
    assert statuses(parent)["b"] == "running" and parent.load()["graph"]["tasks"][1]["reason"] == ""      # nothing else active: it starts


def test_tasks_sharing_one_model_run_together_and_the_warm_one_goes_first(tmp_path):
    parent, fs, sch, proj = setup(tmp_path, "parallel", [T("a", model="other:30b"), T("b", model="small:7b"), T("c", model="small:7b")], mc=2)
    make_hooks(sch, {"small:7b"}, free_gb=3)                                                              # almost no free memory, small:7b already loaded
    asyncio.run(sch.start(proj, parent))
    assert statuses(parent) == {"a": "pending", "b": "running", "c": "running"}                           # the loaded model first; both share it; a waits


def test_a_model_forced_by_role_and_the_inference_limit(tmp_path):
    parent, fs, sch, proj = setup(tmp_path, "hybrid", [T("a", role="architecture")], mc=2)
    sch.set_plan(parent, "hybrid", [T("a", role="architecture")], max_inference=1)

    async def resolve(parent, t):
        return "thinker:32b", "thinker:32b"
    sch.resolve = resolve
    asyncio.run(sch.start(proj, parent))
    assert fs.calls[0]["model"] == "thinker:32b"
    from app.core.gate import GATE
    assert GATE.limit == 1 and sch.view(parent)["inference"]["limit"] == 1
    finish(parent, "a")
    asyncio.run(sch.advance(proj, parent))
    assert GATE.limit == 0                                                                                # the plan ended: no limit again


def test_the_gate_holds_back_requests_over_the_limit():
    from app.core.gate import InferenceGate

    async def go():
        g = InferenceGate()
        g.set_limit(2)
        order = []

        async def call(i):
            async with g.slot():
                order.append(("in", i, g.active))
                await asyncio.sleep(0.05)
            order.append(("out", i))
        await asyncio.gather(*(call(i) for i in range(5)))
        return g, order
    g, order = asyncio.run(go())
    assert g.peak == 2 and g.served == 5 and g.active == 0 and max(o[2] for o in order if o[0] == "in") == 2


def test_tokens_and_time_per_task_are_summed():
    rows = [{"task": "a", "prompt_tokens": 100, "completion_tokens": 50, "calls": 3, "ms": 4000}, {"task": "b", "prompt_tokens": 10, "completion_tokens": 5, "calls": 1, "ms": 500}]
    assert res.summarize(rows) == {"prompt_tokens": 110, "completion_tokens": 55, "calls": 4, "ms": 4500, "tokens": 165}


def test_the_api_reports_resources_and_usage(tmp_path):
    from ..workspace.test_layout import make
    client, _ = make(tmp_path)
    proj = tmp_path / "p"
    proj.mkdir()
    pid = client.post("/api/orchestrator/projects", json={"path": str(proj)}).json()["project"]["id"]
    client.put(f"/api/orchestrator/{pid}/tasks", json={"mode": "hybrid", "max_inference": 2, "tasks": [T("a")]})
    got = client.get(f"/api/orchestrator/{pid}/tasks/resources").json()
    assert set(got) >= {"memory", "loaded", "sizes", "inference", "usage", "waiting"} and got["usage"]["total"]["tokens"] == 0
    assert client.get(f"/api/orchestrator/{pid}/tasks").json()["max_inference"] == 2


# ------------------------------------------------------------------ controls, the database copy, the dashboard's data
def test_pause_stops_new_work_resume_continues_and_cancel_stops_what_runs(tmp_path):
    parent, fs, sch, proj = setup(tmp_path, "hybrid", [T("a"), T("b", ["a"]), T("c", ["a"])], mc=3)
    stopped = []

    async def stopper(p, par, cid):
        stopped.append(cid)
        kids.update_child(par, cid, status="stopped", reason="You cancelled it.")
    sch.stopper = stopper
    asyncio.run(sch.start(proj, parent))
    asyncio.run(sch.pause(proj, parent))
    finish(parent, "a")
    asyncio.run(sch.advance(proj, parent))
    assert statuses(parent) == {"a": "reviewing", "b": "pending", "c": "pending"}                  # paused: the finished task is not reviewed yet, nothing new starts
    asyncio.run(sch.resume(proj, parent))
    assert statuses(parent) == {"a": "done", "b": "running", "c": "running"}
    asyncio.run(sch.cancel(proj, parent, "b"))
    assert stopped == ["b"] and statuses(parent)["b"] == "stopped" and statuses(parent)["c"] == "running"
    asyncio.run(sch.cancel(proj, parent))                                                           # the whole plan
    assert stopped == ["b", "c"] and statuses(parent)["c"] == "stopped" and parent.load()["graph"]["started"] is False
    with pytest.raises(tg.PlanError):
        asyncio.run(sch.cancel(proj, parent))                                                       # nothing left to cancel
    with pytest.raises(tg.PlanError):
        asyncio.run(sch.pause(proj, parent))


def test_cancelling_a_task_blocks_what_waits_for_it(tmp_path):
    parent, fs, sch, proj = setup(tmp_path, "hybrid", [T("a"), T("b", ["a"])])
    asyncio.run(sch.start(proj, parent))
    kids.update_child(parent, "a", status="stopped")
    asyncio.run(sch.cancel(proj, parent, "a"))
    assert statuses(parent) == {"a": "stopped", "b": "blocked"}


def test_the_database_copy_lists_sessions_tasks_and_status_events(tmp_path):
    from app.core.database import Database
    from app.orchestrator.mirror import PlanMirror
    db = Database(tmp_path / "x.db")
    m = PlanMirror(db)
    parent, fs, sch, proj = setup(tmp_path, "hybrid", [T("a"), T("b", ["a"])])
    sch.publish = lambda par, v: m.save(1, par.pipeline, v, "build it")
    asyncio.run(sch.start(proj, parent))
    finish(parent, "a")
    asyncio.run(sch.advance(proj, parent))
    s = m.sessions()[0]
    assert s["mode"] == "hybrid" and s["total"] == 2 and s["done"] == 1 and s["request"] == "build it"
    assert {t["task"]: t["status"] for t in m.tasks(1, "main")} == {"a": "done", "b": "running"}
    ev = [e["detail"] for e in m.events(1, "main")]
    assert any("-> running" in d for d in ev) and any("running -> reviewing" in d or "-> done" in d for d in ev)


def test_the_api_has_the_controls_the_task_log_and_the_sessions_list(tmp_path):
    from ..workspace.test_layout import make
    client, _ = make(tmp_path)
    proj = tmp_path / "p"
    proj.mkdir()
    pid = client.post("/api/orchestrator/projects", json={"path": str(proj)}).json()["project"]["id"]
    client.put(f"/api/orchestrator/{pid}/tasks", json={"mode": "hybrid", "tasks": [T("a")]})
    assert client.post(f"/api/orchestrator/{pid}/tasks/pause").status_code == 409              # not running
    assert client.post(f"/api/orchestrator/{pid}/tasks/resume").status_code == 409
    assert client.post(f"/api/orchestrator/{pid}/tasks/cancel", json={"task": "zz"}).status_code == 409
    assert client.post(f"/api/orchestrator/{pid}/tasks/cancel", json={}).status_code == 200                # a plan that was not started: its waiting tasks are cancelled
    assert client.post(f"/api/orchestrator/{pid}/tasks/cancel", json={}).status_code == 409               # nothing left
    log = client.get(f"/api/orchestrator/{pid}/tasks/a/log").json()
    assert log["steps"] == [] and log["reviews"] == []
    assert client.get(f"/api/orchestrator/{pid}/tasks/zz/log").status_code == 404
    assert client.get("/api/orchestrator/team/sessions").status_code == 200


def test_a_tasks_permission_question_is_listed_and_can_be_answered(tmp_path):
    """A task's agent runs in a child pipeline: its question must reach the Team page, or the task waits for ever with no sign of why."""
    from ..workspace.test_layout import make
    client, app = make(tmp_path)
    proj = tmp_path / "p"
    proj.mkdir()
    pid = client.post("/api/orchestrator/projects", json={"path": str(proj)}).json()["project"]["id"]
    client.put(f"/api/orchestrator/{pid}/tasks", json={"mode": "hybrid", "tasks": [T("a")]})
    assert client.get(f"/api/orchestrator/{pid}/tasks/asks").json() == {"asks": []}
    parent = Store(str(proj), "main")
    child = Store(str(proj), "kid")
    cs = child.load()
    cs["session_id"] = 4242
    child.save(cs)
    parent.mutate({}, lambda s: s["graph"]["tasks"][0].update(status="running", child="kid"))

    class Fut:
        def __init__(self): self.value = None
        def done(self): return self.value is not None
        def set_result(self, v): self.value = v
    fut = Fut()
    rt = type("RT", (), {})()
    rt.pending = {"q1": (fut, {"id": "q1", "action": "run_command", "target": "pytest -q"})}
    rt.respond = lambda i, d: fut.set_result(d) or True
    app.state.runtimes[4242] = rt
    got = client.get(f"/api/orchestrator/{pid}/tasks/asks").json()["asks"]
    assert got == [{"task": "a", "id": "q1", "action": "run_command", "target": "pytest -q", "child": "kid"}]
    assert client.post(f"/api/orchestrator/{pid}/tasks/a/answer", json={"id": "nope", "decision": "once"}).status_code == 404
    assert client.post(f"/api/orchestrator/{pid}/tasks/a/answer", json={"id": "q1", "decision": "bogus"}).status_code == 422
    assert client.post(f"/api/orchestrator/{pid}/tasks/a/answer", json={"id": "q1", "decision": "once"}).json() == {"ok": True}
    assert fut.value == "once"
