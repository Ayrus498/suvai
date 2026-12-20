import { useEffect, useRef, useState } from "react";
import { X } from "lucide-react";
import { useApp } from "../../stores/app";
import { moodOf, SAYS, useMascot, useOrchSignals, type Mood } from "./mood";

const THINK = ["🤔", "💭", "🧐", "💡"];

/** The little helper robot. It wanders when idle, wears a chef's hat and runs about while work is in progress,
 * thinks in emoji, and shows a yellow "!" with "Allow permission?" when it needs the user. */
export function Mascot() {
  const enabled = useMascot((m) => m.enabled);
  const setEnabled = useMascot((m) => m.setEnabled);
  const { running, pending, modelState, view } = useApp();
  const orch = useOrchSignals();
  const chat = view === "chat";
  const mood = moodOf({
    asking: chat ? pending.length > 0 : orch.asks + orch.team > 0,
    running: chat ? running : orch.running,
    thinking: chat ? running && modelState === "loading" : false,
  });
  const [i, setI] = useState(0);
  const walk = useWalk(mood, enabled && view !== "welcome");
  useEffect(() => { setI(0); const t = setInterval(() => setI((n) => n + 1), 2600); return () => clearInterval(t); }, [mood]);
  if (!enabled || view === "welcome") return null;
  const says = SAYS[mood][i % SAYS[mood].length];
  return (
    <div className="pointer-events-none fixed bottom-8 left-0 right-0 z-40 h-24 overflow-hidden" aria-live="polite" data-testid="mascot" data-mood={mood}>
      <div ref={walk.box} className={`suvai-bot suvai-bot-${mood}${walk.walking ? " suvai-walking" : ""}`} style={{ left: walk.x, transition: walk.moving ? `left ${walk.ms}ms cubic-bezier(.45,.05,.55,.95)` : "none" }}>
        <div className="group pointer-events-auto relative w-[72px] cursor-pointer select-none" data-testid="mascot-body" data-stopped={walk.stopped && mood !== "asking"} title={walk.stopped ? "Click to let it move again" : "Click to make it stop"} onClick={walk.toggle}>
          <button className="absolute -right-2 -top-1 z-10 hidden h-4 w-4 cursor-pointer items-center justify-center rounded-full bg-surface-2 text-muted hover:text-foreground group-hover:flex" data-testid="mascot-hide" aria-label="Hide the helper robot" title="Hide the helper robot (turn it back on in Settings)" onClick={(e) => { e.stopPropagation(); setEnabled(false); }}><X size={10} /></button>
          <Bubble mood={mood} says={walk.stopped && mood !== "asking" ? "Stopped. Click to go on" : says} i={i} />
          <div style={{ transform: walk.left ? "scaleX(-1)" : undefined }}><Bot mood={mood} /></div>
        </div>
      </div>
    </div>
  );
}

function Bubble({ mood, says, i }: { mood: Mood; says: string; i: number }) {
  if (mood === "asking") return (
    <div className="absolute -top-9 left-1/2 flex -translate-x-1/2 items-center gap-1 whitespace-nowrap rounded-lg bg-accent px-2 py-1 text-[11px] font-semibold text-accent-foreground shadow" data-testid="mascot-ask">
      <span className="suvai-bang text-sm font-black">❗</span>{says}</div>);
  return (
    <div className="absolute -top-8 left-1/2 -translate-x-1/2 whitespace-nowrap rounded-lg bg-surface-2 px-2 py-1 text-[11px] text-foreground shadow">
      {mood === "thinking" ? <span className="text-sm">{THINK[i % THINK.length]} </span> : null}{says}</div>);
}

