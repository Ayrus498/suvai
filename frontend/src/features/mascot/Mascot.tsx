import { useEffect, useRef, useState } from "react";
import { X } from "lucide-react";
import { useApp } from "../../stores/app";
import { MASCOT_NAME, moodOf, SAYS, useMascot, useOrchSignals, type Mood } from "./mood";

const THINK = ["🤔", "💭", "🧐", "💡"];

/** Chef Su, the little helper robot. It wanders when idle, wears a chef's hat and runs about while work is in progress,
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
  const says = walk.dragging ? "Wheee!" : walk.parked && mood !== "asking" ? "Double-click to walk again" : SAYS[mood][i % SAYS[mood].length];
  return (
    <div className="pointer-events-none fixed inset-0 z-40" aria-live="polite" data-testid="mascot" data-mood={mood}>
      <div ref={walk.box} className={`suvai-bot suvai-bot-${mood}${walk.walking ? " suvai-walking" : ""}`} style={{ left: 40, bottom: FLOOR }}>
        <div className={`group pointer-events-auto relative w-[72px] select-none ${walk.dragging ? "cursor-grabbing" : "cursor-grab"}`} style={{ touchAction: "none" }} data-testid="mascot-body" data-parked={walk.parked} data-dragging={walk.dragging}
          title={`${MASCOT_NAME}: drag me anywhere. I stay where you drop me; double-click and I walk again.`} onPointerDown={walk.down} onPointerMove={walk.move} onPointerUp={walk.up} onPointerCancel={walk.up} onDoubleClick={walk.roam}>
          <button className="absolute -right-2 -top-1 z-10 hidden h-4 w-4 cursor-pointer items-center justify-center rounded-full bg-surface-2 text-muted hover:text-foreground group-hover:flex" data-testid="mascot-hide" aria-label={`Hide ${MASCOT_NAME}`} title={`Hide ${MASCOT_NAME} (turn the robot back on in Settings)`} onPointerDown={(e) => e.stopPropagation()} onDoubleClick={(e) => e.stopPropagation()} onClick={(e) => { e.stopPropagation(); setEnabled(false); }}><X size={10} /></button>
          <Bubble mood={mood} says={says} i={i} />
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
        <g className="suvai-stir" style={{ transformOrigin: "8px 38px" }} data-testid="mascot-spoon">
          <line x1="8" y1="37" x2="3.5" y2="19" stroke="#c08a4a" strokeWidth="2.4" strokeLinecap="round" /><ellipse cx="3" cy="15.5" rx="3.6" ry="4.6" fill="#c08a4a" transform="rotate(12 3 15.5)" /><ellipse cx="3" cy="15.2" rx="2.2" ry="3" fill="#a3703a" transform="rotate(12 3 15.5)" />
          <path d="M15 30 L8.5 35" stroke="#d98a0c" strokeWidth="5" strokeLinecap="round" fill="none" /><circle cx="8" cy="37" r="3.6" fill="#f0b030" /></g>
        <g className="suvai-pot" data-testid="mascot-pot">
          <path d="M45 36 h18 v10 a4 4 0 0 1 -4 4 h-10 a4 4 0 0 1 -4 -4 z" fill="#6b6459" /><rect x="43" y="34" width="22" height="3.4" rx="1.7" fill="#9a948a" /><rect x="40" y="38" width="5" height="2.6" rx="1.3" fill="#9a948a" /><rect x="63" y="38" width="5" height="2.6" rx="1.3" fill="#9a948a" /><ellipse cx="54" cy="33" rx="5" ry="2" fill="#c8c0b3" /><circle cx="54" cy="30.6" r="1.4" fill="#9a948a" />
          <path d="M49 30 L43 38" stroke="#d98a0c" strokeWidth="5" strokeLinecap="round" fill="none" /><circle cx="42.5" cy="39.3" r="3.6" fill="#f0b030" />
          <g className="suvai-steam" stroke="#ece8e1" strokeWidth="1.5" fill="none" strokeLinecap="round" opacity=".85"><path d="M49 28 q-2.5-4 0-7" /><path d="M56 27 q-2.5-4 0-7" /><path d="M61 28 q-2.5-4 0-7" /></g></g>
      </> : <>
        <path d="M15 30 L11 38" stroke="#d98a0c" strokeWidth="5" strokeLinecap="round" fill="none" /><circle cx="10.5" cy="40" r="3.4" fill="#f0b030" />
        <path d="M49 30 L53 38" stroke="#d98a0c" strokeWidth="5" strokeLinecap="round" fill="none" /><circle cx="53.5" cy="40" r="3.4" fill="#f0b030" /></>}
      <g className="suvai-leg" style={{ transformOrigin: "26px 53px" }}><rect x="23" y="53" width="6" height="8" rx="3" fill="#9a948a" /><ellipse cx="26" cy="61.5" rx="5" ry="2.6" fill="#6b6459" /></g>
      <g className="suvai-leg suvai-leg-b" style={{ transformOrigin: "38px 53px" }}><rect x="35" y="53" width="6" height="8" rx="3" fill="#9a948a" /><ellipse cx="38" cy="61.5" rx="5" ry="2.6" fill="#6b6459" /></g>
    </svg>
  );
}

const FLOOR = 34;     // px above the bottom edge (above the status bar) where it walks
const BOT_W = 72, BOT_H = 110;

/** The robot's movement, frame by frame (no CSS transition, so it also moves where animations are switched off).
 *  Roaming: a random path (new distance, speed and pauses each time), quick short runs while cooking, slow strolls when idle.
 *  Drag it with the mouse and it stays where it is dropped (parked); a double-click sends it roaming again (it drops back to the floor). */
