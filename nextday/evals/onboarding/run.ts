import { runOnboardingTurn } from "@agents/onboarding/agent";
import { editGreeting, GREETING } from "@agents/onboarding/prompts";
import { createMemoryStores } from "@evals/lib/memory-stores";
import {
    createExperiment,
    phoenixEnabled,
    recordEvaluation,
    recordRun,
    syncDataset,
} from "@evals/lib/phoenix";
import { registerEvalTracing } from "@evals/lib/tracing";
import { env } from "@server/config/env";
import type { MessageData } from "@strands-agents/sdk";
import { CASES, type OnboardingCase } from "./cases";
import { type CaseOutput, evaluate, type Score } from "./evaluators";

const DATASET = "onboarding-agent";

const args = process.argv.slice(2);
const onlyCase = args
    .find((a) => a.startsWith("--case="))
    ?.slice("--case=".length);
const upload = !args.includes("--local") && phoenixEnabled();
const cases = onlyCase ? CASES.filter((c) => c.id === onlyCase) : CASES;
if (!cases.length) {
    console.error(
        `No case "${onlyCase}". Cases: ${CASES.map((c) => c.id).join(", ")}`,
    );
    process.exit(2);
}

async function runCase(c: OnboardingCase, runTag: string): Promise<CaseOutput> {
    const { stores, snapshot } = createMemoryStores(c.seedProfile);
    const greeting = c.seedProfile?.owner_name
        ? editGreeting(c.seedProfile.owner_name.split(" ")[0])
        : GREETING;
    let history: MessageData[] = [
        { role: "assistant", content: [{ text: greeting }] },
    ];
    const transcript: CaseOutput["transcript"] = [
        { role: "assistant", content: greeting },
    ];
    const toolsUsed = new Set<string>();
    let completed = false;

    for (const text of c.turns) {
        transcript.push({ role: "user", content: text });
        const turn = await runOnboardingTurn({
            userId: "eval-user",
            sessionId: `eval-${c.id}-${runTag}`,
            history,
            text,
            stores,
            ownTrace: false,
        });
        history = turn.agentMessages;
        transcript.push({ role: "assistant", content: turn.reply });
        for (const t of turn.toolsUsed) toolsUsed.add(t);
        completed ||= turn.completed;
    }

    const { profile, memories } = snapshot();
    return {
        transcript,
        profile,
        memories: memories.map(({ content, category }) => ({
            content,
            category,
        })),
        toolsUsed: [...toolsUsed],
        completed,
    };
}

const pct = (n: number) => `${Math.round(n * 100)}%`.padStart(4);

async function main() {
    const model = env().OPENAI_MODEL;
    const runTag = new Date().toISOString().replace(/[:.]/g, "-");
    console.log(
        `Onboarding eval · ${cases.length} case(s) · model "${model}"${upload ? " · uploading to Phoenix" : ""}\n`,
    );

    let experiment: Awaited<ReturnType<typeof createExperiment>> | undefined;
    let exampleIds = new Map<string, string>();
    if (upload) {
        const dataset = await syncDataset(
            DATASET,
            "Scripted conversations for the onboarding agent (synthetic businesses).",
            CASES.map((c) => ({
                id: c.id,
                input: {
                    case_id: c.id,
                    description: c.description,
                    turns: c.turns,
                    seed_profile: c.seedProfile ?? null,
                },
                output: c.expect,
            })),
        );
        exampleIds = dataset.exampleIds;
        experiment = await createExperiment(
            dataset.datasetId,
            dataset.versionId,
            `onboarding · ${model} · ${runTag}`,
            {
                model,
                cases: cases.map((c) => c.id),
            },
        );
    }
    const tracing = registerEvalTracing(experiment?.project_name ?? null);

    const rows: { c: OnboardingCase; scores: Score[]; error?: string }[] = [];
    for (const c of cases) {
        const start = new Date();
        await tracing.tracer.startActiveSpan(`eval ${c.id}`, async (span) => {
            span.setAttributes({
                "openinference.span.kind": "CHAIN",
                "input.value": c.turns.join("\n"),
                "session.id": `eval-${c.id}-${runTag}`,
            });
            let scores: Score[] = [];
            let output: CaseOutput | undefined;
            let error: string | undefined;
            try {
                output = await runCase(c, runTag);
                span.setAttribute(
                    "output.value",
                    JSON.stringify({
                        profile: output.profile,
                        completed: output.completed,
                    }),
                );
                scores = await evaluate(c, output);
            } catch (e) {
                error = e instanceof Error ? e.message : String(e);
                span.recordException(e as Error);
            } finally {
                span.end();
            }
            rows.push({ c, scores, error });

            const passed = !error && scores.every((s) => s.passed);
            console.log(`${passed ? "✔" : "✘"} ${c.id}`);
            if (error) console.log(`    error: ${error}`);
            for (const s of scores) {
                console.log(
                    `    ${s.passed ? " " : "!"} ${s.name.padEnd(19)} ${pct(s.score)}  ${s.explanation}`,
                );
            }

            const exampleId = exampleIds.get(c.id);
            if (experiment && exampleId) {
                const runId = await recordRun(experiment.id, {
                    exampleId,
                    output: output ?? null,
                    start,
                    end: new Date(),
                    traceId: span.spanContext().traceId,
                    error,
                });
                for (const s of scores) {
                    await recordEvaluation(runId, {
                        name: s.name,
                        kind: s.kind,
                        score: s.score,
                        label: s.passed ? "pass" : "fail",
                        explanation: s.explanation,
                        at: start,
                    });
                }
            }
        });
    }
    await tracing.shutdown();

    const all = rows.flatMap((r) => r.scores);
    const names = [...new Set(all.map((s) => s.name))];
    console.log("\nSummary");
    for (const name of names) {
        const s = all.filter((x) => x.name === name);
        const mean = s.reduce((sum, x) => sum + x.score, 0) / s.length;
        console.log(
            `  ${name.padEnd(19)} ${pct(mean)}  (${s.filter((x) => x.passed).length}/${s.length} cases pass)`,
        );
    }
    const failed = rows.filter(
        (r) => r.error || r.scores.some((s) => !s.passed),
    );
    console.log(
        `\n${rows.length - failed.length}/${rows.length} cases passed every check.`,
    );
    if (experiment) {
        const base = env().PHOENIX_COLLECTOR_ENDPOINT?.replace(/\/$/, "");
        console.log(`Phoenix: ${base} → Datasets & Experiments → "${DATASET}"`);
    }
    process.exitCode = failed.length ? 1 : 0;
}

main().catch((error) => {
    console.error(error);
    process.exitCode = 2;
});