function Bot({ mood }: { mood: Mood }) {
  const chef = mood === "cooking";
  return (
    <svg viewBox="-2 -9 72 73" width="72" height="73" className="suvai-body overflow-visible" aria-hidden>
      <g data-testid="mascot-chef" stroke="#cfc6b4" strokeWidth="1" strokeLinejoin="round">
        <circle cx="21" cy="6" r="7" fill="#fff" /><circle cx="43" cy="6" r="7" fill="#fff" /><circle cx="32" cy="1" r="9" fill="#fff" /><rect x="19" y="7" width="26" height="9" fill="#fff" stroke="none" />
        <path d="M19 8 v7 M45 8 v7" fill="none" /><path d="M27 4 q-1 5 0 9 M37 4 q1 5 0 9" fill="none" stroke="#e4ddd0" />
        <rect x="18" y="13" width="28" height="5" rx="2" fill="#f1ece3" /></g>
            <rect x="14" y="16" width="36" height="28" rx="10" fill="#f5a524" />
      <rect x="19" y="21" width="26" height="17" rx="7" fill="#1c1a19" />
      <g className="suvai-eyes" fill="#ffd36b"><circle cx="27" cy="29" r="3.2" /><circle cx="37" cy="29" r="3.2" /></g>
      {mood === "thinking" ? <line x1="28" y1="35" x2="36" y2="35" stroke="#ffd36b" strokeWidth="1.6" strokeLinecap="round" /> : <path d="M28 34 Q32 38 36 34" stroke="#ffd36b" strokeWidth="1.6" fill="none" strokeLinecap="round" />}
      <rect x="20" y="44" width="24" height="10" rx="4" fill="#d98a0c" />
      {chef ? <>
        <g className="suvai-stir" style={{ transformOrigin: "11px 28px" }}><rect x="9" y="26" width="5" height="14" rx="2.5" fill="#d98a0c" /><rect x="10" y="37" width="2.6" height="13" rx="1.3" fill="#c08a4a" transform="rotate(-12 11 38)" /><ellipse cx="8.2" cy="51.5" rx="3.4" ry="2.4" fill="#c08a4a" /></g>
        <g className="suvai-pot" data-testid="mascot-pot"><rect x="50" y="26" width="5" height="12" rx="2.5" fill="#d98a0c" />
          <path d="M45 36 h18 v10 a4 4 0 0 1 -4 4 h-10 a4 4 0 0 1 -4 -4 z" fill="#6b6459" /><rect x="43" y="34" width="22" height="3.4" rx="1.7" fill="#9a948a" /><rect x="40" y="38" width="5" height="2.6" rx="1.3" fill="#9a948a" /><rect x="63" y="38" width="5" height="2.6" rx="1.3" fill="#9a948a" /><ellipse cx="54" cy="33" rx="5" ry="2" fill="#c8c0b3" /><circle cx="54" cy="30.6" r="1.4" fill="#9a948a" />
          <g className="suvai-steam" stroke="#ece8e1" strokeWidth="1.5" fill="none" strokeLinecap="round" opacity=".85"><path d="M49 28 q-2.5-4 0-7" /><path d="M56 27 q-2.5-4 0-7" /><path d="M61 28 q-2.5-4 0-7" /></g></g>
      </> : <>
        <rect x="9" y="26" width="5" height="12" rx="2.5" fill="#d98a0c" /><rect x="50" y="26" width="5" height="12" rx="2.5" fill="#d98a0c" /></>}
      <g className="suvai-leg" style={{ transformOrigin: "26px 53px" }}><rect x="23" y="53" width="6" height="8" rx="3" fill="#9a948a" /><ellipse cx="26" cy="61.5" rx="5" ry="2.6" fill="#6b6459" /></g>
      <g className="suvai-leg suvai-leg-b" style={{ transformOrigin: "38px 53px" }}><rect x="35" y="53" width="6" height="8" rx="3" fill="#9a948a" /><ellipse cx="38" cy="61.5" rx="5" ry="2.6" fill="#6b6459" /></g>
    </svg>
  );
}

/** The robot's walk: a random path (new distance, speed and pauses each time), faster and shorter hops while cooking, slow strolls when idle.
 *  A click freezes it where it stands (the ask for permission still brings it to the middle); another click lets it go on. */
function useWalk(mood: Mood, on: boolean) {
  const box = useRef<HTMLDivElement>(null);
  const [x, setX] = useState(40);
  const [ms, setMs] = useState(1500);
  const [left, setLeft] = useState(false);
  const [stopped, setStopped] = useState(false);
  const [moving, setMoving] = useState(true);
  const [walking, setWalking] = useState(false);                                              // only while it is on its way: the legs move then, and rest in the pauses
  const cur = useRef(40);
  const frozen = stopped && mood !== "asking";
  useEffect(() => {
    if (!on || frozen || window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return;
    let timer: ReturnType<typeof setTimeout>, rest: ReturnType<typeof setTimeout>;
    const go = (to: number, dur: number) => { const from = cur.current; const w = box.current?.parentElement?.clientWidth ?? 800; const t = Math.max(8, Math.min(w - 80, to)); setLeft(t < cur.current); setMs(dur); setMoving(true); setX(t); cur.current = t; if (Math.abs(t - from) > 4) { setWalking(true); clearTimeout(rest); rest = setTimeout(() => setWalking(false), dur); } };
    const step = () => {
      const w = box.current?.parentElement?.clientWidth ?? 800;
      const r = Math.random;
      let dur: number, pause: number, to: number;
      if (mood === "asking") { go(w / 2 - 36, 700); return; }                                 // in the middle, where it is seen
      if (mood === "cooking") { dur = 500 + r() * 1100; pause = r() < 0.3 ? 300 + r() * 700 : 0; to = r() < 0.15 ? cur.current : cur.current + (r() < 0.5 ? -1 : 1) * (50 + r() * 260); }
      else if (mood === "thinking") { dur = 1500 + r() * 1500; pause = 1000 + r() * 1500; to = cur.current + (r() - 0.5) * 200; }
      else { dur = 2500 + r() * 3500; pause = r() < 0.5 ? 1500 + r() * 3500 : 0; to = r() < 0.2 ? r() * w : cur.current + (r() - 0.5) * 500; }
      go(to, dur);
      timer = setTimeout(step, dur + pause);
    };
    step();
    return () => { clearTimeout(timer); clearTimeout(rest); setWalking(false); };
  }, [mood, on, frozen]);
  const toggle = () => {
    if (stopped) { setStopped(false); return; }
    const b = box.current, p = b?.parentElement;
    if (b && p) { cur.current = b.getBoundingClientRect().left - p.getBoundingClientRect().left; setX(cur.current); }   // where it is right now
    setMoving(false); setStopped(true);
  };
  return { box, x, ms, left, stopped, moving, walking, toggle };
}
