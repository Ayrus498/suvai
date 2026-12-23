import { useCallback, useEffect, useMemo, useState } from "react";
import { Ban, ChevronDown, ChevronRight, GitBranch, Loader2, Pause, Play, RotateCcw, Sparkles, Users } from "lucide-react";
import { Button } from "../../components/ui/button";
import { cn } from "../../lib/utils";
import { api, orchApi } from "../../services/api";
import type { TeamDraft, TeamLog, TeamPlan, TeamResources, TeamSession, TeamTask } from "../../services/types";
import { useOrchSignals } from "../mascot/mood";
import { canCancel, canRetry, controls, gb, secs, TEAM_TONE, teamStatus, tokens, waitingLine } from "./team";

type Toast = (text: string, level?: "info" | "error" | "success") => void;
const MODE_HELP = { linear: "One task at a time, in order.", parallel: "Independent tasks together (no dependencies).", hybrid: "Tasks start when what they need is done; independent ones run together." } as const;

function TaskRow({ t, usage, byId, log, open, onToggle, onRetry, onCancel }: {
  t: TeamTask; usage?: { prompt_tokens: number; completion_tokens: number; calls: number; elapsed_s: number; model: string | null }; byId: Record<string, TeamTask>; log?: TeamLog; open: boolean;
  onToggle(): void; onRetry(): void; onCancel(): void;
}) {
  const wait = waitingLine(t, byId);
  return (
    <li className="rounded-lg border border-border bg-surface p-2 text-xs" data-testid="team-task" data-status={t.status} data-task={t.id}>
      <div className="flex items-center gap-2">
        <button type="button" onClick={onToggle} aria-expanded={open} aria-label={`Details of ${t.id}`} className="cursor-pointer text-muted">{open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}</button>
        <span className="font-medium">{t.title || t.id}</span><span className="rounded bg-surface-2 px-1.5 py-0.5 text-[10px] uppercase tracking-wide text-muted">{t.role}</span>
        {t.rounds > 0 && <span className="rounded bg-warn/15 px-1.5 py-0.5 text-[10px] text-warn" title="Sent back to its agent after a failed test or review">fix round {t.rounds}</span>}
        <span className={cn("ml-auto flex items-center gap-1", TEAM_TONE[t.status])} data-testid="team-task-status">{(t.status === "running" || t.status === "reviewing" || t.status === "fixing") && <Loader2 size={11} className="animate-spin" />}{t.status}</span>
        {canRetry(t) && <Button size="sm" variant="outline" onClick={onRetry} data-testid="team-retry"><RotateCcw size={11} />Retry</Button>}
        {canCancel(t) && <Button size="sm" variant="ghost" onClick={onCancel} data-testid="team-cancel-task" aria-label={`Cancel ${t.id}`}><Ban size={11} /></Button>}
      </div>
      <div className="mt-1 flex flex-wrap gap-x-3 gap-y-0.5 pl-6 text-muted">
        {t.depends_on.length > 0 && <span>after <span className="font-mono text-foreground">{t.depends_on.join(", ")}</span></span>}
        <span>may write <span className="font-mono text-foreground">{t.write_set.join(", ") || "whole project"}</span></span>
        {(usage?.model || t.model) && <span>model <span className="font-mono text-foreground">{usage?.model || t.model}</span></span>}
        {usage && usage.calls > 0 && <span data-testid="team-usage">{tokens(usage.prompt_tokens + usage.completion_tokens)} tokens · {usage.calls} calls · {secs(usage.elapsed_s)}</span>}
        {t.child && <span className="flex items-center gap-1 font-mono"><GitBranch size={10} />{t.child}</span>}
      </div>
      {wait && <div className={cn("pl-6", t.reason ? "text-warn" : "text-muted")} data-testid="team-waiting">{wait}</div>}
      {t.reason && t.status !== "pending" && <div className="pl-6 text-danger">{t.reason}</div>}
      {open && <div className="mt-2 space-y-2 border-t border-border/60 pl-6 pt-2" data-testid="team-task-detail">
        <p className="whitespace-pre-wrap text-muted">{t.request}</p>
        {t.reviews.map((r) => <div key={r.round} data-testid="team-review" className="rounded border border-border/60 p-1.5">
          <div className={r.verdict === "approved" ? "text-ok" : "text-warn"}>Round {r.round}: {r.verdict}{r.tests === false ? " · tests failed" : ""}</div>
          {r.issues.map((i) => <div key={i}>- {i}</div>)}{(r.conflicts ?? []).map((c) => <div key={c.with} className="text-warn">would conflict with {c.with}: {c.files.join(", ")}</div>)}</div>)}
        <div className="max-h-40 overflow-auto font-mono text-[11px] text-muted" data-testid="team-log">
          {!log?.steps.length && <div>No activity yet.</div>}
          {log?.steps.slice(-30).map((s, i) => <div key={i} className={s.ok === false ? "text-danger" : ""}>{s.kind === "step" ? `${s.tool} ${s.args ?? ""}` : `${s.kind}${s.stage ? ` ${s.stage}` : ""}`}</div>)}</div>
      </div>}
    </li>);
}

