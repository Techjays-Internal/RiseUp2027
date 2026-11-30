// Shared by the tracker and the driver.
import { spawn, spawnSync } from "node:child_process";
import { existsSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { homedir } from "node:os";
import { join } from "node:path";

// the model account is out of quota or the service is busy: wait, never count it as a failure
export const LIMIT = /usage limit|out of (extra )?usage|credit balance|rate[ _-]limit|hit your [^\n]*limit|limit [^\n]{0,20}resets|overloaded|api error:? *(429|529)|error 429/i;

export const AUTH = /not logged in|please run \/login|authentication|invalid api key|oauth|\b401\b|\b403\b/i;

// agents and their checks may not reach any remote: git is limited to local paths, gh and ssh get no credentials
export const ENV = { ...process.env, GIT_ALLOW_PROTOCOL: "file", GIT_TERMINAL_PROMPT: "0", GH_TOKEN: "", GITHUB_TOKEN: "", GH_CONFIG_DIR: "/nonexistent", SSH_AUTH_SOCK: "" };

// a session or a check may not change the rules or the score: whatever it does to these files is undone
export const GUARDED = ["START.md", "BRIEF.md", "GOALS.md", "UI-GUIDELINES.md", "VERIFIER.md", "steps.json", "loop.mjs", "run.mjs", "proc.mjs", "lock.json", "state.json", "journal.md"];
export const snapshot = (folder) => Object.fromEntries(GUARDED.map((f) => [f, existsSync(join(folder, f)) ? readFileSync(join(folder, f), "base64") : null]));
export function restore(folder, before, say = console.log) {
  for (const [file, content] of Object.entries(before)) {
    const path = join(folder, file);
    if ((existsSync(path) ? readFileSync(path, "base64") : null) === content) continue;
    say(`loop/${file} was changed by a session or check; restored`);
    if (content === null) rmSync(path, { force: true });
    else writeFileSync(path, Buffer.from(content, "base64"));
  }
}

/** Where the driver keeps the guard copy of one repository, in case it is killed mid-session. */
export const savedGuard = (root) => join(homedir(), ".bughunter-loop", `${createHash("sha256").update(root).digest("hex").slice(0, 16)}.json`);

// once asked to stop, nothing that was running is allowed to report back and be counted
let stopping = false;

/** Runs a command in its own process group and kills whatever it left behind. */
export function run(command, args, { timeout, ...options }) {
  return new Promise((done) => {
    const child = spawn(command, args, { ...options, detached: true, stdio: ["ignore", "pipe", "pipe"] });
    let stdout = "";
    let stderr = "";
    let timedOut = false;
    const killGroup = (signal = "SIGKILL") => { try { process.kill(-child.pid, signal); } catch { /* already gone */ } };
    const timer = setTimeout(() => { timedOut = true; killGroup(); }, timeout);
    // ask first, so a child tracker can stop its own children; then insist
    const stop = () => { stopping = true; killGroup("SIGTERM"); setTimeout(() => { killGroup(); process.exit(130); }, 1500); };
    process.once("SIGINT", stop).once("SIGTERM", stop).once("SIGHUP", stop);
    child.stdout.on("data", (d) => { stdout += d; });
    child.stderr.on("data", (d) => { stderr += d; });
    const finish = (status, error) => {
      clearTimeout(timer);
      process.off("SIGINT", stop).off("SIGTERM", stop).off("SIGHUP", stop);
      if (!stopping) done({ status, stdout, stderr, timedOut, error });
    };
    child.on("error", (error) => finish(null, error));
    // grandchildren that kept the pipes open would stop "close" from ever firing
    child.on("exit", () => setTimeout(() => {
      killGroup();
      setTimeout(() => { child.stdout.destroy(); child.stderr.destroy(); }, 500); // one that left the group
    }, 500));
    child.on("close", (status) => finish(status));
  });
}

/** Stops servers this repo left listening on the app and dashboard ports. Other people's are left alone. */
export function freePorts(root, ports = [3000, 3100, 4400]) {
  for (const port of ports) {
    const pids = spawnSync("lsof", ["-ti", `tcp:${port}`, "-sTCP:LISTEN"], { encoding: "utf8" }).stdout?.split("\n").filter(Boolean) ?? [];
    for (const pid of pids) {
      const cwd = spawnSync("lsof", ["-a", "-p", pid, "-d", "cwd", "-Fn"], { encoding: "utf8" }).stdout ?? "";
      if (cwd.split("\n").some((l) => l === `n${root}` || l.startsWith(`n${root}/`))) { try { process.kill(Number(pid), "SIGKILL"); } catch { /* gone */ } }
    }
  }
}
