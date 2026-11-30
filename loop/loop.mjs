#!/usr/bin/env node
// The only way a step changes status. It runs the checks itself, so "done" is never just claimed.
// A tripwire against mistakes and shortcuts, not a security boundary: an agent with a shell can edit anything.
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { appendFileSync, existsSync, mkdirSync, readFileSync, realpathSync, renameSync, rmSync, statSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { AUTH, ENV, freePorts, LIMIT, restore, run, savedGuard, snapshot } from "./proc.mjs";

const LOOP = realpathSync(dirname(fileURLToPath(import.meta.url)));
const ROOT = dirname(LOOP);
export const LOCKED = ["START.md", "BRIEF.md", "GOALS.md", "UI-GUIDELINES.md", "VERIFIER.md", "steps.json", "loop.mjs", "run.mjs", "proc.mjs"];
const MAX_ATTEMPTS = 3;
const CODE = [".", ":(exclude)loop"];

const read = (file) => JSON.parse(readFileSync(join(LOOP, file), "utf8"));
const write = (file, data) => { // never leaves a half-written file behind
  writeFileSync(join(LOOP, `${file}.tmp`), JSON.stringify(data, null, 2) + "\n");
  renameSync(join(LOOP, `${file}.tmp`), join(LOOP, file));
};
const hash = (file) => createHash("sha256").update(readFileSync(join(LOOP, file))).digest("hex");
const git = (...args) => spawnSync("git", args, { cwd: ROOT, encoding: "utf8" }).stdout.trim();
const head = () => git("rev-parse", "HEAD");
const dirty = () => git("status", "--porcelain", "--", ...CODE);
const die = (message) => { console.error(`REFUSED: ${message}`); process.exit(1); };

const [command, id, ...rest] = process.argv.slice(2).filter((a) => !a.startsWith("--"));
const journal = (text) => appendFileSync(join(LOOP, "journal.md"), `- ${new Date().toISOString()} · ${text}\n`);
const driverRunning = () => {
  try { process.kill(Number(readFileSync(join(LOOP, ".driver.pid"), "utf8")), 0); return true; } catch { return false; }
};
// agents have no terminal and run inside Claude Code, so they cannot act as the owner (a tripwire, not a lock)
const owner = () => {
  if (!process.argv.includes("--by-owner") || !process.stdin.isTTY || process.env.CLAUDECODE) die("only the owner may run this, in their own terminal, with --by-owner");
  if (driverRunning()) die("stop the driver first");
  // finish an interrupted run's clean-up now, so the next start cannot undo what the owner does here.
  // When locking, the owner's current files are what counts.
  const saved = savedGuard(ROOT);
  if (existsSync(saved)) {
    if (command !== "lock") restore(LOOP, JSON.parse(readFileSync(saved, "utf8")));
    rmSync(saved);
  }
};

if (command === "lock") {
  owner();
  write("lock.json", Object.fromEntries(LOCKED.map((f) => [f, hash(f)])));
  journal("owner locked the goals and steps");
  console.log("Locked. The loop may start.");
  process.exit(0);
}

if (!existsSync(join(LOOP, "lock.json"))) die("not locked yet: the owner reviews the loop files, then runs `node loop/loop.mjs lock --by-owner`");
const lock = read("lock.json");
const changed = LOCKED.filter((f) => !existsSync(join(LOOP, f)) || lock[f] !== hash(f)); // a missing entry counts too
if (changed.length) die(`locked files changed: ${changed.join(", ")}. Restore them (git checkout) or ask the owner to lock again`);

const steps = read("steps.json").steps;
const load = () => (existsSync(join(LOOP, "state.json")) ? read("state.json") : {});
let state = load();
const of = (step) => state[step.id] ?? { status: "todo", attempts: 0 };
// re-read before writing: checks run for a long time
const set = (step, patch) => { state = load(); state[step.id] = { ...of(step), ...patch }; write("state.json", state); };
const flag = (name, value) => { state = load(); state[name] = value; write("state.json", state); };
const step = () => steps.find((s) => s.id === id) ?? die(`no step "${id}"`);
// an owner step waiting for its approval does not hold up independent work
const open = () => steps.find((s) => of(s).status === "doing" || (of(s).status === "checked" && !s.owner));
const ready = (s) => of(s).status === "todo" && (s.needs ?? []).every((n) => of({ id: n }).status === "done");
const next = () => open() ?? steps.find(ready);
const evidence = (s) => join(LOOP, "evidence", s.id);

function show(s) {
  console.log(`\n${s.id} [${of(s).status}, failed attempts ${of(s).attempts}] ${s.title}${s.owner ? "  (OWNER step)" : ""}`);
  console.log(`goals: ${s.goals.join(", ")}\n\n${s.do}\n\nAccept when:`);
  s.accept.forEach((a, i) => console.log(`  ${i + 1}. ${a}`));
  console.log(`Checks the loop runs:\n${(s.checks ?? []).map((c) => `  $ ${c}`).join("\n") || "  (none)"}`);
  console.log(`Evidence to save in loop/evidence/${s.id}/:\n${(s.evidence ?? []).map((e) => `  - ${e}`).join("\n") || "  (check logs only)"}`);
  if (of(s).reason) console.log(`Last problem: ${of(s).reason}`);
}

/** Takes an unfinished step's work off the branch so it cannot break later steps. Nothing is lost. */
function setAside(s) {
  const { startCommit, status } = of(s);
  if (!startCommit || !["doing", "checked"].includes(status) || s.owner) return;
  if (dirty()) git("stash", "push", "--include-untracked", "-m", `blocked ${s.id}`, "--", ...CODE);
  if (!git("diff", "--name-only", startCommit, "HEAD", "--", ...CODE)) return;
  const branch = `blocked/${s.id}-${Date.now()}`;
  git("branch", branch);
  git("restore", `--source=${startCommit}`, "--staged", "--worktree", "--", ...CODE);
  git("commit", "-qm", `loop: set aside ${s.id} (kept on ${branch})`);
  journal(`${s.id} work moved to ${branch}`);
}

function block(s, reason, attempts = of(s).attempts) {
  setAside(s);
  set(s, { status: "blocked", attempts, reason });
  journal(`${s.id} blocked: ${reason}`);
}

function fail(s, reason) {
  const attempts = of(s).attempts + 1;
  journal(`${s.id} failed (${attempts}/${MAX_ATTEMPTS}): ${reason}`);
  if (attempts >= MAX_ATTEMPTS) block(s, reason, attempts);
  else set(s, { status: "doing", attempts, reason });
  console.error(`${s.id} ${of(s).status}: ${reason}`);
  process.exit(1);
}

/** After a failed check: is it the model account or the network, rather than the work? */
async function outage() {
  const probe = await run(process.env.LOOP_CLAUDE ?? "claude", ["-p", "Reply with OK", "--output-format", "json", "--setting-sources", "", "--strict-mcp-config", "--tools", ""], { cwd: ROOT, env: ENV, timeout: 5 * 60_000 });
  try { const out = JSON.parse(probe.stdout); return out.is_error ? String(out.result) : null; } catch { return `${probe.stdout}${probe.stderr}` || "no answer"; }
}

/** Runs a step's commands and keeps their output. Returns the first one that failed. */
async function runChecks(s, folder) {
  mkdirSync(folder, { recursive: true });
  for (const [i, cmd] of (s.checks ?? []).entries()) {
    const before = snapshot(LOOP);
    const out = await run("/bin/sh", ["-c", cmd], { cwd: ROOT, env: ENV, timeout: 120 * 60_000 });
    restore(LOOP, before);
    freePorts(ROOT);
    writeFileSync(join(folder, `check-${i + 1}.log`), `$ ${cmd}\ncommit ${head()}\nexit ${out.status}\n\n${out.stdout}${out.stderr}`);
    console.log(`${out.status === 0 ? "ok  " : "FAIL"} ${cmd}`);
    const down = out.status !== 0 && (await outage());
    if (down) {
      console.error(`the model cannot be reached, so this check is not counted: ${down.slice(0, 300)}`);
      // 76 sign in again, 75 wait for the limit, 77 something else: retry only a few times
      process.exit(AUTH.test(down) ? 76 : LIMIT.test(down) ? 75 : 77);
    }
    if (out.status !== 0) return cmd;
  }
}

if (command === "status" || !command) {
  for (const s of steps) console.log(`${of(s).status.padEnd(8)} ${s.id.padEnd(4)} ${s.title}`);
  console.log(`\n${steps.filter((s) => of(s).status === "done").length} of ${steps.length} done`);
} else if (command === "next") {
  const s = next();
  if (process.argv.includes("--json")) console.log(JSON.stringify(s ? { ...s, ...of(s) } : null));
  else if (s) show(s);
  else console.log(steps.every((x) => of(x).status === "done") ? "ALL DONE" : "STOP: nothing can start. Report the blocked steps to the owner.");
} else if (command === "start") {
  const s = step();
  if (open()) die(`${open().id} is still open`);
  if (!ready(s)) die(`${s.id} is not ready (status ${of(s).status}, needs ${(s.needs ?? []).join(", ") || "nothing"})`);
  set(s, { status: "doing", startCommit: head() });
  journal(`${s.id} started at ${head().slice(0, 7)}`);
  show(s);
} else if (command === "check") {
  const s = step();
  if (of(s).status !== "doing") die(`${s.id} is ${of(s).status}, not doing`);
  if (dirty()) die(`commit your work first:\n${dirty()}`);
  const missing = (s.evidence ?? []).filter((e) => !existsSync(join(evidence(s), e)) || statSync(join(evidence(s), e)).size === 0);
  if (missing.length) die(`missing evidence in loop/evidence/${s.id}/: ${missing.join(", ")}`);
  const failed = await runChecks(s, evidence(s));
  if (failed) fail(s, `check failed: ${failed}`);
  if (dirty()) fail(s, `a check left files outside loop/: ${dirty()}`);
  set(s, { status: "checked", checkedCommit: head(), reason: "" });
  journal(`${s.id} checks passed at ${head().slice(0, 7)}`);
  console.log(`${s.id} checked. Now a verifier (see VERIFIER.md) must pass it.`);
} else if (command === "verdict") {
  const s = step();
  if (s.owner) die("an owner step is closed with `approve`");
  if (of(s).status !== "checked") die(`${s.id} is ${of(s).status}, not checked`);
  const file = rest[0] ?? die("usage: verdict <id> <file.json>");
  const verdict = JSON.parse(readFileSync(file, "utf8"));
  const commit = of(s).checkedCommit;
  if (verdict.step !== s.id || verdict.commit !== commit) die(`the verdict must name step ${s.id} and commit ${commit}`);
  if (dirty() || git("diff", "--name-only", commit, "--", ...CODE)) {
    set(s, { status: "doing", reason: "code changed after the checks" });
    die("code changed after the checks: run check again");
  }
  const results = verdict.results ?? [];
  const unjudged = s.accept.map((_, i) => i + 1).filter((n) => !results.some((r) => r.criterion === n && String(r.proof ?? "").length > 20));
  if (unjudged.length) die(`no verdict with proof for criteria ${unjudged.join(", ")}`);
  writeFileSync(join(evidence(s), "verdict.json"), JSON.stringify(verdict, null, 2));
  const bad = results.filter((r) => r.pass !== true);
  if (bad.length) fail(s, `verifier: ${bad.map((r) => `#${r.criterion} ${r.proof}`).join(" | ")}`);
  set(s, { status: "done", reason: "" });
  // remembered, so a crash right now cannot skip it
  if (s.auditAfter) flag("_audit", true);
  journal(`${s.id} DONE, verified by ${verdict.by}`);
  console.log(`${s.id} done.`);
} else if (command === "approve") {
  owner();
  state = load();
  const s = step();
  if (!s.owner || of(s).status !== "checked") die("approve is for a checked owner step");
  set(s, { status: "done" });
  journal(`${s.id} DONE, approved by the owner`);
} else if (command === "block") {
  block(step(), rest.join(" ") || die("say why"));
} else if (command === "unblock") {
  owner();
  state = load();
  set(step(), { status: "todo", attempts: 0, reason: "" });
  journal(`${id} unblocked by the owner`);
} else if (command === "audit") {
  // re-runs every finished step's checks: later work must not have broken earlier steps
  const broken = [];
  for (const s of steps) {
    if (of(s).status === "done" && !s.owner && s.audit !== false && (await runChecks(s, join(LOOP, "evidence", "audit", s.id)))) broken.push(s);
  }
  // whatever was built on a broken step is no longer trusted either
  const reopen = new Set(broken.map((s) => s.id));
  for (const s of steps) if ((s.needs ?? []).some((n) => reopen.has(n))) reopen.add(s.id);
  for (const s of steps) if (reopen.has(s.id) && !s.owner && of(s).status === "done") set(s, { status: "todo", reason: "audit found it, or a step it needs, broken" });
  flag("_audit", false);
  journal(`audit at ${head().slice(0, 7)}: ${broken.length ? `BROKEN ${broken.map((s) => s.id).join(", ")}` : "clean"}`);
  process.exit(broken.length ? 1 : 0);
} else die(`unknown command "${command}"`);
