// Same agent on the Vercel AI SDK (`ai` v7). Same prompts, tools, sandbox and trace as the raw loop;
// the SDK owns the message bookkeeping, tool-call parsing, retries and the step loop.
import path from 'node:path';
import { generateText, hasToolCall, isStepCount, tool, type LanguageModel } from 'ai';
import { createOpenAICompatible } from '@ai-sdk/openai-compatible';
import { createAnthropic } from '@ai-sdk/anthropic';
import type { Config } from '../config.ts';
import { TOOL_NAME } from '../config.ts';
import type { Finding, Report } from '../findings.ts';
import { TOOLS, runTool } from '../tools/index.ts';
import { Sandbox } from '../tools/sandbox.ts';
import { Trace } from '../trace.ts';
import { systemPrompt, taskPrompt } from './prompt.ts';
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
  const ctx = { sandbox, findings };
  const started = new Date();
  const usage = { steps: 0, model_calls: 0, prompt_tokens: 0, completion_tokens: 0, total_tokens: 0, model_ms: 0 };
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
          return (out.ok ? '' : 'ERROR: ') + out.content;
        },
      }),
    ]),
  );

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
      stopWhen: [isStepCount(cfg.maxSteps), hasToolCall('finish')],
      maxRetries: 1,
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
  } catch (e) {
    stop = 'error';
    error = (e as Error).message;
    trace.log({ type: 'error', step: usage.steps, message: error });
  }

  const finished = new Date();
  trace.log({ type: 'run_end', stop_reason: stop, findings: findings.length, steps: usage.steps, total_tokens: usage.total_tokens, total_ms: finished.getTime() - started.getTime() });
  return {
    tool: TOOL_NAME, version: '0.1.0', target: sandbox.root, focus: opts.focus, model: cfg.model,
    started_at: started.toISOString(), finished_at: finished.toISOString(), stop_reason: stop,
    summary: summary || (stop === 'max_steps' ? `Stopped after ${cfg.maxSteps} steps without calling finish.` : ''),
    findings, usage, ...(error ? { error } : {}),
  };
}
