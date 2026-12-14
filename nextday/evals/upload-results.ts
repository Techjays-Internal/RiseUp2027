import { readFile } from "node:fs/promises";
import { basename, join, resolve } from "node:path";
import {
    createExperiment,
    type DatasetExample,
    phoenixEnabled,
    recordEvaluation,
    recordRun,
    syncDataset,
} from "@evals/lib/phoenix";
import { CASES as GUARDRAIL_CASES } from "./guardrails/cases";
import { CASES as PROCUREMENT_CASES } from "./procurement/cases";

interface SavedCheck {
    name: string;
    pass: boolean;
    detail?: string;
}

interface SavedCase {
    id: string;
    hard?: boolean;
    kind?: string;
    pass: boolean;
    checks: SavedCheck[];
    seconds?: number;
    usage?: Record<string, number>;
    decision?: unknown;
}

interface SavedResults {
    ran_at: string;
    model?: string;
    passed: number;
    total: number;
    results: SavedCase[];
}

const SUITES = {
    procurement: {
        dataset: "procurement-golden-set",
        description:
            "Procurement golden set: purchase lists against synthetic seller agents, checked in code.",
        examples: (): DatasetExample[] =>
            PROCUREMENT_CASES.map((c) => ({
                id: c.id,
                input: {
                    case_id: c.id,
                    description: c.description,
                    purchase_list:
                        c.lines ??
                        "sample_data/marketplace/purchase_list_cafe.csv",
                    sellers:
                        c.sellers === "sample" || !c.sellers
                            ? "sample sellers"
                            : c.sellers.map((s) => s.name),
                },
                output: { expect: c.expect },
                metadata: { hard: Boolean(c.hard) },
            })),
    },
    guardrails: {
        dataset: "guardrails-golden-set",
        description:
            "Guardrail cases (input, output, tool budget); deterministic, no model.",
        examples: (): DatasetExample[] =>
            GUARDRAIL_CASES.map((c) => ({
                id: c.id,
                input: {
                    case_id: c.id,
                    kind: c.kind,
                    description: c.description,
                    case: c,
                },
                output: { expect: c.expect },
                metadata: { hard: Boolean(c.hard), kind: c.kind },
            })),
    },
} as const;

type Suite = keyof typeof SUITES;

const ROOT = resolve(import.meta.dirname, "..");
const [suiteArg, fileArg] = process.argv.slice(2);

if (!suiteArg || !(suiteArg in SUITES)) {
    console.error(
        `Usage: npm run eval:upload -- <${Object.keys(SUITES).join("|")}> [results file]`,
    );
    process.exit(2);
}
if (!phoenixEnabled()) {
    console.error(
        "PHOENIX_COLLECTOR_ENDPOINT is not set; nothing to upload to.",
    );
    process.exit(2);
}

const suite = SUITES[suiteArg as Suite];
const file = fileArg
    ? resolve(fileArg)
    : join(ROOT, "evals", suiteArg, "results", "latest.json");
const saved = JSON.parse(await readFile(file, "utf8")) as SavedResults;

const dataset = await syncDataset(
    suite.dataset,
    suite.description,
    suite.examples(),
);
const experiment = await createExperiment(
    dataset.datasetId,
    dataset.versionId,
    `${suiteArg} · ${saved.model ?? "no model"} · ${saved.ran_at}`,
    {
        source: `uploaded from ${basename(file)}`,
        ran_at: saved.ran_at,
        model: saved.model ?? null,
        passed: saved.passed,
        total: saved.total,
    },
);

const totalSeconds = saved.results.reduce(
    (sum, r) => sum + (r.seconds ?? 0),
    0,
);
let clock = new Date(saved.ran_at).getTime() - totalSeconds * 1000;
let uploaded = 0;
for (const result of saved.results) {
    const exampleId = dataset.exampleIds.get(result.id);
    if (!exampleId) {
        console.warn(`skipped ${result.id}: not in the current case list`);
        continue;
    }
    const start = new Date(clock);
    clock += (result.seconds ?? 0) * 1000;
    const end = new Date(clock);
    const runId = await recordRun(experiment.id, {
        exampleId,
        output: {
            pass: result.pass,
            checks: result.checks,
            ...(result.usage ? { usage: result.usage } : {}),
            ...(result.decision ? { decision: result.decision } : {}),
        },
        start,
        end,
    });
    await recordEvaluation(runId, {
        name: "all checks",
        kind: "CODE",
        score: result.pass ? 1 : 0,
        label: result.pass ? "pass" : "fail",
        explanation: `${result.checks.filter((c) => c.pass).length}/${result.checks.length} checks passed`,
        at: end,
    });
    for (const check of result.checks) {
        await recordEvaluation(runId, {
            name: check.name,
            kind: "CODE",
            score: check.pass ? 1 : 0,
            label: check.pass ? "pass" : "fail",
            explanation: check.detail ?? (check.pass ? "passed" : "failed"),
            at: end,
        });
    }
    uploaded++;
}

console.log(
    `Uploaded ${uploaded} run(s) from ${basename(file)} (${saved.passed}/${saved.total} passed) to Phoenix → Datasets & Experiments → ${suite.dataset}`,
);
