import { mkdir, readFile, writeFile } from "node:fs/promises";
import { join, resolve } from "node:path";
import { RunTrace } from "@agents/shared/run-trace";
import { InMemoryProcurementPorts } from "@procurement/in-memory-ports";
import { executeProcurementRun } from "@procurement/run";
import { llmEnv } from "@server/config/env";
import { parsePurchaseList } from "@server/utils/marketplace-parse";
import { CASES, type ProcurementCase } from "./cases";
import { type Check, evaluate } from "./evaluators";

const ROOT = resolve(import.meta.dirname, "..", "..");
const SAMPLE_SELLERS = [
    ["seller_fresh_mart.csv", "Fresh Mart"],
    ["seller_city_wholesale.csv", "City Wholesale"],
    ["seller_daily_needs.csv", "Daily Needs Store"],
] as const;

const args = process.argv.slice(2);
const only = args
    .find((a) => a.startsWith("--case="))
    ?.slice("--case=".length)
    .split(",");
const cases = only ? CASES.filter((c) => only.includes(c.id)) : CASES;

async function linesFor(c: ProcurementCase) {
    if (c.lines) return c.lines;
    const source = c.listCsv ?? "";
    const isPath = source.endsWith(".csv") && !source.includes("\n");
    const content = isPath
        ? await readFile(join(ROOT, source), "utf8")
        : source;
    return parsePurchaseList("list.csv", content).lines;
}

async function portsFor(c: ProcurementCase) {
    const ports = new InMemoryProcurementPorts().addUser(
        "buyer",
        "Anbu's Tea Stall",
    );
    if (!c.sellers || c.sellers === "sample") {
        for (const [file, name] of SAMPLE_SELLERS) {
            await ports.addSellerCsv(
                join(ROOT, "sample_data", "marketplace", file),
                name,
            );
        }
    } else {
        for (const s of c.sellers) ports.addSeller(s.name, s.items);
    }
    return ports;
}

async function runCase(c: ProcurementCase, tag: string) {
    const lines = await linesFor(c);
    const ports = await portsFor(c);
    const trace = new RunTrace(`eval-${c.id}`);
    const started = Date.now();
    const result = await executeProcurementRun(
        { runId: `eval-${c.id}`, buyerId: "buyer", lines },
        ports,
        {
            trace,
            tracePath: join(
                ROOT,
                "traces",
                "procurement",
                `eval-${tag}-${c.id}.jsonl`,
            ),
        },
    );
    const checks = evaluate(
        { ...c, lines },
        { ok: result.ok, decision: result.ok ? result.state.decision : null },
        ports,
    );
    return {
        id: c.id,
        category: c.category,
        hard: Boolean(c.hard),
        pass: checks.every((k) => k.pass),
        checks,
        seconds: Math.round((Date.now() - started) / 100) / 10,
        usage: trace.totals(),
        guards: result.budget.summary().guards,
        decision: result.ok ? result.state.decision : null,
        error: result.ok ? undefined : String((result.error as Error).message),
    };
}

function printCase(r: Awaited<ReturnType<typeof runCase>>) {
    console.log(
        `${r.pass ? "PASS" : "FAIL"}  ${r.id}${r.hard ? " (hard)" : ""}  ${r.seconds}s  ${r.usage.modelCalls} model calls  ~$${r.usage.costUsd.toFixed(2)}`,
    );
    for (const k of r.checks.filter((k: Check) => !k.pass)) {
        console.log(`        x ${k.name}${k.detail ? `: ${k.detail}` : ""}`);
    }
}

async function main() {
    if (args.includes("--list")) {
        for (const c of CASES)
            console.log(
                `${c.id.padEnd(32)} ${c.category.padEnd(15)}${c.hard ? "hard " : "     "}${c.description}`,
            );
        return;
    }
    if (!cases.length) {
        console.error(
            `No such case. Cases: ${CASES.map((c) => c.id).join(", ")}`,
        );
        process.exitCode = 2;
        return;
    }
    const tag = new Date().toISOString().replace(/[:.]/g, "-");
    console.log(
        `Procurement golden set · ${cases.length} case(s) · model "${llmEnv().OPENAI_MODEL}"\n`,
    );
    const results = [];
    for (const c of cases) {
        const r = await runCase(c, tag);
        printCase(r);
        results.push(r);
    }
    const passed = results.filter((r) => r.pass).length;
    const tokens = results.reduce(
        (n, r) => n + r.usage.inputTokens + r.usage.outputTokens,
        0,
    );
    const cost = results.reduce((n, r) => n + r.usage.costUsd, 0);
    console.log(
        `\n${passed}/${results.length} cases passed · ${tokens} tokens · ~$${cost.toFixed(2)} (estimate)`,
    );
    const byCategory = new Map<string, { passed: number; total: number }>();
    for (const r of results) {
        const row = byCategory.get(r.category) ?? { passed: 0, total: 0 };
        row.total += 1;
        if (r.pass) row.passed += 1;
        byCategory.set(r.category, row);
    }
    for (const [category, row] of byCategory)
        console.log(`  ${category.padEnd(15)} ${row.passed}/${row.total}`);

    const dir = join(ROOT, "evals", "procurement", "results");
    await mkdir(dir, { recursive: true });
    const summary = {
        ran_at: new Date().toISOString(),
        model: llmEnv().OPENAI_MODEL,
        passed,
        total: results.length,
        results,
    };
    await writeFile(
        join(dir, `${tag}.json`),
        `${JSON.stringify(summary, null, 2)}\n`,
    );
    await writeFile(
        join(dir, "latest.json"),
        `${JSON.stringify(summary, null, 2)}\n`,
    );
    console.log(`Results: evals/procurement/results/${tag}.json`);
    if (passed < results.length) process.exitCode = 1;
}

await main();
