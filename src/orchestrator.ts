// Runs one model task as headless Claude Code, locked down to (at most) a browser.
import { spawn } from "node:child_process";
import { cpSync, mkdtempSync, readdirSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { createInterface } from "node:readline";
import { z } from "zod";
import type { Config } from "./config.ts";

export const findings = z.object({
  findings: z.array(z.object({
    id: z.string(),
    persona: z.string(),
    title: z.string(),
    severity: z.enum(["low", "medium", "high"]),
    steps: z.array(z.string()).min(1),
    expected: z.string(),
    actual: z.string(),
    evidence: z.array(z.string()),
  })),
  coverage: z.string(),
});
export type Finding = z.infer<typeof findings>["findings"][number];

// An allow list: the browser server also has tools that run code or read network traffic.
const TOOLS = ["navigate", "navigate_back", "snapshot", "click", "type", "fill_form", "press_key",
  "select_option", "find", "hover", "wait_for", "take_screenshot", "console_messages", "handle_dialog"]
  .map((t) => `mcp__browser__browser_${t}`);
const BLOCKED = ["run_code_unsafe", "evaluate", "network_request", "network_requests", "file_upload", "drop"]
  .map((t) => `mcp__browser__browser_${t}`);

export type Task = {
  prompt: string;
  system: string;
  schema: z.ZodType;
  browser?: { viewport: { width: number; height: number }; evidenceDir: string };
};

/** What one hunt may still spend. Every model call in the hunt draws from the same budget. */
export type Budget = { usd: number; steps: number };
export const newBudget = (config: Config): Budget =>
  ({ usd: config.budgets.max_usd_per_run, steps: config.budgets.max_steps_per_persona });
export const spent = (budget: Budget): boolean => budget.usd <= 0 || budget.steps <= 0;

/** A usage limit, sign-in or billing problem: the run says nothing about the app, so it must not be scored. */
export class ModelError extends Error {}
const FATAL = /usage limit|limit reached|hit your limit|rate.?limit|log ?in|sign ?in|authenticat|api key|oauth|credit balance|billing|quota|subscription|overloaded/i;
export function modelError(result: any): string | null {
  if (!result?.is_error) return null;
  const text = String(result.result ?? result.error ?? "");
  if (/^error_max_(budget|turns)/.test(String(result.subtype))) return null; // our own caps
  return FATAL.test(text) || result.api_error_status ? text || `model error (${result.subtype})` : null;
}

export function claudeArgs(config: Config, task: Task, budget: Budget = newBudget(config)): string[] {
  const [provider, model] = config.model.split(/:(.*)/);
  if (provider !== "claude-code") throw new Error('This needs a "claude-code:<model>" model in the config');
  const { $schema, ...schema } = z.toJSONSchema(task.schema);
  const servers = !task.browser ? {} : {
    browser: {
      command: resolve("node_modules/.bin/playwright-mcp"),
      args: [...(process.env.HUNT_HEADED ? [] : ["--headless"]), "--isolated", "--output-dir", task.browser.evidenceDir,
        "--viewport-size", `${task.browser.viewport.width}x${task.browser.viewport.height}`,
        "--allowed-origins", new URL(config.app.url).origin],
    },
  };
  return [
    "-p", task.prompt,
    "--model", model!,
    "--system-prompt", task.system,
    "--output-format", "stream-json", "--verbose",
    "--json-schema", JSON.stringify(schema),
    "--restricted", "--setting-sources", "", "--disable-slash-commands", "--no-session-persistence",
    "--tools", "", "--strict-mcp-config", "--mcp-config", JSON.stringify({ mcpServers: servers }),
    "--permission-mode", "dontAsk", "--allowedTools", TOOLS.join(","), "--disallowedTools", BLOCKED.join(","),
    "--max-budget-usd", String(Math.max(budget.usd, 0.01)),
  ];
}

/** Browser actions in one stream line. */
export const toolCalls = (event: any): any[] =>
  event.type === "assistant" && Array.isArray(event.message?.content)
    ? event.message.content.filter((b: any) => b.type === "tool_use" && b.name.startsWith("mcp__"))
    : [];

export async function runClaude(
  config: Config,
  task: Task,
  onLine: (line: string) => void = () => {},
  budget: Budget = newBudget(config),
): Promise<any> {
  if (spent(budget)) return { subtype: "budget_spent", total_cost_usd: 0 };
  const env = { ...process.env };
  delete env.ANTHROPIC_API_KEY; // use the subscription login, never bill a stray key
  // an empty working folder, so no project files or memory are picked up
  const cwd = mkdtempSync(join(tmpdir(), "hunt-"));
  const child = spawn("claude", claudeArgs(config, task, budget), {
    cwd, env, stdio: ["ignore", "pipe", "pipe"], timeout: config.budgets.max_wall_min * 60_000,
  });
  // shown as before, and the end kept to explain a run with no result
  let stderr = "";
  child.stderr.on("data", (chunk) => { process.stderr.write(chunk); stderr = (stderr + chunk).slice(-2000); });
  const exit = new Promise<number | null>((done, fail) => { child.on("close", done); child.on("error", fail); });
  let result: any;
  let steps = 0;
  let overLimit = false;
  for await (const line of createInterface({ input: child.stdout })) {
    if (!line.startsWith("{")) continue;
    onLine(line);
    const event = JSON.parse(line);
    if (event.type === "result") result = event;
    steps += toolCalls(event).length;
    if (!overLimit && steps > budget.steps) {
      overLimit = true;
      child.kill();
    }
  }
  const code = await exit;
  // screenshots are written to the working folder
  if (task.browser) {
    for (const file of readdirSync(cwd)) {
      if (file.endsWith(".png")) cpSync(join(cwd, file), join(task.browser.evidenceDir, file));
    }
  }
  budget.steps -= steps;
  budget.usd -= result?.total_cost_usd ?? 0;
  const fatal = modelError(result) ?? (!result && FATAL.test(stderr) ? stderr.trim() : null);
  if (fatal) throw new ModelError(fatal);
  if (result) return result;
  if (overLimit) return { subtype: "step_limit" };
  throw new Error(`claude ended with no result (exit ${code}; wall-clock limit reached?)${stderr ? `: ${stderr.trim().slice(-300)}` : ""}`);
}
