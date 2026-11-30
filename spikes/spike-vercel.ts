import "dotenv/config";
import { createOpenAI } from "@ai-sdk/openai";
import { generateText, stepCountIs, tool } from "ai";
import { z } from "zod";
import { fetchCrashReport, parseBuildIdArg } from "../src/tools.js";

async function main(): Promise<void> {
  const buildId = parseBuildIdArg("build-4012");
  const openai = createOpenAI({
    baseURL: process.env.OPENAI_BASE_URL || "http://127.0.0.1:8787/v1",
    apiKey: process.env.OPENAI_API_KEY || "local-dev",
  });
  const modelName = process.env.OPENAI_MODEL || "claude";

  let stepStart = Date.now();
  const result = await generateText({
    model: openai.chat(modelName),
    system:
      "You are a crash triage assistant. Fetch the crash report and summarize the crash-free %, stack trace file, and severity.",
    prompt: `Inspect crash report for build_id="${buildId}".`,
    tools: {
      fetch_crash_report: tool({
        description: "Fetch crash report details by build_id.",
        inputSchema: z.object({
          build_id: z.string().describe("Mobile build ID, e.g. build-4012"),
        }),
        execute: async ({ build_id }) => fetchCrashReport(build_id),
      }),
    },
    stopWhen: stepCountIs(4),
    onStepFinish: (step) => {
      const latency = Date.now() - stepStart;
      stepStart = Date.now();
      console.log(
        `[Vercel Spike] step finished in ${latency}ms | tokens in=${step.usage.inputTokens ?? 0} out=${step.usage.outputTokens ?? 0} | toolCalls=${step.toolCalls.length}`
      );
    },
  });

  console.log("\n=== VERCEL AI SDK SPIKE OUTPUT ===");
  console.log(result.text);
}

main().catch((err) => {
  console.error("Vercel spike error:", err);
  process.exit(1);
});
