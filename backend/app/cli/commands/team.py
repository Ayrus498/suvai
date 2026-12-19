"""/team: the multi-agent plan of the project in the current folder, from the terminal. It talks to the same backend as the desktop app, so both show and control one plan (the state lives in the
project's `.suvai/` folder and the database, not in either program)."""
from __future__ import annotations

ICON = {"pending": "·", "queued": "…", "running": "▶", "reviewing": "🔍", "fixing": "🔧", "done": "✓", "failed": "✗", "stopped": "■", "blocked": "⛔"}
HELP = ("/team                      the plan: each task, its agent, status and cost\n"
        "/team plan [mode] [text]   break the request into tasks with the planning model (mode: linear, parallel or hybrid; text: the request) and ask before saving\n"
        "/team start                start the saved plan\n"
        "/team pause | resume       stop starting new tasks / continue\n"
        "/team cancel [task]        cancel a task, or the whole plan\n"
        "/team retry <task> [model] run a task that failed again, optionally with another model\n"
        "/team log <task>           what a task's agent did\n"
        "/team resources            free memory, loaded models, request limit and tokens")


def fmt_secs(n: int) -> str:
    return f"{n // 60}m{n % 60:02d}s" if n >= 60 else f"{n}s"


def render_plan(v: dict) -> list[str]:
    """The plan as lines of text."""
    if not v["tasks"]:
        return ["No plan yet. Write a request, then /team plan."]
    p, u = v["progress"], {x["task"]: x for x in v["usage"]["tasks"]}
    head = f"{v['mode']} · up to {v['max_concurrent']} at once · {p['done']}/{p['total']} done ({p['percent']}%)" + (" · PAUSED" if v.get("paused") else "") + ("" if v["started"] else " · not started")
    lines = [head]
    for t in v["tasks"]:
        x = u.get(t["id"], {})
        deps = f" after {', '.join(t['depends_on'])}" if t["depends_on"] else ""
        cost = f"  {x.get('prompt_tokens', 0) + x.get('completion_tokens', 0)} tok {fmt_secs(x.get('elapsed_s', 0))}" if x.get("calls") else ""
        extra = f" · fix round {t['rounds']}" if t["rounds"] else ""
        lines.append(f" {ICON.get(t['status'], '?')} {t['id']:<12} {t['role']:<12} {t['status']:<9}{deps}{extra}{cost}")
        if t["reason"] and t["status"] in ("failed", "blocked", "stopped", "pending"):
            lines.append(f"      {t['reason']}")
    tot = v["usage"]["total"]
    if tot["tokens"]:
        lines.append(f" total {tot['tokens']} tokens in {tot['calls']} model calls, {fmt_secs(tot['elapsed_s'])}")
    return lines


def render_draft(d: dict) -> list[str]:
    lines = [f"Plan drafted by {d['model']}:"]
    for t in d["tasks"]:
        deps = f" after {', '.join(t['depends_on'])}" if t["depends_on"] else ""
        lines.append(f"  {t['id']:<12} {t['role']:<12}{deps}  {t['title']}  [{', '.join(t['write_set']) or 'whole project'}]")
    return lines
