"""The independent code-review agent of a multi-agent run. It sees only what a reviewer needs: the task, the files changed and the diff of the task's branch, and what the tests said. It never writes
files; it answers with a verdict and the issues. The model is called once (not as a tool-using agent), so a review costs one request."""
from __future__ import annotations

import json
import re

MAX_ISSUES = 8


def messages(task: dict, diff: str, changed: list[str], tests: dict) -> list[dict]:
    system = ("You are an independent code reviewer. Judge ONLY the change shown, against the task. Look for: the task not done, bugs, missing error handling, security problems (secrets in code, "
              "unsafe paths or commands), tests that do not test anything, and edits outside the task. Do not ask for style changes. Reply with JSON only: "
              '{"verdict":"approve"|"changes","issues":["one concrete problem, naming the file and what to do"]}. Approve when there is nothing that must be fixed.')
    user = (f"TASK ({task['role']}): {task['title']}\n{task['request'][:1500]}\n\nFILES CHANGED: {', '.join(changed[:40]) or '(unknown)'}\n"
            f"TESTS: {'passed' if tests.get('passed') else 'not run' if tests.get('passed') is None else 'failed'}\n\nDIFF:\n{diff or '(no diff available)'}")
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def parse(reply: str) -> dict:
    """{"verdict": "approve"|"changes", "issues": [...]} from the model's reply. An unreadable reply is an approval with a note: a reviewer that cannot answer must not block the run (the tests and
    the owner's merge approval still stand)."""
    m = re.search(r"\{.*\}", reply or "", re.S)
    try:
        data = json.loads(m.group(0)) if m else None
    except ValueError:
        data = None
    if not isinstance(data, dict) or data.get("verdict") not in ("approve", "changes"):
        return {"verdict": "approve", "issues": [], "note": "The reviewer's answer could not be read; the change was not blocked."}
    issues = [str(i).strip()[:400] for i in data.get("issues", []) if str(i).strip()] if isinstance(data.get("issues"), list) else []
    if data["verdict"] == "changes" and not issues:
        return {"verdict": "approve", "issues": [], "note": "The reviewer asked for changes but named none."}
    return {"verdict": data["verdict"], "issues": issues[:MAX_ISSUES]}


def feedback_text(tests: dict, issues: list[str], round_: int) -> str:
    """What goes back to the agent that wrote the change."""
    parts = [f"REVIEW ROUND {round_}: your change was checked and needs fixing. Fix only these, keep everything else."]
    if tests.get("passed") is not True:
        failing = ", ".join(tests.get("failing") or []) or "see the test results document"
        parts.append(f"The tests did not pass: {failing}. Read docs/07-test-results.md, fix the cause in the code (not the test) and run them again.")
    parts += [f"- {i}" for i in issues]
    return "\n".join(parts)
