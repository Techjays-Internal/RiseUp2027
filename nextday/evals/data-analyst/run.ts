import { readFileSync } from "node:fs";
import { mkdir, writeFile } from "node:fs/promises";
import { join, resolve } from "node:path";
import { runSubagent } from "@agents/shared/delegate";
import { RunTrace } from "@agents/shared/run-trace";
import { buildDataAnalyst } from "@analyst/agent";
import { AnalystContext, type AnalystFile } from "@analyst/context";
import { BREW_AND_BEAN } from "@evals/marketing/cases";
import { llmEnv } from "@server/config/env";
import { runPython } from "@server/integrations/sandbox/docker";
import { forecastRange } from "@server/services/forecast.service";
import { normaliseSales } from "@server/utils/sales-table";
import { type AnalystCase, CASES, DEFAULT_TODAY, type Truth } from "./cases";
import { type CaseRun, type Check, evaluate } from "./evaluators";

const ROOT = resolve(import.meta.dirname, "..", "..");
const SALES = join(ROOT, "sample_data", "sales");

const args = process.argv.slice(2);
const only = args
    .find((a) => a.startsWith("--case="))
    ?.slice("--case=".length)
    .split(",");
const cases = only ? CASES.filter((c) => only.includes(c.id)) : CASES;

const PROFILE = `\nBusiness profile: ${JSON.stringify({
    owner_name: BREW_AND_BEAN.owner_name,
    business_name: BREW_AND_BEAN.business_name,
    business_type: BREW_AND_BEAN.business_type,
    city: BREW_AND_BEAN.city,
})}\n`;

function load(name: string): AnalystFile {
    return {
        id: name,
        name,
        frame: normaliseSales(name, readFileSync(join(SALES, name), "utf8"))
            .frame,
    };
}

async function runCase(c: AnalystCase, tag: string) {
    const files = c.files.map(load);
    const today = c.today ?? DEFAULT_TODAY;
    const truth: Truth = {
        frames: Object.fromEntries(files.map((f) => [f.name, f.frame])),
        today,
    };
    const forecasts: CaseRun["forecasts"] = [];
    let charts = 0;
    const ctx = new AnalystContext(files, {
        forecast: async (frame, items, start, end) => {
            const result = await forecastRange(frame, items, start, end);
            forecasts.push({ start, end, result });
            return result;
        },
        runPython,
        saveChart: async () => `chart_${++charts}`,
        today: () => today,
        recordForecast: async () => undefined,
        accuracy: async () => ({
            compared_days: 0,
            pending: 0,
            overall: null,
            items: [],
            recent: [],
        }),
    });
    const trace = new RunTrace(`eval-data-analyst-${c.id}`);
    const run: CaseRun = {
        finished: false,
        report: "",
        tools: [],
        charts: 0,
        forecasts,
    };
    const started = Date.now();
    try {
        run.report = (
            await runSubagent(buildDataAnalyst(ctx, PROFILE, trace), c.question)
        ).report;
        run.finished = true;
    } catch (error) {
        run.error = (error as Error).message;
    }
    run.charts = charts;
    run.tools = trace.steps.flatMap((s) =>
        s.kind === "tool_call" ? [{ tool: s.tool, input: s.input }] : [],
    );
    await trace.writeJsonl(
        join(ROOT, "traces", "data-analyst", `eval-${tag}-${c.id}.jsonl`),
    );
    const checks: Check[] = evaluate(c, truth, run);
    return {
        id: c.id,
        hard: Boolean(c.hard),
        pass: checks.every((k) => k.pass),
        checks,
        seconds: Math.round((Date.now() - started) / 100) / 10,
        usage: trace.totals(),
        tools: run.tools.map((t) => t.tool),
        forecastModels: [...new Set(forecasts.map((f) => f.result.model))],
        report: run.report,
    };
}

async function main() {
    if (args.includes("--list")) {
        for (const c of CASES) {
            console.log(
                `${c.id.padEnd(24)} ${c.hard ? "hard " : "     "}${c.description}`,
            );
        }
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
        `Data analyst eval · ${cases.length} case(s) · model "${llmEnv().OPENAI_MODEL}"\n`,
    );
    const results = [];
    for (const c of cases) {
        const r = await runCase(c, tag);
        console.log(
            `${r.pass ? "PASS" : "FAIL"}  ${r.id}${r.hard ? " (hard)" : ""}  ${r.seconds}s  ${r.usage.modelCalls} model calls  tools: ${[...new Set(r.tools)].join(", ") || "none"}`,
        );
        for (const k of r.checks.filter((k) => !k.pass)) {
            console.log(
                `        x ${k.name}${k.detail ? `: ${k.detail}` : ""}`,
            );
        }
        results.push(r);
    }
    const passed = results.filter((r) => r.pass).length;
    const tokens = results.reduce(
        (n, r) => n + r.usage.inputTokens + r.usage.outputTokens,
        0,
    );
    console.log(
        `\n${passed}/${results.length} cases passed · ${tokens} tokens`,
    );
    const dir = join(ROOT, "evals", "data-analyst", "results");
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
    console.log(`Results: evals/data-analyst/results/${tag}.json`);
    if (passed < results.length) process.exitCode = 1;
}

await main();
