import { readdir, readFile, writeFile } from "node:fs/promises";
import { join, resolve } from "node:path";
import { DEFAULT_COMPACTION } from "@agents/shared/context-window";
import { RUN_LIMITS, stableJson } from "@agents/shared/guardrails/run-limits";
import { scanToolOutput } from "@agents/shared/guardrails/tool-output";
import { costUsd, PRICES_AS_OF, priceFor } from "@agents/shared/pricing";
import { FAILURE_CATEGORIES, type FailureCategory } from "./categories";
import { CASES as DATA_CASES } from "./data-analyst/cases";
import { CASES as GUARD_CASES } from "./guardrails/cases";
import { CASES as MARKETING_CASES } from "./marketing/cases";
import { CASES as PROCUREMENT_CASES } from "./procurement/cases";

const ROOT = resolve(import.meta.dirname, "..");
const OUT = join(ROOT, "docs", "EVAL-REPORT.md");
const price = priceFor("claude");

interface SavedCase {
    id: string;
    pass: boolean;
    seconds?: number;
    usage?: { inputTokens: number; outputTokens: number; modelCalls: number };
}
interface Saved {
    ran_at: string;
    passed: number;
    total: number;
    results: SavedCase[];
}

const readJson = async <T>(path: string): Promise<T | null> =>
    JSON.parse(await readFile(path, "utf8").catch(() => "null")) as T | null;

const listDir = (path: string) => readdir(path).catch(() => [] as string[]);

const money = (n: number) => `$${n.toFixed(2)}`;
const avg = (xs: number[]) =>
    xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : 0;

function categoryTable(
    suites: {
        name: string;
        cases: { id: string; category: FailureCategory }[];
        saved: Saved | null;
    }[],
) {
    const rows = (Object.keys(FAILURE_CATEGORIES) as FailureCategory[]).map(
        (category) => {
            const cells = suites.map(({ cases, saved }) => {
                const ids = cases
                    .filter((c) => c.category === category)
                    .map((c) => c.id);
                if (!ids.length) return "–";
                const notRun = `${ids.length} case(s), not run yet`;
                if (!saved) return notRun;
                const ran = saved.results.filter((r) => ids.includes(r.id));
                const passed = ran.filter((r) => r.pass).length;
                const missing = ids.length - ran.length;
                if (!ran.length) return notRun;
                return `${passed}/${ran.length}${missing ? ` (+${missing} not run)` : ""}`;
            });
            return `| ${category} | ${cells.join(" | ")} |`;
        },
    );
    return [
        `| Category | ${suites.map((s) => s.name).join(" | ")} |`,
        `| --- | ${suites.map(() => "---").join(" | ")} |`,
        ...rows,
    ].join("\n");
}

function runCostTable(name: string, saved: Saved) {
    const ran = saved.results.filter((r) => r.usage && r.usage.modelCalls > 0);
    const cost = ran.map((r) =>
        costUsd(price, r.usage?.inputTokens, r.usage?.outputTokens),
    );
    const seconds = ran.map((r) => r.seconds ?? 0);
    const tokens = ran.map(
        (r) => (r.usage?.inputTokens ?? 0) + (r.usage?.outputTokens ?? 0),
    );
    return `| ${name} | ${saved.passed}/${saved.total} | ${ran.length} | ${avg(seconds).toFixed(1)} s | ${Math.max(...seconds).toFixed(1)} s | ${Math.round(avg(tokens)).toLocaleString("en-US")} | ${money(avg(cost))} | ${money(Math.max(...cost))} | ${money(cost.reduce((a, b) => a + b, 0))} |`;
}

interface TraceLine {
    kind: string;
    agent?: string;
    tool?: string;
    input?: string;
    status?: string;
    result?: string;
    inputTokens?: number;
    outputTokens?: number;
    latencyMs?: number;
}

async function traceReplay() {
    const dir = join(ROOT, "traces", "procurement");
    const files = (await listDir(dir)).filter((f) => f.endsWith(".jsonl"));
    const stats = {
        runs: files.length,
        modelCalls: 0,
        toolCalls: 0,
        toolErrors: 0,
        maxCallInput: 0,
        callsOverCompaction: 0,
        maxRunTokens: 0,
        maxRunCost: 0,
        runsOverTokenCap: 0,
        runsOverCostCap: 0,
        injectionFlags: 0,
        maxIdentical: 0,
        messageLimitHits: 0,
    };
    for (const file of files) {
        const lines = (await readFile(join(dir, file), "utf8"))
            .split("\n")
            .filter(Boolean)
            .map((l) => JSON.parse(l) as TraceLine);
        let input = 0;
        let output = 0;
        const identical = new Map<string, number>();
        for (const step of lines) {
            if (step.kind === "model_call") {
                stats.modelCalls += 1;
                input += step.inputTokens ?? 0;
                output += step.outputTokens ?? 0;
                stats.maxCallInput = Math.max(
                    stats.maxCallInput,
                    step.inputTokens ?? 0,
                );
                if ((step.inputTokens ?? 0) > DEFAULT_COMPACTION.maxTokens)
                    stats.callsOverCompaction += 1;
            }
            if (step.kind === "tool_call" && step.tool !== "skills") {
                stats.toolCalls += 1;
                if (step.status === "error") stats.toolErrors += 1;
                if (/Message limit reached/i.test(step.result ?? ""))
                    stats.messageLimitHits += 1;
                if (scanToolOutput(step.result ?? "").found.length)
                    stats.injectionFlags += 1;
                let parsed: unknown = step.input;
                try {
                    parsed = JSON.parse(step.input ?? "{}");
                } catch {}
                const key = `${step.agent}|${step.tool}|${stableJson(parsed)}`;
                const count = (identical.get(key) ?? 0) + 1;
                identical.set(key, count);
                stats.maxIdentical = Math.max(stats.maxIdentical, count);
            }
        }
        const run = input + output;
        const cost = costUsd(price, input, output);
        stats.maxRunTokens = Math.max(stats.maxRunTokens, run);
        stats.maxRunCost = Math.max(stats.maxRunCost, cost);
        if (run >= RUN_LIMITS.procurement.maxTokens)
            stats.runsOverTokenCap += 1;
        if (cost >= RUN_LIMITS.procurement.maxCostUsd)
            stats.runsOverCostCap += 1;
    }
    return stats;
}

