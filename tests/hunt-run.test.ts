// Whole hunts against a fake `claude` and a tiny stand-in app: budgets, failures and model errors.
import { spawnSync } from "node:child_process";
import { existsSync, mkdtempSync, readdirSync, readFileSync, realpathSync, writeFileSync } from "node:fs";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { stringify } from "yaml";
import { expect, test } from "vitest";
import { loadConfig } from "../src/config.ts";

const freePort = () => new Promise<number>((done) => {
  const s = createServer().listen(0, () => { const { port } = s.address() as any; s.close(() => done(port)); });
});
const finding = (title: string) => ({ id: "x", persona: "x", title, severity: "high", steps: ["open the app"], expected: "works", actual: "breaks", evidence: [] });
const explored = (n: number, extra: object = {}) => ({ output: { findings: Array.from({ length: n }, (_, i) => finding(`bug ${i + 1}`)), coverage: "all" }, ...extra });

type Hunt = { status: number | null; out: string; run: any; proofs: any[] | null; calls: string[][] };

/** Runs `npm run hunt` with the given replies from the fake claude. */
async function hunt(replies: object[], budgets: object = {}, args: string[] = ["--prove"]): Promise<Hunt> {
  const dir = realpathSync(mkdtempSync(join(tmpdir(), "hunt-test-")));
  const port = await freePort();
  const base = loadConfig();
  const config = {
    ...base,
    app: { url: `http://localhost:${port}`, repo: ".", start: `node -e "require('node:http').createServer((q, r) => r.end('ok')).listen(${port})"` },
    budgets: { ...base.budgets, ...budgets },
    paths: { ...base.paths, runs: join(dir, "runs"), repro_tests: dir },
  };
  writeFileSync(join(dir, "config.yaml"), stringify(config));
  writeFileSync(join(dir, "plan.json"), JSON.stringify(replies));
  const child = spawnSync(resolve("node_modules/.bin/tsx"), ["src/hunt.ts", "--config", join(dir, "config.yaml"), "--persona", "fuzzer-fox", ...args], {
    encoding: "utf8",
    env: { ...process.env, PATH: `${resolve("tests/fixtures/fake-claude")}:${process.env.PATH}`, FAKE_PLAN: join(dir, "plan.json") },
  });
  const runDir = existsSync(join(dir, "runs")) ? join(dir, "runs", readdirSync(join(dir, "runs"))[0]!) : "";
  const read = (f: string) => (runDir && existsSync(join(runDir, f)) ? JSON.parse(readFileSync(join(runDir, f), "utf8")) : null);
  const callsFile = join(dir, "plan.json.calls");
  return {
    status: child.status, out: child.stdout + child.stderr, run: read("run.json"), proofs: read("proofs.json"),
    calls: existsSync(callsFile) ? readFileSync(callsFile, "utf8").trim().split("\n").map((l) => JSON.parse(l)) : [],
  };
}
const flag = (args: string[], name: string) => args[args.indexOf(name) + 1];

test("one failed test-writing call is recorded as unproven and the hunt goes on", async () => {
  const h = await hunt([explored(2), { crash: "writer fell over" }, { output: { code: "not ( a test" } }]);
  expect(h.status).toBe(0);
  expect(h.run.outcome).toBe("success");
  expect(h.proofs).toHaveLength(2);
  expect(h.proofs![0]).toMatchObject({ status: "unproven", reason: expect.stringContaining("test writer failed") });
  expect(h.proofs![1]).toMatchObject({ status: "unproven", reason: "does not parse" });
}, 60_000);

test("run.json is written even when the hunt itself fails", async () => {
  const h = await hunt([{ crash: "explorer fell over" }]);
  expect(h.status).toBe(1);
  expect(h.run).toMatchObject({ outcome: "error", error: expect.stringContaining("explorer fell over") });
}, 60_000);

test("the cost cap holds for the whole hunt, not each model call", async () => {
  const h = await hunt([explored(2, { cost: 1.5 }), { cost: 0.6, output: { code: "x(" } }, { cost: 0.6, output: { code: "x(" } }], { max_usd_per_run: 2 });
  expect(h.calls).toHaveLength(2); // the second writer is never started
  expect(Number(flag(h.calls[1]!, "--max-budget-usd"))).toBeCloseTo(0.5);
  expect(h.proofs![1]).toMatchObject({ status: "unproven", reason: "no test written (budget_spent)" });
  expect(h.run.estimated_usd).toBeCloseTo(2.1);
}, 60_000);

