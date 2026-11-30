#!/usr/bin/env node
// Drives the loop unattended: a fresh builder session per step, then a separate verifier session.
//   caffeinate -i node loop/run.mjs
// Stop with Ctrl-C and start again at any time: progress is in loop/state.json and git.
import { spawnSync } from "node:child_process";
import { appendFileSync, existsSync, mkdirSync, readFileSync, realpathSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { AUTH, ENV, freePorts, LIMIT, restore, run, savedGuard, snapshot } from "./proc.mjs";

const LOOP = realpathSync(dirname(fileURLToPath(import.meta.url)));
const ROOT = dirname(LOOP);
const CLAUDE = process.env.LOOP_CLAUDE ?? "claude";
const WAIT_MIN = Number(process.env.LOOP_WAIT_MIN ?? 20);
const MAX_SESSIONS = Number(process.env.LOOP_MAX_SESSIONS ?? 200);
const STALL = 4; // sessions on one step in one run before it is set aside
const MAX_ERRORS = 8; // errors in a row that are not a usage limit: something is wrong with the setup
const MAX_WAITS = 600; // usage-limit waits, about eight days
// the session ran but could not finish: a fault of the step, counted like any other try
const STEP_FAULT = /context (limit|window)|prompt is too long|maximum.*turns|budget/i;
const say = (text) => {
  console.log(`[loop ${new Date().toLocaleTimeString()}] ${text}`);
  appendFileSync(join(LOOP, "driver.log"), `${new Date().toISOString()} ${text}\n`);
};
const stop = (code, why) => { say(why); rmSync(join(LOOP, ".driver.pid"), { force: true }); process.exit(code); };
const sh = (cmd, args) => spawnSync(cmd, args, { cwd: ROOT, encoding: "utf8", maxBuffer: 100_000_000 });
const sleep = (min) => new Promise((done) => setTimeout(done, min * 60_000));
const tracker = async (...args) => {
  const out = await run("node", [join(LOOP, "loop.mjs"), ...args], { cwd: ROOT, env: ENV, timeout: 5 * 60 * 60_000 });
  process.stdout.write(out.stdout + out.stderr);
  return { ok: out.status === 0, status: out.status, text: out.stdout + out.stderr };
};
/** The tracker, waiting out usage limits and passing errors hit inside a check. */
const patient = async (...args) => {
  for (let waits = 0, errors = 0; ; waits++) {
    const out = await tracker(...args);
    if (out.status === 76) stop(2, "sign-in problem during a check, nothing was marked failed. Sign in and start again");
    if (out.status === 77 && ++errors >= MAX_ERRORS) stop(3, "the model cannot be reached after a check, nothing was marked failed");
    if (![75, 77].includes(out.status) || waits >= MAX_WAITS) return out;
    say(`model unavailable during ${args.join(" ")}; waiting ${WAIT_MIN} minutes`);
    await sleep(WAIT_MIN);
  }
};
const save = (message) => { sh("git", ["add", "loop"]); sh("git", ["commit", "-qm", `loop: ${message}`, "--", "loop"]); };

// The copy in memory is the one trusted. The file outside the repository is only for a driver that was killed
// mid-session; an agent running as the same user could still edit that file.
let held = null;
const SAVED = savedGuard(ROOT);
function guard() {
  held = snapshot(LOOP);
  mkdirSync(dirname(SAVED), { recursive: true, mode: 0o700 });
  writeFileSync(SAVED, JSON.stringify(held), { mode: 0o600 });
}
function unguard() {
  const before = held ?? (existsSync(SAVED) ? JSON.parse(readFileSync(SAVED, "utf8")) : null);
  if (!before) return;
  if (!held) say("the last driver was killed during a session: restoring the loop files saved before it");
  restore(LOOP, before, say);
  held = null;
  rmSync(SAVED, { force: true });
}

/** One headless session. Usage limits and passing errors are waited out and never count against a step. */
async function session(prompt, minutes, extra = [], deny = "") {
  let errors = 0;
  let waits = 0;
  for (;;) {
    guard();
    const proc = await run(CLAUDE, [
      "-p", prompt, "--output-format", "json",
      // project settings only: no personal plugins, output styles or connectors that would stop to ask
      "--setting-sources", "project,local", "--strict-mcp-config",
      "--permission-mode", process.env.LOOP_PERMISSION_MODE ?? "auto",
      "--disallowedTools", `Bash(git push:*),Bash(git remote:*),Bash(gh:*),AskUserQuestion${deny}`,
      ...extra,
    ], { cwd: ROOT, env: ENV, timeout: minutes * 60_000 });
    unguard();
    freePorts(ROOT);
    if (proc.error?.code === "ENOENT") stop(2, `cannot run ${CLAUDE}: not found`);
    if (proc.timedOut) return { failed: true, result: `the session ran past ${minutes} minutes` };
    let out;
    try { out = JSON.parse(proc.stdout); } catch { out = { is_error: true, result: `${proc.stdout}\n${proc.stderr}` }; }
    if (!out.is_error) return out;
    const message = String(out.result ?? out.subtype).slice(0, 600);
    if (STEP_FAULT.test(`${out.subtype} ${message}`)) return { failed: true, result: message };
    if (LIMIT.test(message)) {
      if (++waits > MAX_WAITS) stop(3, "the usage limit did not lift; start the driver again later");
      say(`usage limit or overload; waiting ${WAIT_MIN} minutes`);
      await sleep(WAIT_MIN);
      continue;
    }
    if (AUTH.test(message)) stop(2, `sign-in problem, nothing was marked failed. Sign in and start again: ${message}`);
    if (++errors >= MAX_ERRORS) stop(3, `${errors} errors in a row, nothing was marked failed: ${message}`);
    say(`session error ${errors}/${MAX_ERRORS}, retrying: ${message.slice(0, 200)}`);
    await sleep(Math.min(WAIT_MIN, WAIT_MIN * errors / 4));
  }
}

const builder = (s, problem) => `You are the BUILDER for step ${s.id} of the loop in loop/. Work alone: nobody can answer questions.
Read loop/START.md, then run: node loop/loop.mjs status
Your step is ${s.id} and it is already started. Read it in loop/steps.json (do, accept, checks, evidence) with the goals it names.
Read loop/evidence/${s.id}/ and git log first: an earlier session may have done part of it.
Finish the step, save its evidence in loop/evidence/${s.id}/, and commit all code. Do not run any other loop.mjs command: the driver does that.
If the step truly cannot be done, write why in loop/evidence/${s.id}/blocked.txt and stop.
${problem ? `The last attempt was not accepted:\n${problem}` : ""}`;

const verifier = (s) => `You are the VERIFIER for step ${s.id}. You did not build it. Follow loop/VERIFIER.md exactly.
The checks passed on commit ${s.checkedCommit}. Judge every acceptance criterion of ${s.id} in loop/steps.json by your own observation.
Do not change any file in the repository. Reply with the verdict only.`;

const VERDICT = JSON.stringify({
  type: "object", required: ["results"],
  properties: { results: { type: "array", items: { type: "object", required: ["criterion", "pass", "proof"],
    properties: { criterion: { type: "integer" }, pass: { type: "boolean" }, proof: { type: "string" } } } } },
});

const pidFile = join(LOOP, ".driver.pid");
try { process.kill(Number(readFileSync(pidFile, "utf8")), 0); console.error("a driver is already running"); process.exit(1); } catch { /* none */ }
writeFileSync(pidFile, String(process.pid));
unguard(); // left over only if the last driver was killed during a session
// never sweep up work that is not the loop's own
const building = join(LOOP, ".building");
const dirty = sh("git", ["status", "--porcelain", "--", ".", ":(exclude)loop"]).stdout.trim();
if (dirty && !existsSync(building)) stop(1, `commit or stash your work before starting the driver:\n${dirty}`);
if (!(await tracker("status")).ok) stop(1, "not locked, or locked files changed");

const tries = new Map();
let problem = "";
for (let n = 1; n <= MAX_SESSIONS; n++) {
  const stateFile = join(LOOP, "state.json");
  if (existsSync(stateFile) && JSON.parse(readFileSync(stateFile, "utf8"))._audit) {
    say("audit of finished steps");
    await patient("audit");
    save("audit");
  }
  const next = await tracker("next", "--json");
  if (!next.ok) stop(1, "the tracker refused; see above");
  const s = JSON.parse(next.text);
  if (!s) break;
  const key = `${s.id}:${s.status === "checked" ? "verify" : "build"}`;
  tries.set(key, (tries.get(key) ?? 0) + 1);
  if (tries.get(key) > STALL) {
    await tracker("block", s.id, `no progress after ${STALL} sessions: ${problem.slice(0, 500)}`);
    rmSync(join(LOOP, ".building"), { force: true }); // its work has been put away
    save(`${s.id} blocked`);
    continue;
  }
  if (s.status === "todo") {
    if (!(await tracker("start", s.id)).ok) stop(1, `could not start ${s.id}`);
    save(`${s.id} started`);
    problem = "";
    s.status = "doing";
  }
  const folder = join(LOOP, "evidence", s.id);
  if (s.status === "doing") {
    say(`session ${n}: building ${s.id} ${s.title}`);
    writeFileSync(building, s.id); // uncommitted code from here on is the builder's
    const out = await session(builder(s, problem || s.reason), 120);
    say(`builder ended: ${String(out.result).slice(0, 300).replace(/\n/g, " ")}`);
    const gaveUp = join(folder, "blocked.txt");
    if (existsSync(gaveUp)) {
      const why = readFileSync(gaveUp, "utf8").slice(0, 500);
      renameSync(gaveUp, join(folder, `blocked-${Date.now()}.txt`));
      await tracker("block", s.id, why);
      rmSync(building, { force: true });
    } else if (out.failed) {
      problem = String(out.result);
    } else {
      const checked = await patient("check", s.id);
      problem = checked.ok ? "" : checked.text.slice(-3000);
    }
    if (!sh("git", ["status", "--porcelain", "--", ".", ":(exclude)loop"]).stdout.trim()) rmSync(building, { force: true });
    save(`${s.id} ${problem ? "not yet" : "built"}`);
  } else {
    say(`session ${n}: verifying ${s.id}`);
    const out = await session(verifier(s), 60, ["--json-schema", VERDICT], ",Edit,Write,NotebookEdit");
    // anything the verifier left in the code folders is put away, not allowed to block the step
    sh("git", ["stash", "push", "--include-untracked", "-m", `left by the verifier of ${s.id}`, "--", ".", ":(exclude)loop"]);
    if (!out.structured_output) {
      problem = `the verifier gave no verdict: ${String(out.result).slice(0, 500)}`;
      say(problem);
      continue;
    }
    mkdirSync(folder, { recursive: true });
    const file = join(folder, "verdict-in.json");
    writeFileSync(file, JSON.stringify({ step: s.id, commit: s.checkedCommit, by: `verifier session ${out.session_id}`, ...out.structured_output }, null, 2));
    const done = await tracker("verdict", s.id, file);
    rmSync(file, { force: true });
    problem = done.ok ? "" : done.text.slice(-3000);
    save(`${s.id} ${done.ok ? "done" : "rejected"}`);
  }
}
const status = await tracker("status");
const all = /^(\d+) of \1 done$/m.test(status.text);
stop(all ? 0 : 4, all ? "ALL DONE" : "stopped: owner steps or blocked steps remain, or the session limit was reached");
