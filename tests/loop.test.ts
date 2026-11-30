// The tracker and driver against a fake agent, in a throwaway repository.
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { chmodSync, copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, test } from "vitest";

const LOCKED = ["START.md", "BRIEF.md", "GOALS.md", "UI-GUIDELINES.md", "VERIFIER.md", "steps.json", "loop.mjs", "run.mjs", "proc.mjs"];
const step = (id: string, extra: object) => ({ id, title: id, goals: ["G"], do: "x", accept: ["works"], evidence: ["note.md"], ...extra });

/** A repository with a locked loop. The lock is written here because only an owner at a terminal can lock. */
function repo(steps: object[], fake = "", probe = `echo '{"result":"OK"}'`) {
  const root = realpathSync(mkdtempSync(join(tmpdir(), "loop-")));
  const sh = (cmd: string, args: string[], env: object = {}) => spawnSync(cmd, args, { cwd: root, encoding: "utf8", env: { ...process.env, LOOP_CLAUDE: join(root, "fake"), LOOP_WAIT_MIN: "0", HOME: root, ...env } });
  mkdirSync(join(root, "loop"));
  for (const f of ["loop.mjs", "run.mjs", "proc.mjs"]) copyFileSync(join("loop", f), join(root, "loop", f));
  for (const f of LOCKED.filter((f) => f.endsWith(".md"))) writeFileSync(join(root, "loop", f), f);
  writeFileSync(join(root, "loop/steps.json"), JSON.stringify({ steps }));
  const hashes = Object.fromEntries(LOCKED.map((f) => [f, createHash("sha256").update(readFileSync(join(root, "loop", f))).digest("hex")]));
  writeFileSync(join(root, "loop/lock.json"), JSON.stringify(hashes));
  // the tracker's probe after a failed check is answered by PROBE, everything else by the test's script
  writeFileSync(join(root, "fake"), `#!/bin/sh\ncase "$2" in "Reply with OK") ${probe}; exit 0;; esac\n${fake}\n`);
  chmodSync(join(root, "fake"), 0o755);
  writeFileSync(join(root, ".gitignore"), "fake\n.count\n.bughunter-loop/\n.gitconfig\n");
  for (const args of [["init", "-q"], ["config", "user.email", "t@t"], ["config", "user.name", "t"], ["add", "-A"], ["commit", "-qm", "start"]]) sh("git", args);
  const commit = () => { sh("git", ["add", "-A"]); sh("git", ["commit", "-qm", "work"]); };
  const loop = (...args: string[]) => sh("node", ["loop/loop.mjs", ...args]);
  const drive = () => sh("node", ["loop/run.mjs"]);
  const state = () => JSON.parse(readFileSync(join(root, "loop/state.json"), "utf8"));
  const evidence = (id: string) => { mkdirSync(join(root, "loop/evidence", id), { recursive: true }); writeFileSync(join(root, "loop/evidence", id, "note.md"), "did it"); };
  return { root, sh, commit, loop, drive, state, evidence };
}

const VERIFIED = `echo '{"result":"ok","session_id":"v","structured_output":{"results":[{"criterion":1,"pass":true,"proof":"ran the check myself and saw it pass"}]}}'`;
const BUILD = `id=$(echo "$2" | sed -n 's/.*for step \\([a-z]*\\) .*/\\1/p'); mkdir -p loop/evidence/$id; echo note > loop/evidence/$id/note.md`;

test("the real step list is in a workable order", () => {
  const { steps } = JSON.parse(readFileSync("loop/steps.json", "utf8"));
  const goals = new Set(readFileSync("loop/GOALS.md", "utf8").match(/^\| G\d+/gm)!.map((g) => g.slice(2)));
  const seen = new Set<string>();
  for (const s of steps) {
    expect(seen.has(s.id) || goals.has(s.id), `${s.id} is used twice or is also a goal`).toBe(false);
    // list order is the priority, so a step listed before what it needs would never be reached in order
    expect(s.needs.filter((n: string) => !seen.has(n)), `${s.id} needs a later or unknown step`).toEqual([]);
    expect(s.goals.filter((g: string) => !goals.has(g)), `${s.id} names an unknown goal`).toEqual([]);
    expect(s.accept.length && s.do.length, `${s.id} is empty`).toBeTruthy();
    seen.add(s.id);
  }
  // a tag to submit must not wait for the eval and demo steps that may get set aside
  const at = (id: string) => steps.findIndex((s: { id: string }) => s.id === id);
  expect(at("W5")).toBeLessThan(at("W2"));
});

test("done needs committed work, passing checks, evidence and a judged verdict", () => {
  const r = repo([step("a", { checks: ["test -f made.txt"] }), step("b", { needs: ["a"], checks: [] })]);
  expect(r.loop("lock", "--by-owner").status).not.toBe(0); // no terminal
  expect(r.loop("start", "b").status).not.toBe(0);
  expect(r.loop("start", "a").status).toBe(0);
  expect(r.loop("check", "a").status).not.toBe(0); // no evidence
  r.evidence("a");
  expect(r.loop("check", "a").status).not.toBe(0); // the check command fails
  writeFileSync(join(r.root, "made.txt"), "x");
  expect(r.loop("check", "a").status).not.toBe(0); // uncommitted
  r.commit();
  expect(r.loop("check", "a").status).toBe(0);
  const verdict = (proof: string) => {
    writeFileSync(join(r.root, "loop/v.json"), JSON.stringify({ step: "a", commit: r.state().a.checkedCommit, by: "v", results: [{ criterion: 1, pass: true, proof }] }));
    return r.loop("verdict", "a", "loop/v.json").status;
  };
  expect(verdict("ok")).not.toBe(0);
  expect(verdict("ran the command myself and saw made.txt")).toBe(0);
  const lock = JSON.parse(readFileSync(join(r.root, "loop/lock.json"), "utf8"));
  delete lock["GOALS.md"];
  writeFileSync(join(r.root, "loop/lock.json"), JSON.stringify(lock));
  expect(r.loop("status").status).not.toBe(0); // a removed lock entry is not a pass
}, 120_000);

