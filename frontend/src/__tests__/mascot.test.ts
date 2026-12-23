import { beforeEach, describe, expect, it, vi } from "vitest";
import { MASCOT_NAME, moodOf, SAYS, useMascot } from "../features/mascot/mood";

describe("helper robot", () => {
  it("a question for the user comes before everything else", () => {
    expect(moodOf({ asking: true, running: true, thinking: true })).toBe("asking");
  });
  it("thinks while the model loads, cooks while it works, rests otherwise", () => {
    expect(moodOf({ asking: false, running: true, thinking: true })).toBe("thinking");
    expect(moodOf({ asking: false, running: true, thinking: false })).toBe("cooking");
    expect(moodOf({ asking: false, running: false, thinking: false })).toBe("idle");
  });
  it("is called Chef Su", () => { expect(MASCOT_NAME).toBe("Chef Su"); expect(SAYS.idle[0]).toContain("Chef Su"); });
  it("every mood has something to say", () => { for (const k of Object.keys(SAYS)) expect(SAYS[k as keyof typeof SAYS].length).toBeGreaterThan(0); });
  describe("disable button", () => {
    beforeEach(() => {
      const m = new Map<string, string>();
      vi.stubGlobal("localStorage", { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v) });
    });
    it("is remembered", () => {
      useMascot.getState().setEnabled(false);
      expect(useMascot.getState().enabled).toBe(false);
      expect(localStorage.getItem("suvai.mascot")).toBe("off");
      useMascot.getState().setEnabled(true);
      expect(localStorage.getItem("suvai.mascot")).toBe("on");
    });
  });
});
