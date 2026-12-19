---
title: "Multi-agent orchestration: configuration and use"
tags: [suvai, orchestrator, multi-agent]
updated: 2026-12-19
---

# Multi-agent orchestration

The Orchestrator can run one request as a **team plan**: the request is split into small tasks, each given to a specialist agent, and the tasks run one after another (**linear**), together (**parallel**) or as soon as what they need is done (**hybrid**). It is built on the Orchestrator you already have, not beside it: every task is a *child pipeline* (own documents, own git worktree and branch, own write-set lock, the project's permissions), so isolation, permissions and the owner-approved merge work as before. A pipeline with no plan behaves exactly as it always did.

Everything is local: planning, work and review use your Ollama models; nothing needs the cloud.

## The workflow

1. **Request.** Write the request in the pipeline.
2. **Draft.** *Team → Draft a plan* (or `/team plan`): the planning model returns tasks with a role, the folders each may write, and the tasks each depends on. You review the draft; nothing is saved or started until you say so.
3. **Mode.** Choose linear, parallel or hybrid and how many tasks may run at once (1–6), then *Save plan*.
4. **Start.** Tasks whose dependencies are done start, up to the limit. Each runs the normal staged pipeline in its own worktree.
5. **Check.** When a task finishes, its own tests are read; if they pass, an independent **review agent** reads the diff of the task's branch and approves or lists issues.
6. **Send back.** Failed tests or review issues go back to the *same agent* on the *same branch*, which fixes them (up to `max_fix_rounds`, default 2). A task still failing after that stops as *failed* with the feedback, for you to retry or reassign.
7. **Integrate.** When every task has finished, the merge waits for **your approval** (always). Tasks that did not pass are never merged. A conflict stops the merge and lists the files; an early warning is shown as soon as a task would conflict with one already done.
8. **Deliver.** The merged work is in a new branch `suvai/<pipeline>/merged`; your own branch is never touched or pushed.

## The three modes

| Mode | Runs | Dependencies |
|---|---|---|
| `linear` | one task at a time, in order; stops at a failure | implied by the order |
| `parallel` | independent tasks together | refused: use hybrid |
| `hybrid` | a task starts when everything it depends on is done; independent ones together | honoured |

Parallel and hybrid need a git repository (children run one at a time without one). Two tasks never write the same paths at once: each task's `write_set` is a lock, and a task whose paths are held waits.

## Roles and models

Roles: `frontend`, `backend`, `database`, `testing`, `architecture`, `review`, `general`. A role gives the agent its instructions. Models:

* A task's own `model` always wins (set it in the plan, or reassign on retry).
* `architecture` tasks use the planning (reasoning) model, `review` tasks the review model; other roles use the pipeline's normal per-phase models (Models are discovered from Ollama; nothing is hard-coded).
* The reviewer prefers an installed model *other than* the one that wrote the code.

## Resources

* **Memory queue.** Before a task starts, its model is compared with the models already loaded and the free VRAM (or RAM without a GPU). A task on an already-loaded model always starts (one copy serves several requests: no second copy is loaded). A task that needs a *different* model starts only if it fits (size + 15%); otherwise it waits with the reason shown and starts when a running task finishes. With nothing running, a task always starts.
* **Request limit.** `max_inference` (0–6, default 0 = no limit) caps simultaneous model requests across all agents while a parallel or hybrid plan runs.
* **Usage.** Tokens, model calls and time per task and in total.

## Controls

*Start*, *Pause* (running tasks finish; nothing new starts and nothing is reviewed), *Resume*, *Cancel* (a task, which blocks what depends on it, or the whole plan), *Retry* (a failed or stopped task, optionally with another model or role).

## Where to use it

**Desktop:** Orchestrator → **Team** (plan, order of work, task cards with reviews and logs, computer, sessions across projects). **Terminal:** `/team` (alias `/agents`): `plan [mode] [request]`, `start`, `pause`, `resume`, `cancel [task]`, `retry <task> [model]`, `log <task>`, `resources`. Both talk to the same backend and read the same plan, so you can start in one and watch in the other.

## Configuration

Plan fields (`PUT /api/orchestrator/{pid}/tasks`):

| Field | Default | Meaning |
|---|---|---|
| `mode` | `linear` (no plan) | `linear`, `parallel`, `hybrid` |
| `max_concurrent` | 2 | tasks at once, 1–6 |
| `review` | true | tests + independent review before a task counts as done |
| `max_fix_rounds` | 2 | times a task is sent back (0–5) |
| `max_inference` | 0 | simultaneous model requests (0 = no limit) |
| `tasks[]` | – | `id`, `title`, `role`, `request`, `write_set`, `depends_on`, optional `model`; at most 12 tasks |

## API

`GET/PUT /api/orchestrator/{pid}/tasks`, `POST …/tasks/draft`, `…/start`, `…/pause`, `…/resume`, `…/cancel`, `POST …/tasks/{id}/retry`, `GET …/tasks/{id}/log`, `GET …/tasks/resources`, `GET /api/orchestrator/team/sessions`. Add `?pipeline=<id>` for a pipeline other than `main`.

## Where state lives

The plan is in the pipeline's `state.json` under `.suvai/` (source of truth, travels with the project). A copy is kept in SQLite (`orch_plans`, `orch_tasks`, `orch_events`) for the cross-project session list and the history of status changes.

## Safety

Each task is a normal pipeline: the project's permission mode applies (approval prompts, protected env files and credentials, destructive operations), writes are confined to the task's `write_set` plus its own documents, and the sandbox applies when enabled. Cancelling stops running work and kills its commands. Pausing and cancelling never delete a branch or worktree; nothing is committed to your branch or pushed.

## Limits

Review tokens are not counted in the usage figures (the review runs outside the recorded conversation). The memory check works from sizes Ollama reports and free memory the system reports; when either is unknown the task is not held back.
