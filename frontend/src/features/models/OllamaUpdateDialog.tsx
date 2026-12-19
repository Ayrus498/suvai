import { useCallback, useEffect, useRef, useState } from "react";
import { Dialog } from "../../components/ui/dialog";
import { Button } from "../../components/ui/button";
import { api } from "../../services/api";
import type { OllamaUpdateInfo } from "../../services/types";
import { useApp } from "../../stores/app";

export const OPEN_OLLAMA_UPDATE = "suvai:ollama-update";
const SKIP_KEY = "suvai.ollamaUpdateSkipped";

/** On launch: asks to update Ollama when a newer one exists. Nothing is installed until the user presses Update. */
export function OllamaUpdateDialog() {
  const [info, setInfo] = useState<OllamaUpdateInfo | null>(null);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const timer = useRef<number | undefined>(undefined);
  const { refreshOverview, toast } = useApp();

  const check = useCallback(async (manual: boolean) => {
    try {
      const i = await api.ollamaUpdate(manual);
      setInfo(i);
      if (i.update_available && (manual || localStorage.getItem(SKIP_KEY) !== i.latest)) setOpen(true);
      else if (manual) toast(i.connected ? `Ollama ${i.current} is up to date.` : "Ollama is not running.", "info");
    } catch { /* offline: no dialog */ }
  }, [toast]);

  useEffect(() => { void check(false); }, [check]);
  useEffect(() => {
    const h = () => void check(true);
    window.addEventListener(OPEN_OLLAMA_UPDATE, h);
    return () => { window.removeEventListener(OPEN_OLLAMA_UPDATE, h); window.clearInterval(timer.current); };
  }, [check]);

  const poll = () => {
    window.clearInterval(timer.current);
    timer.current = window.setInterval(async () => {
      try {
        const i = await api.ollamaUpdate();
        setInfo(i);
        if (i.job.state === "done") { window.clearInterval(timer.current); setBusy(false); toast(i.job.message, "success"); setOpen(false); void refreshOverview(); }
        else if (i.job.state === "failed") { window.clearInterval(timer.current); setBusy(false); setErr(i.job.message); }
      } catch { /* the backend answers again once Ollama is back */ }
    }, 2000);
  };

  const install = async () => {
    setErr(null); setBusy(true);
    try { await api.installOllamaUpdate(); poll(); }
    catch (e) { setBusy(false); setErr(e instanceof Error ? e.message : String(e)); }
  };

  const later = () => { if (info?.latest) localStorage.setItem(SKIP_KEY, info.latest); setOpen(false); };
  if (!info) return null;
  return (
    <Dialog open={open} onOpenChange={(o) => { if (!o && !busy) later(); }} dismissable={!busy} title="A newer Ollama is available"
      description={`Installed ${info.current ?? "?"} · latest ${info.latest ?? "?"}`} className="w-[min(480px,94vw)]">
      <div className="min-w-0 space-y-2 text-xs text-muted" data-testid="ollama-update">
        <p>Some models (for example ones you just tried to download) need the newest Ollama. Updating runs Ollama's official installer and restarts Ollama.
          {info.can_auto_update ? " Your system will ask for your password." : ""}</p>
        {!info.can_auto_update && <p className="text-foreground">{info.blocker} <code className="select-text rounded bg-surface-2 px-1">{info.command}</code></p>}
        {busy && (
          <div className="space-y-1.5" role="status" data-testid="ollama-update-progress">
            <p className="break-words text-foreground [overflow-wrap:anywhere]">{info.job.message || "Working…"}</p>
            <div className="h-2 w-full overflow-hidden rounded-full bg-surface-2" role="progressbar" aria-label="Ollama update progress"
              aria-valuemin={0} aria-valuemax={100} aria-valuenow={info.job.percent ?? undefined}>
              {info.job.percent == null
                ? <div className="h-full w-1/3 animate-pulse rounded-full bg-accent" />
                : <div className="h-full rounded-full bg-accent transition-[width] duration-500" style={{ width: `${Math.max(2, Math.min(100, info.job.percent))}%` }} />}
            </div>
            {info.job.percent != null && <p className="text-right tabular-nums">{info.job.percent.toFixed(0)}%</p>}
          </div>)}
        {err && <p role="alert" className="break-words text-danger [overflow-wrap:anywhere]">{err}</p>}
      </div>
      <div className="mt-4 flex justify-end gap-2">
        <Button variant="secondary" disabled={busy} onClick={later}>Not now</Button>
        {info.can_auto_update
          ? <Button disabled={busy} autoFocus data-testid="ollama-update-ok" onClick={() => void install()}>{busy ? "Updating…" : `Update to ${info.latest}`}</Button>
          : <Button onClick={() => void api.openUrl(info.download_url)}>Open download page</Button>}
      </div>
    </Dialog>
  );
}
