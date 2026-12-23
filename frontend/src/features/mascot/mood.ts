import { create } from "zustand";

/** What Chef Su (the helper robot) shows. Pure, so it is tested without a browser. */
export const MASCOT_NAME = "Chef Su";
export type Mood = "idle" | "thinking" | "cooking" | "asking";

export interface Signals {
  /** a permission request or question is waiting for the user */
  asking: boolean;
  /** an agent is working (a chat run, or an Orchestrator stage) */
  running: boolean;
  /** the model is being loaded into memory, or the agent has not answered yet */
  thinking: boolean;
}

/** A question for the user always comes first; then thinking; then cooking (work in progress). */
export function moodOf(s: Signals): Mood {
  if (s.asking) return "asking";
  if (s.running && s.thinking) return "thinking";
  if (s.running) return "cooking";
  return "idle";
}

export const SAYS: Record<Mood, string[]> = {
  idle: ["Hi, I'm Chef Su! 👋", "Ready when you are", "Hungry for a task?"],
  thinking: ["Hmm…", "Let me think…", "Tasting the idea…"],
  cooking: ["Cooking…", "Stirring the code!", "Almost ready…"],
  asking: ["Allow permission?"],
};

/** Orchestrator screens report their own state here (the chat reads the main store). */
/** (`team`: questions of the Team page's task agents, which the pipeline screen does not see.) */
export const useOrchSignals = create<{ running: boolean; asks: number; team: number; set(v: { running: boolean; asks: number }): void; setTeam(n: number): void }>((set) => ({
  running: false, asks: 0, team: 0, set: (v) => set(v), setTeam: (team) => set({ team }),
}));

const KEY = "suvai.mascot";
export const readEnabled = (): boolean => { try { return localStorage.getItem(KEY) !== "off"; } catch { return true; } };
export const useMascot = create<{ enabled: boolean; setEnabled(v: boolean): void }>((set) => ({
  enabled: readEnabled(),
  setEnabled: (v) => { try { localStorage.setItem(KEY, v ? "on" : "off"); } catch { /* private mode: it only lasts until the window closes */ } set({ enabled: v }); },
}));
