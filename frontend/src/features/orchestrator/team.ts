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
