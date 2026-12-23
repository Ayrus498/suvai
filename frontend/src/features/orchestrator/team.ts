import type { TeamPlan, TeamStatus, TeamTask } from "../../services/types";

export const TEAM_TONE: Record<TeamStatus, string> = { pending: "text-muted", queued: "text-warn", running: "text-accent", reviewing: "text-accent", fixing: "text-warn", done: "text-ok", failed: "text-danger", stopped: "text-muted", blocked: "text-danger" };
export const ACTIVE: TeamStatus[] = ["running", "queued", "reviewing", "fixing"];
export const isActive = (t: TeamTask) => ACTIVE.includes(t.status);
export const canRetry = (t: TeamTask) => t.status === "failed" || t.status === "stopped";
export const canCancel = (t: TeamTask) => t.status === "pending" || isActive(t);

export const gb = (n: number | null | undefined) => (n == null ? "n/a" : `${(n / 1e9).toFixed(1)} GB`);
export const tokens = (n: number) => (n >= 1e6 ? `${(n / 1e6).toFixed(1)}M` : n >= 1e3 ? `${(n / 1e3).toFixed(1)}k` : String(n));
export const secs = (n: number) => (n >= 3600 ? `${Math.floor(n / 3600)}h ${Math.floor((n % 3600) / 60)}m` : n >= 60 ? `${Math.floor(n / 60)}m ${n % 60}s` : `${n}s`);

/** What the plan can do now: which controls the dashboard offers. */
export function controls(p: TeamPlan): { start: boolean; pause: boolean; resume: boolean; cancel: boolean } {
  const live = p.tasks.some(isActive);
  return { start: p.tasks.length > 0 && !p.started && !live && p.tasks.some((t) => t.status === "pending"), pause: p.started && !p.paused, resume: p.started && p.paused, cancel: p.tasks.some(canCancel) };
}

/** The plan's text for a task row: what it waits for, and why it has not started. */
export function waitingLine(t: TeamTask, byId: Record<string, TeamTask>): string {
  if (t.status !== "pending") return "";
  if (t.reason) return t.reason;
  const open = t.depends_on.filter((d) => byId[d]?.status !== "done");
  return open.length ? `waits for ${open.join(", ")}` : "ready";
}

export interface TeamStatusIn {
  plan: TeamPlan | null;
  asks: number;                                           // permission questions of the tasks' agents
  pipeline: { running: boolean; stage: string };           // the pipeline of this page (one agent, no plan)
  usage?: Record<string, { calls: number }>;
}
export interface TeamStatusOut { tone: "busy" | "wait" | "ok" | "idle" | "bad"; headline: string; lines: string[] }

/** What the team is doing or waiting for, in words: shown at the top of the Team page, so it is never blank. */
export function teamStatus({ plan, asks, pipeline, usage }: TeamStatusIn): TeamStatusOut {
  if (!plan) return { tone: "busy", headline: "Reading the team's plan…", lines: ["Asking the backend for the plan, the computer's memory and the running tasks. This fills in as each answer arrives."] };
  const tasks = plan.tasks;
  const by = Object.fromEntries(tasks.map((t) => [t.id, t]));
  const lines: string[] = [];
  if (!tasks.length) {
    return pipeline.running
      ? { tone: "busy", headline: `${pipeline.stage} is running: one agent works on the whole request.`, lines: ["There is no team plan, so the pipeline's own agent does everything, phase by phase. To split the work between several agents, draft a plan once this phase is done."] }
      : { tone: "idle", headline: "No team plan yet.", lines: ["Send a request in the pipeline, then draft a plan: the planning model splits it into tasks for several agents."] };
  }
  const running = tasks.filter((t) => t.status === "running"), reviewing = tasks.filter((t) => t.status === "reviewing"), fixing = tasks.filter((t) => t.status === "fixing");
  const queued = tasks.filter((t) => t.status === "queued"), pending = tasks.filter((t) => t.status === "pending");
  for (const t of running) lines.push(`${t.id} (${t.role}): ${usage?.[t.id]?.calls ? "working with its model: writing and testing" : "starting: loading its model and waiting for the first answer"}`);
  for (const t of reviewing) lines.push(`${t.id}: reviewing. The tests are read, then a second model reads the code changes and says approve or changes.`);
  for (const t of fixing) lines.push(`${t.id}: fixing what the review or the tests found (round ${t.rounds}).`);
  for (const t of queued) lines.push(`${t.id}: waiting for the files another task is writing (its write set is locked).`);
  for (const t of pending) { const w = waitingLine(t, by); if (w && w !== "ready") lines.push(`${t.id}: ${w}`); else if (plan.started) lines.push(`${t.id}: ready, starts when there is room (${plan.max_concurrent} at once).`); }
  const p = plan.progress;
  if (asks > 0) return { tone: "wait", headline: `Waiting for you: ${asks === 1 ? "an agent asks" : `${asks} agents ask`} for permission.`, lines: ["They cannot go on until you answer (see the yellow box).", ...lines] };
  if (!plan.started) {
    const ended = p.done + p.failed + p.blocked + p.stopped === p.total && p.total > 0;
    return ended ? { tone: p.done === p.total ? "ok" : "bad", headline: `The plan finished: ${p.done} of ${p.total} tasks done.`, lines: p.done < p.total ? ["Retry the tasks that did not finish."] : [] }
      : { tone: "idle", headline: `Plan ready: ${tasks.length} tasks, not started.`, lines: ["Press Start to run it."] };
  }
  if (plan.paused) return { tone: "wait", headline: "Paused: running tasks finish, nothing new starts.", lines };
  if (running.length + reviewing.length + fixing.length > 0) {
    const bits = [running.length && `${running.length} working`, reviewing.length && `${reviewing.length} in review`, fixing.length && `${fixing.length} fixing`].filter(Boolean).join(", ");
    return { tone: "busy", headline: `${bits}.`, lines };
  }
  return { tone: "wait", headline: "Waiting: nothing is running right now.", lines: lines.length ? lines : ["The next task starts as soon as the computer has memory for its model."] };
}
