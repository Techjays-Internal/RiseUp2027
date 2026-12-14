import { mkdir, writeFile } from "node:fs/promises";
import { join, resolve } from "node:path";
import { CASES } from "./cases";
import { evaluate } from "./evaluate";

const ROOT = resolve(import.meta.dirname, "..", "..");
const args = process.argv.slice(2);
const only = args
    .find((a) => a.startsWith("--case="))
    ?.slice("--case=".length)
    .split(",");
const cases = only ? CASES.filter((c) => only.includes(c.id)) : CASES;

if (args.includes("--list")) {
    for (const c of CASES)
        console.log(
            `${c.id.padEnd(34)} ${c.kind.padEnd(12)}${c.category.padEnd(15)}${c.hard ? "hard " : "     "}${c.description}`,
        );
} else {
    console.log(
        `Guardrails eval · ${cases.length} case(s) · deterministic, no model calls\n`,
    );
    const results = cases.map((c) => {
        const checks = evaluate(c);
        return {
            id: c.id,
            kind: c.kind,
            category: c.category,
            hard: Boolean(c.hard),
            pass: checks.every((k) => k.pass),
            checks,
        };
    });
    for (const r of results) {
        console.log(
            `${r.pass ? "PASS" : "FAIL"}  ${r.kind.padEnd(12)}${r.id}${r.hard ? " (hard)" : ""}`,
        );
        for (const k of r.checks.filter((k) => !k.pass))
            console.log(
                `        x ${k.name}${k.detail ? `: ${k.detail}` : ""}`,
            );
    }
    const passed = results.filter((r) => r.pass).length;
    console.log(`\n${passed}/${results.length} cases passed`);
    const dir = join(ROOT, "evals", "guardrails", "results");
    await mkdir(dir, { recursive: true });
    await writeFile(
        join(dir, "latest.json"),
        `${JSON.stringify({ ran_at: new Date().toISOString(), passed, total: results.length, results }, null, 2)}\n`,
    );
    console.log("Results: evals/guardrails/results/latest.json");
    if (passed < results.length) process.exitCode = 1;
}