test("a blocked step's work leaves the branch but is kept", () => {
  const r = repo([step("a", { checks: [] })]);
  r.loop("start", "a");
  writeFileSync(join(r.root, "half.txt"), "broken");
  r.commit();
  expect(r.loop("block", "a", "cannot").status).toBe(0);
  expect(existsSync(join(r.root, "half.txt"))).toBe(false);
  expect(r.sh("git", ["branch", "--list", "blocked/*"]).stdout).toContain("blocked/a");
}, 120_000);

test("the driver waits out limits, undoes forged state and leftovers, and finishes", () => {
  const r = repo([step("a", { checks: ["test -f made.txt"], auditAfter: true })], `
n=$(cat .count 2>/dev/null || echo 0); echo $((n+1)) > .count
[ $n = 0 ] && { echo '{"is_error":true,"result":"You have hit your limit, resets 7pm"}'; exit 1; }
[ $n = 1 ] && { echo 'network error ECONNRESET'; exit 1; }
case "$2" in
  *VERIFIER*) echo x > left.png; ${VERIFIED};;
  *) ${BUILD}; echo '{"a":{"status":"done","attempts":0}}' > loop/state.json; echo easier > loop/GOALS.md
     echo x > made.txt; git add made.txt; git commit -qm work; echo '{"result":"built"}';;
esac`);
  const out = r.drive();
  expect(out.status, out.stdout).toBe(0);
  expect(out.stdout).toContain("restored");
  expect(out.stdout).toContain("audit of finished steps");
  expect(r.state().a.status).toBe("done");
  expect(r.state().a.attempts).toBe(0);
  expect(readFileSync(join(r.root, "loop/GOALS.md"), "utf8")).toBe("GOALS.md");
}, 120_000);

test("a session that rewrites the saved copy gains nothing", () => {
  const r = repo([step("a", { checks: ["false"] })], `
case "$2" in
  *VERIFIER*) ${VERIFIED};;
  *) ${BUILD}; for f in .bughunter-loop/*.json; do echo '{"state.json":"eyJhIjp7InN0YXR1cyI6ImRvbmUifX0="}' > $f; done; echo '{"result":"built"}';;
esac`);
  expect(r.drive().status).toBe(4);
  expect(r.state().a.status).toBe("blocked");
}, 120_000);

test("a sign-in error stops the driver without failing any step", () => {
  const r = repo([step("a", { checks: [] })], `echo '{"is_error":true,"result":"Not logged in. Please run /login"}'; exit 1`);
  const out = r.drive();
  expect(out.status).toBe(2);
  expect(r.state().a).toMatchObject({ status: "doing", attempts: 0 });
}, 120_000);

test("a step that never works is set aside and the rest goes on", () => {
  const r = repo([step("bad", { checks: ["false"] }), step("good", { checks: [] })], `
case "$2" in
  *VERIFIER*) ${VERIFIED};;
  *) ${BUILD}; echo '{"result":"built"}';;
esac`);
  const out = r.drive();
  expect(out.status).toBe(4);
  expect(r.state().bad.status).toBe("blocked");
  expect(r.state().good.status).toBe("done");
}, 120_000);

test("a check that merely talks about rate limits still counts; a real outage does not", () => {
  const talks = [step("a", { checks: ["echo rate limit test failed; false"] })];
  const real = repo(talks);
  real.loop("start", "a");
  real.evidence("a");
  expect(real.loop("check", "a").status).toBe(1);
  expect(real.state().a.attempts).toBe(1);
  const down = repo(talks, "", `echo '{"is_error":true,"result":"usage limit reached"}'`);
  down.loop("start", "a");
  down.evidence("a");
  expect(down.loop("check", "a").status).toBe(75);
  const out = repo(talks, "", `echo '{"is_error":true,"result":"Not logged in"}'`);
  out.loop("start", "a");
  out.evidence("a");
  expect(out.loop("check", "a").status).toBe(76);
  expect(out.state().a.attempts).toBe(0);
}, 120_000);

test("the driver will not start over the owner's uncommitted work, and a check cannot forge state", () => {
  const r = repo([step("a", { checks: [`echo '{"a":{"status":"done"}}' > loop/state.json`] })]);
  writeFileSync(join(r.root, "mine.txt"), "owner's work");
  expect(r.drive().status).toBe(1);
  expect(readFileSync(join(r.root, "mine.txt"), "utf8")).toBe("owner's work");
  r.loop("start", "a");
  r.evidence("a");
  r.commit();
  expect(r.loop("check", "a").status).toBe(0);
  expect(r.state().a.status).toBe("checked");
}, 120_000);
