// npm run eval:week1               score the latest run for every case
// npm run eval:week1 -- --run      first do the hunts that have no run yet
// npm run eval:week1 -- --fresh    do every hunt again, then score only those
// npm run eval:week1 -- --gate     exit 1 unless recall >= 4 of 5, no proven test is wrong, every hunt finished
// A usage limit or sign-in error stops the eval with a non-zero exit: it must never look like missed bugs.
import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { parseArgs } from "node:util";
import { loadConfig } from "../src/config.ts";
import { runSpec, type Proof } from "../src/prover.ts";
import { gate, scoreCase, type Scored } from "../src/score.ts";

const { values: opts } = parseArgs({
  options: { config: { type: "string", default: "bughunter.config.yaml" }, run: { type: "boolean" }, fresh: { type: "boolean" }, gate: { type: "boolean" } },
});
const config = loadConfig(opts.config);
const MODEL_ERROR_EXIT = 3; // as in src/hunt.ts
const stop = (why: string): never => {
  console.error(`Eval stopped by a model error, not scored: ${why}`);
  process.exit(MODEL_ERROR_EXIT);
};
const cases = readFileSync("golden/cases.jsonl", "utf8").trim().split("\n").map((line) => JSON.parse(line));
const key = (persona: string, flags: number[]) => `${persona} ${[...flags].sort((a, b) => a - b).join(",") || "none"}`;
const read = (dir: string, file: string) => JSON.parse(readFileSync(join(dir, file), "utf8"));

/** Newest proved run for each persona and bug set. */
function latestRuns(since: string): Map<string, string> {
  const runs = new Map<string, string>();
  const names = existsSync(config.paths.runs) ? readdirSync(config.paths.runs).sort() : [];
  for (const name of names) {
    const dir = join(config.paths.runs, name);
    if (name < since || !existsSync(join(dir, "run.json"))) continue;
    const run = read(dir, "run.json");
    if (!run.proved) continue;

    const flags = run.bugs === "none" ? [] : run.bugs.split(",").map(Number);
    runs.set(key(run.persona, flags), dir);
  }
  return runs;
}

const started = new Date().toISOString().replace(/[:.]/g, "-");
const fresh = Boolean(opts.fresh);
if (fresh || opts.run) {
  const done = new Set(fresh ? [] : latestRuns("").keys());
  for (const c of cases) {
    const k = key(c.trigger.persona, c.bug_flags);
    if (done.has(k)) continue;
    done.add(k);
    console.log(`hunting: ${k}`);
    const [persona, bugs] = k.split(" ") as [string, string];
    const out = spawnSync("npm", ["run", "hunt", "--", "--persona", persona, "--bugs", bugs, "--prove", "--config", opts.config!], { stdio: "inherit" });
    if (out.status === MODEL_ERROR_EXIT) stop(`hunt ${k} (message above)`);
    if (out.status !== 0) console.error(`hunt failed: ${k}`);
  }
}

/** For one proven test: does it pass with no bugs, and which of the run's bugs make it fail? */
function attribute(proof: Proof, flags: number[], dir: string): Scored {
  const spec = proof.spec.split("/").pop()!;
  const status = (bugs: string) => runSpec(spec, bugs, join(dir, "score", spec, bugs)).status;
  const clean = status("none") === "passed";
  return { clean, bugs: clean ? flags.filter((n) => status(String(n)) === "failed") : [] };
}

const runs = latestRuns(fresh ? started : "");
// the newest run counts, so a limit hit after a good run still stops the eval
for (const dir of runs.values()) {
  const run = read(dir, "run.json");
  if (run.outcome === "model_error") stop(`${dir}: ${run.error}`);
}
const rows = cases.map((c) => {
  const dir = runs.get(key(c.trigger.persona, c.bug_flags));
  if (!dir) {
    return { c, usd: 0, ms: 0, outcome: "no run", result: { pass: false, why: "no run (use --run)", found: [] as number[], falseAlarms: 0, proven: 0 } };
  }
  const proofs: Proof[] = existsSync(join(dir, "proofs.json")) ? read(dir, "proofs.json") : [];
  const scored = proofs.filter((p) => p.status === "proven").map((p) => attribute(p, c.bug_flags, dir));
  const run = read(dir, "run.json");
  return { c, outcome: run.outcome as string, usd: run.estimated_usd as number, ms: (run.duration_ms ?? 0) as number, result: scoreCase(c, scored, run.strayUrls, run.outcome) };
});

const expected = new Set<number>(cases.flatMap((c) => c.bug_flags));
const found = new Set<number>(rows.flatMap((r) => r.result.found));
const sum = (pick: (r: (typeof rows)[number]) => number) => rows.reduce((total, r) => total + pick(r), 0);
const table = [
  "# Week 1 score", "",
  `- Cases passed: ${rows.filter((r) => r.result.pass).length} of ${rows.length}`,
  `- Recall: ${found.size} of ${expected.size} planted bugs`,
  `- Proven tests: ${sum((r) => r.result.proven)}; wrong ones (fail with bugs off, or match no planted bug): ${sum((r) => r.result.falseAlarms)}`,
  `- Hunt time: ${Math.round(sum((r) => r.ms) / 1000)} s; estimated API-price cost: $${sum((r) => r.usd).toFixed(2)}`, "",
  "| case | persona | bugs on | result | note |", "| --- | --- | --- | --- | --- |",
  ...rows.map(({ c, result }) => `| ${c.id} | ${c.trigger.persona} | ${c.bug_flags.join(",") || "none"} | ${result.pass ? "PASS" : "FAIL"} | ${result.why} |`),
  "",
].join("\n");
mkdirSync(config.paths.runs, { recursive: true });
writeFileSync(join(config.paths.runs, "score-week1.md"), table);
console.log(table);

if (opts.gate) {
  const failed = gate({
    found: found.size, expected: expected.size, wrongTests: sum((r) => r.result.falseAlarms),
    unfinished: rows.filter((r) => r.outcome !== "success").map((r) => r.c.id),
  });
  if (failed.length) {
    console.error(`Gate failed: ${failed.join("; ")}`);
    process.exit(1);
  }
  console.log("Gate passed");
}