async function main() {
    const results = (suite: string, file = "latest.json") =>
        readJson<Saved>(join(ROOT, "evals", suite, "results", file));
    const procurementRuns = (
        await listDir(join(ROOT, "evals", "procurement", "results"))
    )
        .filter((f) => /^\d{4}-.*\.json$/.test(f))
        .sort();
    const [procurement, guardrails, marketing, analyst] = await Promise.all([
        results("procurement"),
        results("guardrails"),
        results("marketing"),
        results("data-analyst"),
    ]);
    const replay = await traceReplay();
    const limits = RUN_LIMITS.procurement;

    const sections = [
        "# Eval report",
        "",
        `Generated by \`npm run eval:report\` from the saved results in \`evals/*/results/\` and the recorded traces in \`traces/procurement/\`. No model calls. Costs are estimates at Claude Opus 5.5 list prices ($${price.inputPerMTok} input / $${price.outputPerMTok} output per million tokens, as of ${PRICES_AS_OF}); SubAPI reports the model only as \`claude\`, so this is an upper estimate.`,
        "",
        "## Results per failure category",
        "",
        "Latest saved run of each golden set. Category definitions are in `evals/categories.ts` and `docs/FAILURES.md`.",
        "",
        categoryTable([
            {
                name: "Procurement",
                cases: PROCUREMENT_CASES,
                saved: procurement,
            },
            { name: "Guardrails", cases: GUARD_CASES, saved: guardrails },
            { name: "Marketing", cases: MARKETING_CASES, saved: marketing },
            { name: "Data analyst", cases: DATA_CASES, saved: analyst },
        ]),
        "",
        "## Cost and latency per run (procurement golden set)",
        "",
        "One row per saved run; averages are per case that called the model.",
        "",
        "| Run | Passed | Cases with model calls | Avg latency | Max latency | Avg tokens | Avg cost | Max cost | Run total |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ];
    for (const file of procurementRuns) {
        const saved = await results("procurement", file);
        if (saved)
            sections.push(runCostTable(file.replace(".json", ""), saved));
    }
    sections.push(
        "",
        "## Guards replayed on recorded traces",
        "",
        `Every recorded procurement trace (${replay.runs} runs: the CLI run, app runs and both golden-set runs) replayed through the Week 2 guards, to measure what they would change.`,
        "",
        "| Measure | Value | Guard and limit |",
        "| --- | --- | --- |",
        `| Model calls / tool calls | ${replay.modelCalls} / ${replay.toolCalls} | |`,
        `| Tool calls that returned an error | ${replay.toolErrors} | retry and error results |`,
        `| Largest run | ${replay.maxRunTokens.toLocaleString("en-US")} tokens, ${money(replay.maxRunCost)} | run cap ${limits.maxTokens.toLocaleString("en-US")} tokens / ${money(limits.maxCostUsd)}: ${replay.runsOverTokenCap + replay.runsOverCostCap} run(s) would have been stopped |`,
        `| Largest single model call | ${replay.maxCallInput.toLocaleString("en-US")} input tokens | compaction above ~${DEFAULT_COMPACTION.maxTokens.toLocaleString("en-US")}: fires on ${replay.callsOverCompaction} call(s) |`,
        `| Tool results the injection scan flags | ${replay.injectionFlags} of ${replay.toolCalls} | tool-output guard: false positives on real data |`,
        `| Most identical calls under one trace label | ${replay.maxIdentical} | repeat limit ${limits.repeatLimit} per agent; older traces share one label across 3 sellers, so 3 = once per seller |`,
        `| Buyer message-limit hits | ${replay.messageLimitHits} | 3 messages per seller |`,
        "",
    );
    await writeFile(OUT, `${sections.join("\n")}\n`);
    console.log(sections.join("\n"));
    console.log(`\nWritten to docs/EVAL-REPORT.md`);
}

await main();
