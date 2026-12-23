import { describe, expect, it } from "vitest";
import type { TeamPlan, TeamTask } from "../../services/types";
import { canCancel, canRetry, controls, gb, secs, teamStatus, tokens, waitingLine } from "./team";

const task = (id: string, status: TeamTask["status"], over: Partial<TeamTask> = {}): TeamTask => ({ id, title: id, role: "backend", request: "x", write_set: [], depends_on: [], model: "", status, child: null, attempts: 0, reason: "", rounds: 0, reviews: [], ...over });
const plan = (tasks: TeamTask[], over: Partial<TeamPlan> = {}): TeamPlan => ({ mode: "hybrid", paused: false, max_concurrent: 2, started: false, review: true, max_fix_rounds: 2, max_inference: 0,
  inference: { limit: 0, active: 0, waiting: 0, peak: 0, served: 0 }, tasks, waves: [], roles: {}, modes: [], progress: { total: tasks.length, done: 0, failed: 0, blocked: 0, stopped: 0, running: 0, percent: 0 },
  usage: { tasks: [], total: { tokens: 0, calls: 0, ms: 0, elapsed_s: 0 } }, ...over });

describe("team dashboard rules", () => {
  it("offers start only for a saved plan that is not running", () => {
    expect(controls(plan([])).start).toBe(false);
    expect(controls(plan([task("a", "pending")])).start).toBe(true);
    const run = controls(plan([task("a", "running")], { started: true }));
    expect(run).toMatchObject({ start: false, pause: true, resume: false, cancel: true });
  });
  it("offers resume, not pause, while paused", () => {
    expect(controls(plan([task("a", "running")], { started: true, paused: true }))).toMatchObject({ pause: false, resume: true });
  });
  it("retry is for failed or stopped tasks, cancel for waiting or running ones", () => {
    expect(canRetry(task("a", "failed"))).toBe(true);
    expect(canRetry(task("a", "blocked"))).toBe(false);
    expect(canRetry(task("a", "done"))).toBe(false);
    expect(canCancel(task("a", "pending"))).toBe(true);
    expect(canCancel(task("a", "reviewing"))).toBe(true);
    expect(canCancel(task("a", "done"))).toBe(false);
  });
  it("says what a pending task waits for, or why the computer holds it", () => {
    const a = task("a", "running"), b = task("b", "pending", { depends_on: ["a"] }), c = task("c", "pending", { reason: "waiting for memory: big needs 46 GB" });
    const by = { a, b, c };
    expect(waitingLine(b, by)).toBe("waits for a");
    expect(waitingLine(c, by)).toMatch(/waiting for memory/);
    expect(waitingLine(task("d", "pending"), by)).toBe("ready");
    expect(waitingLine(a, by)).toBe("");
  });
  it("formats sizes, tokens and time", () => {
    expect(gb(24e9)).toBe("24.0 GB");
    expect(gb(null)).toBe("n/a");
    expect([tokens(950), tokens(12300), tokens(2_500_000)]).toEqual(["950", "12.3k", "2.5M"]);
    expect([secs(9), secs(75), secs(3720)]).toEqual(["9s", "1m 15s", "1h 2m"]);
  });
});

describe("what the team says it is doing", () => {
  const idle = { running: false, stage: "" };
  it("is never blank: it says it is reading the plan", () => {
    expect(teamStatus({ plan: null, asks: 0, pipeline: idle }).headline).toMatch(/Reading the team/);
  });
  it("with no plan, says the pipeline's single agent is working", () => {
    const s = teamStatus({ plan: plan([]), asks: 0, pipeline: { running: true, stage: "Requirements" } });
    expect(s.tone).toBe("busy");
    expect(s.headline).toMatch(/Requirements is running/);
    expect(teamStatus({ plan: plan([]), asks: 0, pipeline: idle }).headline).toMatch(/No team plan yet/);
  });
  it("says what each running task and review is doing, and what waits", () => {
    const p = plan([task("a", "running"), task("b", "reviewing"), task("c", "pending", { depends_on: ["a"] }), task("d", "queued")], { started: true });
    const s = teamStatus({ plan: p, asks: 0, pipeline: idle });
    expect(s.headline).toBe("1 working, 1 in review.");
    expect(s.lines.join("\n")).toMatch(/a \(backend\): starting: loading its model/);
    expect(s.lines.join("\n")).toMatch(/b: reviewing/);
    expect(s.lines.join("\n")).toMatch(/c: waits for a/);
    expect(s.lines.join("\n")).toMatch(/d: waiting for the files/);
    expect(teamStatus({ plan: p, asks: 0, pipeline: idle, usage: { a: { calls: 3 } } }).lines[0]).toMatch(/working with its model/);
  });
  it("a question for the user, a pause and a finished plan come first", () => {
    const run = plan([task("a", "running")], { started: true });
    expect(teamStatus({ plan: run, asks: 2, pipeline: idle })).toMatchObject({ tone: "wait", headline: "Waiting for you: 2 agents ask for permission." });
    expect(teamStatus({ plan: { ...run, paused: true }, asks: 0, pipeline: idle }).headline).toMatch(/Paused/);
    const done = plan([task("a", "done")], { progress: { total: 1, done: 1, failed: 0, blocked: 0, stopped: 0, running: 0, percent: 100 } });
    expect(teamStatus({ plan: done, asks: 0, pipeline: idle })).toMatchObject({ tone: "ok", headline: "The plan finished: 1 of 1 tasks done." });
  });
});