function useWalk(mood: Mood, on: boolean) {
  const box = useRef<HTMLDivElement>(null);
  const [parked, setParkedState] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [left, setLeft] = useState(false);
  const [walking, setWalking] = useState(false);
  const pos = useRef({ x: 40, y: FLOOR });
  const tween = useRef<{ fx: number; fy: number; tx: number; ty: number; t0: number; dur: number } | null>(null);
  const parkedRef = useRef(false);
  const setParked = (v: boolean) => { parkedRef.current = v; setParkedState(v); };
  const put = () => { const e = box.current; if (e) { e.style.left = `${pos.current.x}px`; e.style.bottom = `${pos.current.y}px`; } };

  useEffect(() => {
    if (!on) return;
    let raf = 0, nextAt = 0, isWalking = false, facing = false;
    const r = Math.random;
    const W = () => window.innerWidth;
    const clampX = (x: number) => Math.max(4, Math.min(W() - BOT_W - 4, x));
    const go = (tx: number, ty: number, dur: number, now: number) => {
      tween.current = { fx: pos.current.x, fy: pos.current.y, tx: clampX(tx), ty, t0: now, dur };
      const face = tween.current.tx < pos.current.x;
      if (Math.abs(tween.current.tx - pos.current.x) > 4 && face !== facing) { facing = face; setLeft(face); }
    };
    const decide = (now: number) => {
      const x = pos.current.x;
      if (pos.current.y > FLOOR + 2) { go(x, FLOOR, 500, now); nextAt = now + 550; return; }       // back to the floor first
      let dur: number, pause: number, to: number;
      if (mood === "asking") { go(W() / 2 - BOT_W / 2, FLOOR, 700, now); nextAt = Infinity; return; }   // in the middle, where it is seen
      if (mood === "cooking") { dur = 500 + r() * 1100; pause = r() < 0.3 ? 300 + r() * 700 : 0; to = r() < 0.15 ? x : x + (r() < 0.5 ? -1 : 1) * (50 + r() * 260); }
      else if (mood === "thinking") { dur = 1500 + r() * 1500; pause = 1000 + r() * 1500; to = x + (r() - 0.5) * 200; }
      else { dur = 2500 + r() * 3500; pause = r() < 0.5 ? 1500 + r() * 3500 : 0; to = r() < 0.2 ? r() * W() : x + (r() - 0.5) * 500; }
      go(to, FLOOR, dur, now);
      nextAt = now + dur + pause;
    };
    nextAt = 0;
    const frame = (now: number) => {
      pos.current.x = clampX(pos.current.x);
      const t = tween.current;
      if (t) {
        const p = Math.min(1, (now - t.t0) / t.dur), e = p < 0.5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2;
        pos.current = { x: t.fx + (t.tx - t.fx) * e, y: t.fy + (t.ty - t.fy) * e };
        if (p >= 1) tween.current = null;
      }
      put();
      const w = !!tween.current && Math.abs(tween.current.tx - tween.current.fx) > 4;
      if (w !== isWalking) { isWalking = w; setWalking(w); }
      if (!tween.current && !parkedRef.current && now >= nextAt) decide(now);
      raf = requestAnimationFrame(frame);
    };
    raf = requestAnimationFrame(frame);
    return () => { cancelAnimationFrame(raf); setWalking(false); };
  }, [mood, on]);

  const fromPointer = (e: React.PointerEvent) => {
    pos.current = { x: Math.max(0, Math.min(window.innerWidth - BOT_W, e.clientX - BOT_W / 2)), y: Math.max(0, Math.min(window.innerHeight - BOT_H, window.innerHeight - e.clientY - BOT_H / 2)) };
    put();
  };
  const down = (e: React.PointerEvent) => {
    if (e.button !== 0) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    tween.current = null; setParked(true); setDragging(true); fromPointer(e);
  };
  const move = (e: React.PointerEvent) => { if (dragging) fromPointer(e); };
  const up = (e: React.PointerEvent) => { if (dragging) { setDragging(false); if (e.currentTarget.hasPointerCapture(e.pointerId)) e.currentTarget.releasePointerCapture(e.pointerId); } };
  const roam = () => setParked(false);
  return { box, parked, dragging, left, walking, down, move, up, roam };
}
