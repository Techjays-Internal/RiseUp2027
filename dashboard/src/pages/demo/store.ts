// Demo page memory (D01): the chosen mode and the last instrument / run job per target, kept in
// localStorage so the Instrument and Sensor monitor tabs (opened in new tabs) can resume them.
import type { DemoMode } from "../../api/types";

const PREFIX = "telltale.demo.";

function get(key: string): string | null {
  try {
    return window.localStorage.getItem(PREFIX + key);
  } catch {
    return null;
  }
}

function set(key: string, value: string | null): void {
  try {
    if (value === null) window.localStorage.removeItem(PREFIX + key);
    else window.localStorage.setItem(PREFIX + key, value);
  } catch {
    // storage unavailable (private mode): the pages still work, they just don't resume
  }
}

export const getMode = (): DemoMode => (get("mode") === "live" ? "live" : "replay");
export const setMode = (mode: DemoMode): void => set("mode", mode);

export type JobKind = "instrument" | "run";
export const getJobId = (target: string, kind: JobKind): string | null => get(`${target}.${kind}`);
export const setJobId = (target: string, kind: JobKind, id: string | null): void =>
  set(`${target}.${kind}`, id);

/** Forget every remembered job (after Reset). */
export function clearJobs(): void {
  try {
    const keys: string[] = [];
    for (let i = 0; i < window.localStorage.length; i++) {
      const k = window.localStorage.key(i);
      if (k && k.startsWith(PREFIX) && k !== PREFIX + "mode") keys.push(k);
    }
    for (const k of keys) window.localStorage.removeItem(k);
  } catch {
    // ignore
  }
}

export const instrumentPath = (target: string) => `/demo/${encodeURIComponent(target)}/instrument`;
export const monitorPath = (target: string) => `/demo/${encodeURIComponent(target)}/monitor`;
