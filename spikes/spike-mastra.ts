import "dotenv/config";
import { createOpenAI } from "@ai-sdk/openai";
import { Agent } from "@mastra/core/agent";
import { createTool } from "@mastra/core/tools";
import { z } from "zod";
import { fetchCrashReport, parseBuildIdArg } from "../src/tools.js";

async function main(): Promise<void> {
  const buildId = parseBuildIdArg("build-4012");
  const openai = createOpenAI({
    baseURL: process.env.OPENAI_BASE_URL || "http://127.0.0.1:8787/v1",
    apiKey: process.env.OPENAI_API_KEY || "local-dev",
  });
  const modelName = process.env.OPENAI_MODEL || "claude";

  const fetchCrashTool = createTool({
    id: "fetch_crash_report",
    description: "Fetch crash report details by build_id.",
    inputSchema: z.object({
      build_id: z.string().describe("Mobile build ID, e.g. build-4012"),
    }),
    execute: async (input) => fetchCrashReport(input.build_id),
  });

  const triageAgent = new Agent({
    id: "crash-triage-spike",
    name: "Crash Triage Spike",
    instructions:
      "You are a crash triage assistant. Fetch the crash report and summarize the crash-free %, stack trace file, and severity.",
    model: openai.chat(modelName),
    tools: { fetch_crash_report: fetchCrashTool },
  });

  const start = Date.now();
  const result = await triageAgent.generate(
    `Inspect crash report for build_id="${buildId}".`,
    { maxSteps: 4 }
  );
  const latency = Date.now() - start;

  console.log(`[Mastra Spike] completed in ${latency}ms`);
  console.log("\n=== MASTRA SPIKE OUTPUT ===");
  console.log(result.text);
}

main().catch((err) => {
  console.error("Mastra spike error:", err);
  process.exit(1);
});
