// Same agent on the Vercel AI SDK (`ai` v7). Same prompts, tools, sandbox and trace as the raw loop;
// the SDK owns the message bookkeeping, tool-call parsing, retries and the step loop.
import path from 'node:path';
import { generateText, hasToolCall, isStepCount, tool, type LanguageModel, type ModelMessage, type StopCondition } from 'ai';
import { createOpenAICompatible } from '@ai-sdk/openai-compatible';
import { createAnthropic } from '@ai-sdk/anthropic';
import type { Config } from '../config.ts';
import { TOOL_NAME } from '../config.ts';
import type { Finding, Report } from '../findings.ts';
import { TOOLS, runTool } from '../tools/index.ts';
import { Sandbox } from '../tools/sandbox.ts';
import { Trace } from '../trace.ts';
import { systemPrompt, taskPrompt } from './prompt.ts';
import { budgetNote, estimateCost, FINAL_TOOLS, finalStep, indexesToTrim, lowBudget, trimStub, type BudgetState } from './harness.ts';
import type { ScanOptions } from './rawLoop.ts';

export function aiSdkModel(cfg: Config): LanguageModel {
  if (cfg.provider === 'anthropic') {
    return createAnthropic({ apiKey: process.env.ANTHROPIC_API_KEY })(cfg.model);
  }
  // SubAPI only implements /chat/completions, which is what the openai-compatible provider uses.
  return createOpenAICompatible({ name: 'subapi', baseURL: cfg.baseUrl, apiKey: cfg.apiKey, includeUsage: true })(cfg.model);
}