test("the step cap holds for the whole hunt, not each model call", async () => {
  // exploring takes 3 of 4 steps; the writer's second step goes over and it is stopped
  const h = await hunt([explored(1, { tools: 3 }), { tools: 3, wait: 5000, output: { code: "x(" } }], { max_steps_per_persona: 4 });
  expect(h.proofs![0]).toMatchObject({ status: "unproven", reason: "no test written (step_limit)" });
  expect(h.run.budget.steps_used).toBeGreaterThan(4);
}, 60_000);

test("a usage-limit reply makes hunt exit non-zero and print it", async () => {
  const limit = "You've hit your limit · resets 3pm (Europe/London)";
  const h = await hunt([{ error: limit }]);
  expect(h.status).toBe(3);
  expect(h.out).toContain(limit);
  expect(h.run).toMatchObject({ outcome: "model_error", error: limit });
}, 60_000);

test("a limit hit while writing a test stops the hunt too, instead of an unproven finding", async () => {
  const limit = "Claude AI usage limit reached";
  const h = await hunt([explored(1), { error: limit }]);
  expect(h.status).toBe(3);
  expect(h.out).toContain(limit);
}, 60_000);

test("a sign-in error with no reply makes hunt exit non-zero and print it", async () => {
  const login = "Invalid API key · Please run /login";
  const h = await hunt([{ crash: login }]);
  expect(h.status).toBe(3);
  expect(h.out).toContain(login);
}, 60_000);

test("eval stops non-zero with the message when the newest run hit a model error", async () => {
  const dir = realpathSync(mkdtempSync(join(tmpdir(), "eval-test-")));
  const runs = join(dir, "runs");
  const cases = readFileSync("golden/cases.jsonl", "utf8").trim().split("\n").map((l) => JSON.parse(l));
  const c = cases[0];
  const run = join(runs, "2026-12-03T00-00-00-000Z-x");
  spawnSync("mkdir", ["-p", run]);
  writeFileSync(join(run, "run.json"), JSON.stringify({
    persona: c.trigger.persona, bugs: c.bug_flags.join(",") || "none", proved: true, outcome: "model_error", error: "You've hit your limit", strayUrls: [],
  }));
  writeFileSync(join(dir, "config.yaml"), stringify({ ...loadConfig(), paths: { ...loadConfig().paths, runs } }));
  const out = spawnSync(resolve("node_modules/.bin/tsx"), ["scripts/eval-week1.ts", "--config", join(dir, "config.yaml")], { encoding: "utf8" });
  expect(out.status).toBe(3);
  expect(out.stderr).toContain("You've hit your limit");
  expect(existsSync(join(runs, "score-week1.md"))).toBe(false);
}, 60_000);

test("eval --gate exits non-zero on a failing score, and the same score without --gate exits 0", async () => {
  const dir = realpathSync(mkdtempSync(join(tmpdir(), "eval-gate-")));
  const runs = join(dir, "runs");
  const cases = readFileSync("golden/cases.jsonl", "utf8").trim().split("\n").map((l) => JSON.parse(l));
  // every hunt finished but proved nothing: recall 0 of 5, one hunt short of finishing
  cases.forEach((c: any, i: number) => {
    const run = join(runs, `2026-12-03T00-00-${String(i).padStart(2, "0")}-000Z-x`);
    spawnSync("mkdir", ["-p", run]);
    writeFileSync(join(run, "run.json"), JSON.stringify({
      persona: c.trigger.persona, bugs: c.bug_flags.join(",") || "none", proved: true,
      outcome: i === 0 ? "step_limit" : "success", strayUrls: [], estimated_usd: 0, duration_ms: 0,
    }));
  });
  writeFileSync(join(dir, "config.yaml"), stringify({ ...loadConfig(), paths: { ...loadConfig().paths, runs } }));
  const evalWith = (...extra: string[]) => spawnSync(resolve("node_modules/.bin/tsx"), ["scripts/eval-week1.ts", "--config", join(dir, "config.yaml"), ...extra], { encoding: "utf8" });
  const plain = evalWith();
  expect(plain.status).toBe(0);
  const gated = evalWith("--gate");
  expect(gated.status).toBe(1);
  expect(gated.stderr).toContain("Gate failed");
  expect(gated.stderr).toContain("recall 0 of 5, needs at least 4");
  expect(gated.stderr).toContain(`hunts not finished: ${cases[0].id}`);
  expect(existsSync(join(runs, "score-week1.md"))).toBe(true); // the score is still written
}, 60_000);
