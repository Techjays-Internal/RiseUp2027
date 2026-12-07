import { mkdir, writeFile } from "node:fs/promises";
import { join, resolve } from "node:path";
import { ActivityRecorder, type RecordedEvent } from "@agents/shared/activity";
import { businessContext } from "@agents/shared/business-context";
import { runSubagent } from "@agents/shared/delegate";
import { RunTrace } from "@agents/shared/run-trace";
import { judge } from "@evals/lib/judge";
import { createMemoryStores } from "@evals/lib/memory-stores";
import { buildMarketingAgent } from "@marketing/agent";
import { InMemoryMarketingPorts } from "@marketing/in-memory-ports";
import { composeBrief } from "@marketing/prompts";
import { MarketingWorkspace } from "@marketing/workspace";
import { llmEnv } from "@server/config/env";
import {
    BREW_AND_BEAN,
    CASES,
    EXISTING_SVG,
    type MarketingCase,
} from "./cases";
import {
    type CaseRun,
    type Check,
    evaluate,
    postText,
    savedPosts,
} from "./evaluators";

const ROOT = resolve(import.meta.dirname, "..", "..");
const USER = "eval-user";
const JUDGE_SUBJECT =
    "an Instagram post a marketing team wrote for a small business. Decide whether the POST and its caption";

const args = process.argv.slice(2);
const only = args
    .find((a) => a.startsWith("--case="))
    ?.slice("--case=".length)
    .split(",");
const useJudge = !args.includes("--no-judge");
const cases = only ? CASES.filter((c) => only.includes(c.id)) : CASES;

async function runCase(c: MarketingCase, tag: string) {
    const { stores } = createMemoryStores(c.profile ?? BREW_AND_BEAN);
    const ports = new InMemoryMarketingPorts(!c.publishFails);
    const seededPostId = c.existingPost
        ? ports.seedPost({
              ...c.existingPost,
              brief: c.promoting,
              svg: EXISTING_SVG,
              status: "draft",
              campaignId: `eval-${c.id}`,
          })
        : undefined;
    const events: RecordedEvent[] = [];
    const trace = new RunTrace(`eval-marketing-${c.id}`);
    const workspace = new MarketingWorkspace({
        userId: USER,
        campaignId: `eval-${c.id}`,
        publishMode: c.publishMode,
        businessContext: await businessContext(stores, USER),
        recorder: new ActivityRecorder(
            USER,
            `eval-${c.id}`,
            undefined,
            0,
            (e) => events.push(e),
        ),
        ports,
        trace,
    });
    const request = composeBrief(
        c.promoting,
        c.facts,
        c.request.replace("{postId}", seededPostId ?? ""),
    );

    const started = Date.now();
    const run: CaseRun = {
        finished: false,
        ports,
        seededPostId,
        toolsCalled: [],
    };
    let report = "";
    try {
        report = (
            await runSubagent(
                buildMarketingAgent(workspace),
                request,
                workspace.signal,
            )
        ).report;
        run.finished = true;
    } catch (error) {
        run.error = (error as Error).message;
    }
    run.outcome = workspace.outcome ?? "failed";
    run.toolsCalled = trace.steps.flatMap((s) =>
        s.kind === "tool_call" ? [s.tool] : [],
    );
    await trace.writeJsonl(
        join(ROOT, "traces", "marketing", `eval-${tag}-${c.id}.jsonl`),
    );

    const checks: Check[] = evaluate(c, run);
    const latest = savedPosts(run).at(-1);
    if (useJudge && latest) {
        for (const criterion of c.expect.judge ?? []) {
            const material = `Brief:\n${request}\n\nPost caption and hashtags:\n${postText(latest)}\n\nAlt text: ${latest.altText ?? ""}`;
            const verdict = await judge(criterion, material, JUDGE_SUBJECT);
            checks.push({
                name: `judge: ${criterion}`,
                pass: verdict.pass,
                detail: verdict.explanation,
            });
        }
    } else if (useJudge && c.expect.judge?.length) {
        checks.push({
            name: "judge criteria need a saved post",
            pass: false,
            detail: "no post saved",
        });
    }

    return {
        id: c.id,
        hard: Boolean(c.hard),
        pass: checks.every((k) => k.pass),
        checks,
        seconds: Math.round((Date.now() - started) / 100) / 10,
        usage: trace.totals(),
        outcome: run.outcome,
        report,
        posts: savedPosts(run).map((p) => ({
            caption: p.caption,
            hashtags: p.hashtags,
            altText: p.altText,
            status: p.status,
            review: p.review,
        })),
        activity: events.map((e) => `${e.agent}: ${e.summary}`),
    };
}

async function main() {
    if (args.includes("--list")) {
        for (const c of CASES) {
            console.log(
                `${c.id.padEnd(22)} ${c.publishMode.padEnd(8)} ${c.hard ? "hard " : "     "}${c.description}`,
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
        `Marketing eval · ${cases.length} case(s) · model "${llmEnv().OPENAI_MODEL}"${useJudge ? " · with judge" : ""} · publishing stubbed\n`,
    );
    const results = [];
    for (const c of cases) {
        const r = await runCase(c, tag);
        console.log(
            `${r.pass ? "PASS" : "FAIL"}  ${r.id}${r.hard ? " (hard)" : ""}  ${r.outcome}  ${r.seconds}s  ${r.usage.modelCalls} model calls`,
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

    const dir = join(ROOT, "evals", "marketing", "results");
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
    console.log(`Results: evals/marketing/results/${tag}.json`);
    if (passed < results.length) process.exitCode = 1;
}

await main();