export async function scanAiSdk(cfg: Config, opts: ScanOptions): Promise<Report> {
  const sandbox = new Sandbox(opts.target, opts.hidden);
  const trace = new Trace(opts.outDir, opts.live);
  const findings: Finding[] = [];
  const ctx = { sandbox, findings, calls: new Map<string, number>() };
  const started = new Date();
  const usage = { steps: 0, model_calls: 0, prompt_tokens: 0, completion_tokens: 0, total_tokens: 0, model_ms: 0, est_cost_usd: 0 };
  const harness = { retries: 0, trimmed: 0, loop_blocks: 0, budget_warnings: 0 };
  const trimmedIds = new Set<string>();
  let summary = '';
  let stepStart = performance.now();

  // Wrap each shared tool. The SDK validates input against the same Zod schema;
  // runTool re-validates and applies the sandbox, so behaviour matches the raw loop exactly.
  const tools = Object.fromEntries(
    TOOLS.map((t) => [
      t.name,
      tool({
        description: t.description,
        inputSchema: t.schema as any,
        execute: async (input: unknown) => {
          const out = runTool(t.name, JSON.stringify(input), ctx);
          if (out.finished) summary = out.finished.summary;
          if (!out.ok && out.content.startsWith('loop guard')) {
            harness.loop_blocks++;
            trace.log({ type: 'harness', step: usage.steps + 1, event: 'loop_block', detail: `${t.name} ${JSON.stringify(input)}` });
          }
          return (out.ok ? '' : 'ERROR: ') + out.content;
        },
      }),
    ]),
  );

  // Harness: stop once the token budget is spent (checked after every step).
  const tokenCap: StopCondition<any> = ({ steps }) =>
    steps.reduce((a, st) => a + (st.usage.inputTokens ?? 0) + (st.usage.outputTokens ?? 0), 0) >= cfg.maxTokens;

  // Harness, before each step: trim old tool results, warn when the budget is low, restrict the last step.
  const prepareStep = ({ stepNumber, steps, messages }: { stepNumber: number; steps: any[]; messages: ModelMessage[] }) => {
    const step = stepNumber + 1;
    const tokens = steps.reduce((a, st) => a + (st.usage.inputTokens ?? 0) + (st.usage.outputTokens ?? 0), 0);
    const budget: BudgetState = { step, maxSteps: cfg.maxSteps, tokens, maxTokens: cfg.maxTokens };

    // Context control: every text tool result except the newest `keepToolResults` becomes a stub when long.
    const slots: { part: any }[] = [];
    for (const m of messages) {
      if (m.role !== 'tool' || !Array.isArray(m.content)) continue;
      for (const part of m.content as any[]) if (part.type === 'tool-result' && part.output?.type === 'text') slots.push({ part });
    }
    const toTrim = new Set(indexesToTrim(slots.map((x) => String(x.part.output.value).length), cfg.keepToolResults, cfg.trimOverChars));
    const trimmed = toTrim.size
      ? messages.map((m) => (m.role !== 'tool' || !Array.isArray(m.content) ? m : {
          ...m,
          content: (m.content as any[]).map((part) => {
            const i = slots.findIndex((x) => x.part === part);
            if (i < 0 || !toTrim.has(i)) return part;
            if (!trimmedIds.has(part.toolCallId)) {
              trimmedIds.add(part.toolCallId);
              harness.trimmed++;
              trace.log({ type: 'harness', step, event: 'trim', detail: `${part.toolName} result ${part.toolCallId}: ${String(part.output.value).length} chars -> stub` });
            }
            return { ...part, output: { type: 'text', value: trimStub(String(part.output.value)) } };
          }),
        })) as ModelMessage[]
      : undefined;

    const out: Record<string, unknown> = {};
    if (trimmed) out.messages = trimmed;
    if (lowBudget(budget)) {
      harness.budget_warnings++;
      const last = finalStep(budget);
      trace.log({ type: 'harness', step, event: last ? 'final_step' : 'budget_warning', detail: budgetNote(budget) });
      out.system = `${systemPrompt()}\n\n${budgetNote(budget)}`;
      if (last) out.activeTools = [...FINAL_TOOLS];
    }
    return out;
  };

  trace.log({ type: 'run_start', target: sandbox.root, focus: opts.focus, model: cfg.model, max_steps: cfg.maxSteps });
  let stop: Report['stop_reason'] = 'max_steps';
  let error: string | undefined;
  try {
    const result = await generateText({
      model: aiSdkModel(cfg),
      system: systemPrompt(),
      prompt: taskPrompt(path.basename(sandbox.root), opts.focus),
      tools,
      toolChoice: 'required',
      stopWhen: [isStepCount(cfg.maxSteps), hasToolCall('finish'), tokenCap],
      prepareStep: prepareStep as any,
      // The SDK retries 429/5xx with exponential backoff and honours Retry-After headers.
      maxRetries: cfg.maxRetries,
      timeout: cfg.requestTimeoutMs * cfg.maxSteps,
      onStepFinish: (step) => {
        const ms = Math.round(performance.now() - stepStart);
        stepStart = performance.now();
        usage.steps = step.stepNumber + 1;
        usage.model_calls++;
        const inTok = step.usage.inputTokens ?? 0;
        const outTok = step.usage.outputTokens ?? 0;
        usage.prompt_tokens += inTok;
        usage.completion_tokens += outTok;
        usage.total_tokens += inTok + outTok;
        usage.model_ms += ms; // includes local tool time (tiny); the SDK doesn't expose pure model latency
        trace.log({
          type: 'model_call', step: usage.steps, ms, prompt_tokens: inTok, completion_tokens: outTok, content: step.text || null,
          tool_calls: step.toolCalls.map((c) => ({ name: c.toolName, arguments: JSON.stringify(c.input) })),
        });
        for (const r of step.toolResults) {
          const content = String(r.output ?? '');
          trace.log({
            type: 'tool_call', step: usage.steps, name: r.toolName, arguments: JSON.stringify(r.input), ok: !content.startsWith('ERROR: '),
            ms: 0, result_chars: content.length, result_preview: content.replace(/^ERROR: /, '').slice(0, 300),
          });
        }
        // Inputs the SDK rejected before execute() (schema failures) come back as tool-error parts.
        for (const part of step.content) {
          if (part.type === 'tool-error') {
            const msg = String((part.error as Error)?.message ?? part.error);
            trace.log({ type: 'tool_call', step: usage.steps, name: part.toolName, arguments: JSON.stringify(part.input), ok: false, ms: 0, result_chars: msg.length, result_preview: `invalid arguments for ${part.toolName}: ${msg}`.slice(0, 300) });
          }
        }
      },
    });
    if (result.steps.some((s) => s.toolCalls.some((c) => c.toolName === 'finish'))) stop = 'finished';
    else if (usage.total_tokens >= cfg.maxTokens) {
      stop = 'budget';
      trace.log({ type: 'harness', step: usage.steps, event: 'budget_stop', detail: `${usage.total_tokens} tokens used, budget ${cfg.maxTokens}` });
    }
  } catch (e) {
    stop = 'error';
    error = (e as Error).message;
    trace.log({ type: 'error', step: usage.steps, message: error });
  }

  usage.est_cost_usd = estimateCost(cfg, usage.prompt_tokens, usage.completion_tokens);
  const finished = new Date();
  trace.log({ type: 'run_end', stop_reason: stop, findings: findings.length, steps: usage.steps, total_tokens: usage.total_tokens, total_ms: finished.getTime() - started.getTime() });
  return {
    tool: TOOL_NAME, version: '0.2.0', target: sandbox.root, focus: opts.focus, model: cfg.model,
    started_at: started.toISOString(), finished_at: finished.toISOString(), stop_reason: stop,
    summary: summary || (stop === 'max_steps' ? `Stopped after ${cfg.maxSteps} steps without calling finish.` : stop === 'budget' ? `Stopped at the token budget (${cfg.maxTokens}).` : ''),
    findings, usage, harness, ...(error ? { error } : {}),
  };
}