/** The Orchestrator's team dashboard: the multi-agent plan, who works on what, dependencies, reviews, the computer's memory, tokens and time, with the controls to start, pause, resume, cancel and retry.
 *  The plan is the same one the terminal's /team shows (it lives in the project's .suvai folder). */
export function TeamDashboard({ pid, pipeline, toast, onOpenProject, pipe }: { pid: number | null; pipeline: string; toast: Toast; onOpenProject(id: number, pipeline: string): void; pipe: { running: boolean; stage: string } }) {
  const oa = useMemo(() => orchApi(pipeline), [pipeline]);
  const [plan, setPlan] = useState<TeamPlan | null>(null);
  const [res, setRes] = useState<TeamResources | null>(null);
  const [sessions, setSessions] = useState<TeamSession[]>([]);
  const [draft, setDraft] = useState<TeamDraft | null>(null);
  const [mode, setMode] = useState<"linear" | "parallel" | "hybrid">("hybrid");
  const [conc, setConc] = useState(2);
  const [open, setOpen] = useState<string | null>(null);
  const [logs, setLogs] = useState<Record<string, TeamLog>>({});
  const [busy, setBusy] = useState(false);
  const [asks, setAsks] = useState<Array<{ task: string; id: string; action: string; target: string; child: string }>>([]);

  const refresh = useCallback(async () => {
    if (pid === null) return;
    const keep = <T,>(f: Promise<T>, set: (v: T) => void) => f.then(set).catch(() => undefined);        // each part shows as soon as it arrives (the backend may be busy or restarting: the next poll tries again)
    await Promise.all([
      keep(oa.team(pid), (p) => { setPlan(p); if (p.tasks.length) { setMode(p.mode); setConc(p.max_concurrent); } }),
      keep(oa.teamResources(pid), setRes),
      keep(api.teamSessions(), (s) => setSessions(s.sessions)),
      keep(oa.teamAsks(pid), (q) => setAsks(q.asks)),                                                  // what the tasks' agents wait on (they run in their own pipelines)
    ]);
  }, [pid, oa]);
  useEffect(() => { void refresh(); const t = setInterval(() => void refresh(), 3000); return () => clearInterval(t); }, [refresh]);
  useEffect(() => { if (pid !== null && open) void oa.teamLog(pid, open).then((l) => setLogs((x) => ({ ...x, [open]: l }))).catch(() => undefined); }, [pid, open, oa, plan?.tasks]);

  useEffect(() => { useOrchSignals.getState().setTeam(asks.length); return () => useOrchSignals.getState().setTeam(0); }, [asks.length]);
  const answer = (a: { task: string; id: string }, d: "once" | "session" | "reject") => void act(async () => { await oa.teamAnswer(pid!, a.task, a.id, d); setAsks((x) => x.filter((y) => y.id !== a.id)); });
  const act = async (fn: () => Promise<unknown>, ok?: string) => {
    setBusy(true);
    try { await fn(); if (ok) toast(ok, "success"); await refresh(); } catch (e) { toast(String(e instanceof Error ? e.message : e), "error"); } finally { setBusy(false); }
  };
  if (pid === null) return <p className="p-6 text-sm text-muted" data-testid="team-nothing">Open or choose an Orchestrator project on the left to plan work for a team of agents.</p>;
  const c = plan ? controls(plan) : null;
  const byId = Object.fromEntries((plan?.tasks ?? []).map((t) => [t.id, t]));
  const use = Object.fromEntries((plan?.usage.tasks ?? []).map((u) => [u.task, u]));

  return (
    <div className="min-h-0 flex-1 space-y-3 overflow-auto p-4" data-testid="team-dashboard">
      {(() => {
        const st = teamStatus({ plan, asks: asks.length, pipeline: pipe, usage: use });
        const tone = { busy: "border-accent/40 bg-accent/5", wait: "border-warn/50 bg-warn/5", ok: "border-ok/40 bg-ok/5", bad: "border-danger/40 bg-danger/5", idle: "border-border bg-surface" }[st.tone];
        return <section className={cn("rounded-xl border p-3 text-xs", tone)} role="status" aria-live="polite" data-testid="team-status" data-tone={st.tone}>
          <div className="flex items-center gap-2 text-sm font-medium">{st.tone === "busy" ? <Loader2 size={14} className="animate-spin text-accent" /> : st.tone === "wait" ? <span aria-hidden>⏳</span> : null}<span data-testid="team-status-headline">{st.headline}</span></div>
          {st.lines.length > 0 && <ul className="mt-1 space-y-0.5 pl-6 text-muted" data-testid="team-status-lines">{st.lines.slice(0, 8).map((l, i) => <li key={i}>{l}</li>)}</ul>}</section>;
      })()}
      <section className="flex flex-wrap items-center gap-2 rounded-xl border border-border bg-surface p-3">
        <Users size={16} className="text-accent" /><h2 className="text-sm font-semibold">Team plan</h2>
        <div role="radiogroup" aria-label="Execution mode" className="ml-2 flex rounded-md border border-border p-0.5">
          {(["linear", "parallel", "hybrid"] as const).map((m) => <button key={m} role="radio" aria-checked={mode === m} title={MODE_HELP[m]} data-testid={`team-mode-${m}`} disabled={!!plan?.started}
            onClick={() => setMode(m)} className={cn("cursor-pointer rounded px-2 py-0.5 text-xs capitalize", mode === m ? "bg-accent/20 text-accent" : "text-muted hover:bg-surface-2")}>{m}</button>)}</div>
        <label className="flex items-center gap-1 text-xs text-muted">at once<select value={conc} disabled={!!plan?.started || mode === "linear"} onChange={(e) => setConc(Number(e.target.value))} data-testid="team-conc" className="rounded border border-border bg-background px-1 py-0.5">
          {[1, 2, 3, 4, 5, 6].map((n) => <option key={n}>{n}</option>)}</select></label>
        <div className="ml-auto flex flex-wrap items-center gap-2">
          <Button size="sm" variant="secondary" disabled={busy || !!plan?.started} data-testid="team-draft" title="The planning model breaks this pipeline's request into tasks. You review it before anything starts."
            onClick={() => void act(async () => { setDraft(await oa.teamDraft(pid)); })}><Sparkles size={12} />Draft a plan</Button>
          {c?.start && <Button size="sm" disabled={busy} data-testid="team-start" onClick={() => void act(async () => { await oa.teamAct(pid, "start"); }, "The team started.")}><Play size={12} />Start</Button>}
          {c?.pause && <Button size="sm" variant="outline" disabled={busy} data-testid="team-pause" onClick={() => void act(async () => { await oa.teamAct(pid, "pause"); })}><Pause size={12} />Pause</Button>}
          {c?.resume && <Button size="sm" disabled={busy} data-testid="team-resume" onClick={() => void act(async () => { await oa.teamAct(pid, "resume"); })}><Play size={12} />Resume</Button>}
          {c?.cancel && <Button size="sm" variant="outline" disabled={busy} data-testid="team-cancel" onClick={() => void act(async () => { await oa.teamCancel(pid); }, "The plan was cancelled.")}><Ban size={12} />Cancel</Button>}
        </div>
        {draft && <div className="basis-full space-y-1 rounded-lg border border-accent/40 bg-accent/5 p-2 text-xs" data-testid="team-draft-box">
          <div className="font-medium">Drafted by {draft.model}: {draft.tasks.length} tasks. Review, then save.</div>
          <ul className="space-y-0.5">{draft.tasks.map((t) => <li key={t.id}><span className="font-mono">{t.id}</span> <span className="text-muted">({t.role})</span> {t.title}{t.depends_on.length > 0 && <span className="text-muted"> · after {t.depends_on.join(", ")}</span>}</li>)}</ul>
          <div className="flex gap-2"><Button size="sm" disabled={busy} data-testid="team-draft-save" onClick={() => void act(async () => { await oa.teamSave(pid, { mode, max_concurrent: conc, tasks: draft.tasks }); setDraft(null); }, `Saved as a ${mode} plan.`)}>Save plan</Button>
            <Button size="sm" variant="ghost" onClick={() => setDraft(null)}>Discard</Button></div></div>}
      </section>

      {asks.length > 0 && <section className="space-y-2 rounded-xl border border-warn/50 bg-warn/5 p-3" role="alert" data-testid="team-asks">
        <h3 className="text-xs font-semibold text-warn">❗ {asks.length === 1 ? "An agent is waiting for your permission" : `${asks.length} agents are waiting for your permission`}: they cannot go on until you answer.</h3>
        {asks.map((a) => <div key={a.id} className="rounded-lg border border-warn/50 bg-surface p-2 text-xs" data-testid="team-ask">
          <div className="font-medium">Task <span className="font-mono">{a.task}</span> wants to: {a.action}</div><div className="mt-1 break-all font-mono text-muted">{a.target}</div>
          {a.action === "clarify" ? <Button size="sm" variant="outline" className="mt-2" onClick={() => onOpenProject(pid, a.child)}>Open its pipeline to answer</Button>
            : <div className="mt-2 flex gap-2"><Button size="sm" variant="outline" disabled={busy} onClick={() => answer(a, "reject")}>Reject</Button><Button size="sm" disabled={busy} data-testid="team-ask-once" onClick={() => answer(a, "once")}>Approve once</Button>
              <Button size="sm" variant="secondary" disabled={busy} onClick={() => answer(a, "session")}>Approve for this session</Button></div>}
        </div>)}
      </section>}
      {plan && plan.tasks.length > 0 && <>
        <section className="grid gap-2 sm:grid-cols-4" aria-label="Progress" data-testid="team-progress">
          <div className="rounded-lg border border-border bg-surface px-3 py-2 sm:col-span-2"><div className="flex justify-between text-xs"><span>{plan.progress.done} of {plan.progress.total} tasks done{plan.paused && <b className="ml-2 text-warn">paused</b>}</span><span>{plan.progress.percent}%</span></div>
            <div className="mt-1 h-2 overflow-hidden rounded-full bg-surface-2" role="progressbar" aria-valuenow={plan.progress.percent} aria-valuemin={0} aria-valuemax={100}><div className="h-full bg-accent transition-all" style={{ width: `${plan.progress.percent}%` }} /></div></div>
          <div className="rounded-lg border border-border bg-surface px-3 py-2 text-xs"><div className="text-muted">Tokens</div><div className="text-sm font-semibold" data-testid="team-tokens">{tokens(plan.usage.total.tokens)}</div><div className="text-muted">{plan.usage.total.calls} model calls</div></div>
          <div className="rounded-lg border border-border bg-surface px-3 py-2 text-xs"><div className="text-muted">Time</div><div className="text-sm font-semibold">{secs(plan.usage.total.elapsed_s)}</div><div className="text-muted">{plan.progress.failed + plan.progress.blocked + plan.progress.stopped} not finished</div></div>
        </section>

        <section aria-label="Order of work" className="rounded-xl border border-border bg-surface p-3" data-testid="team-waves">
          <h3 className="mb-2 text-xs font-medium uppercase tracking-wide text-muted">Order of work{plan.mode === "linear" ? " (one at a time)" : " (a column runs together)"}</h3>
          <div className="flex items-start gap-3 overflow-auto">{(plan.mode === "linear" ? plan.tasks.map((t) => [t.id]) : plan.waves).map((w, i) => <div key={i} className="min-w-28 space-y-1">
            <div className="text-[10px] text-muted">{plan.mode === "linear" ? `step ${i + 1}` : `wave ${i + 1}`}</div>
            {w.map((id) => <div key={id} className={cn("rounded border border-border px-2 py-1 text-xs", TEAM_TONE[byId[id]?.status ?? "pending"])}>{id}</div>)}</div>)}</div>
        </section>

        <ul className="space-y-2" data-testid="team-tasks">{plan.tasks.map((t) => <TaskRow key={t.id} t={t} usage={use[t.id]} byId={byId} log={logs[t.id]} open={open === t.id} onToggle={() => setOpen(open === t.id ? null : t.id)}
          onRetry={() => void act(async () => { await oa.teamRetry(pid, t.id); }, `${t.id} runs again.`)} onCancel={() => void act(async () => { await oa.teamCancel(pid, t.id); })} />)}</ul>
      </>}
      {plan && plan.tasks.length === 0 && <p className="rounded-xl border border-dashed border-border p-4 text-sm text-muted" data-testid="team-empty">No team plan yet. Send a request in the pipeline, then draft a plan: the planning model splits it into tasks for specialist agents (you choose linear, parallel or hybrid).</p>}

      <section className="grid gap-2 sm:grid-cols-2" aria-label="Computer">
        <div className="rounded-lg border border-border bg-surface p-3 text-xs" data-testid="team-resources"><h3 className="mb-1 font-medium uppercase tracking-wide text-muted">Computer</h3>
          <div>Free VRAM {gb(res?.memory.gpu?.free)} · free RAM {gb(res?.memory.ram_available)}</div>
          <div>Loaded models: <span className="font-mono">{res?.loaded.join(", ") || "none"}</span></div>
          <div>Model requests: {plan?.inference.active ?? 0} running, {plan?.inference.waiting ?? 0} waiting, limit {plan?.inference.limit || "none"}</div></div>
        <div className="rounded-lg border border-border bg-surface p-3 text-xs" data-testid="team-sessions"><h3 className="mb-1 font-medium uppercase tracking-wide text-muted">Sessions</h3>
          {!sessions.length && <div className="text-muted">None yet.</div>}
          <ul className="space-y-0.5">{sessions.slice(0, 6).map((s) => <li key={`${s.project_id}:${s.pipeline}`}><button type="button" className="cursor-pointer text-left hover:text-accent" onClick={() => onOpenProject(s.project_id, s.pipeline)}>
            {s.project ?? "project"} · {s.mode} · {s.done}/{s.total} done{s.failed ? ` · ${s.failed} not finished` : ""}{s.started ? " · running" : ""}</button></li>)}</ul></div>
      </section>
    </div>);
}
