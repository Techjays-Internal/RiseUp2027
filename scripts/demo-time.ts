// npm run demo:time
// Runs `npm run demo:week1` twice. Fails if either run fails, takes 6 minutes or more,
// or leaves no report.md with at least one proven bug. Writes loop/evidence/W4/times.md.
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { basename, dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

export const LIMIT_MS = 6 * 60_000;
const OUT = "loop/evidence/W4/times.md";

export type Run = { n: number; code: number | null; ms: number; dir: string | null; timedOut: boolean };
export type Verdict = { ok: true; proven: number } | { ok: false; reason: string };

/** The run folder from hunt's output: `run: '/abs/runs/<id>'` (success) or `run: /abs/runs/<id>` (failure). */
export function runDir(output: string): string | null {
  const m = [...output.matchAll(/\brun: '?([^'\s,]+)'?/g)].pop();
  return m ? m[1]! : null;
}

/** Proven bugs are the `## ` headings of report.md; "None." means zero. */
export const provenCount = (report: string): number => report.split("\n").filter((l) => l.startsWith("## ")).length;

export function judgeRun(run: Run, readReport: (dir: string) => string | null): Verdict {
  if (run.timedOut || run.ms >= LIMIT_MS) return { ok: false, reason: `took ${fmt(run.ms)}, limit is ${fmt(LIMIT_MS)}` };
  if (run.code !== 0) return { ok: false, reason: `exited with code ${run.code}` };
  if (!run.dir) return { ok: false, reason: "no run folder in the output" };
  const report = readReport(run.dir);
  if (report === null) return { ok: false, reason: "no report.md in the run folder" };
  const proven = provenCount(report);
  return proven > 0 ? { ok: true, proven } : { ok: false, reason: "report.md has no proven bug" };
}

export const fmt = (ms: number) => `${Math.floor(ms / 60_000)}m ${String(Math.round((ms % 60_000) / 1000)).padStart(2, "0")}s`;

export function timesMd(rows: { run: Run; verdict: Verdict }[], commit: string, when: string): string {
  const pass = rows.length === 2 && rows.every((r) => r.verdict.ok);
  return [
    "# demo:week1 timed twice", "",
    `Written by \`npm run demo:time\` at ${when}, commit ${commit}. Limit: under ${fmt(LIMIT_MS)} per run.`, "",
    "| Run | Run id | Time | Exit | Proven bugs | Result |", "| --- | --- | --- | --- | --- | --- |",
    ...rows.map(({ run, verdict }) =>
      `| ${run.n} | ${run.dir ? `\`${basename(run.dir)}\`` : "none"} | ${fmt(run.ms)} (${run.ms} ms) | ${run.code ?? "killed"} | ${verdict.ok ? verdict.proven : "-"} | ${verdict.ok ? "pass" : `FAIL: ${verdict.reason}`} |`),
    "", `Overall: **${pass ? "PASS" : "FAIL"}**`, "",
  ].join("\n");
}

function runOnce(n: number): Promise<Run> {
  return new Promise((done) => {
    const started = Date.now();
    let output = "";
    let timedOut = false;
    const child = spawn("npm", ["run", "demo:week1"], { stdio: ["ignore", "pipe", "pipe"], detached: true });
    const tee = (to: NodeJS.WriteStream) => (b: Buffer) => { output += b; to.write(b); };
    child.stdout.on("data", tee(process.stdout));
    child.stderr.on("data", tee(process.stderr));
    // stop at the limit: a slower run has already failed, and the model quota is shared
    const timer = setTimeout(() => {
      timedOut = true;
      try { process.kill(-child.pid!, "SIGTERM"); } catch {}
    }, LIMIT_MS);
    child.on("close", (code) => {
      clearTimeout(timer);
      done({ n, code, ms: Date.now() - started, dir: runDir(output), timedOut });
    });
  });
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const { execFileSync } = await import("node:child_process");
  const commit = execFileSync("git", ["rev-parse", "--short", "HEAD"], { encoding: "utf8" }).trim();
  const read = (dir: string) => (existsSync(join(dir, "report.md")) ? readFileSync(join(dir, "report.md"), "utf8") : null);
  const rows: { run: Run; verdict: Verdict }[] = [];
  for (const n of [1, 2]) {
    console.log(`\n=== demo:week1, run ${n} of 2 ===`);
    const run = await runOnce(n);
    const verdict = judgeRun(run, read);
    rows.push({ run, verdict });
    console.log(`run ${n}: ${fmt(run.ms)}, ${verdict.ok ? `pass, ${verdict.proven} proven` : `FAIL: ${verdict.reason}`}`);
    if (!verdict.ok) break; // the second run cannot rescue the first
  }
  mkdirSync(dirname(OUT), { recursive: true });
  writeFileSync(OUT, timesMd(rows, commit, new Date().toISOString()));
  const pass = rows.length === 2 && rows.every((r) => r.verdict.ok);
  console.log(`\ndemo:time ${pass ? "PASSED" : "FAILED"}; wrote ${OUT}`);
  // keep hunt's model-error code so a usage limit is not read as a broken demo
  process.exit(pass ? 0 : rows.some((r) => r.run.code === 3) ? 3 : 1);
}
