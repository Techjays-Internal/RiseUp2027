import { spawn } from "node:child_process";
import { setTimeout as sleep } from "node:timers/promises";
import type { Config } from "./config.ts";

export const bugsEnv = (bugs: string): string => (bugs === "none" ? "" : bugs);

/** Starts the app under test with the given bugs, runs fn, and always stops the app. */
export async function withApp<T>(config: Config, bugs: string, fn: () => Promise<T>): Promise<T> {
  const up = () => fetch(config.app.url).then((r) => r.ok, () => false);
  if (await up()) throw new Error(`Something already runs on ${config.app.url}; stop it first`);
  const app = spawn(config.app.start, {
    shell: true, detached: true, stdio: "ignore", env: { ...process.env, BUGS: bugsEnv(bugs) },
  });
  try {
    for (let i = 0; !(await up()); i++) {
      if (i > 60 || app.exitCode !== null) throw new Error("The app did not start");
      await sleep(500);
    }
    return await fn();
  } finally {
    try { process.kill(-app.pid!, "SIGTERM"); } catch { /* already gone: keep the real error */ }
    for (let i = 0; i < 20 && (await up()); i++) await sleep(250);
  }
}
