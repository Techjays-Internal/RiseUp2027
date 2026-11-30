// Week-1 RAW AGENT LOOP — no framework. model call -> tool call -> tool result -> repeat.
// Kept deliberately explicit so DECISIONS.md can compare it against framework versions.
import path from 'node:path';
import type { Config } from '../config.ts';
import { TOOL_NAME } from '../config.ts';
import type { Finding, Report } from '../findings.ts';
import { chat, LlmError, type Message } from '../llm/chat.ts';
import { runTool, toolSpecs } from '../tools/index.ts';
import { Sandbox } from '../tools/sandbox.ts';
import { Trace } from '../trace.ts';
import { systemPrompt, taskPrompt } from './prompt.ts';

export interface ScanOptions { target: string; focus?: string; hidden?: string[]; outDir: string; /** print each step to the terminal */ live?: boolean }

const MAX_BAD_RESPONSES = 2; // per step: retries when the gateway can't parse the model's tool call

export async function scanRaw(cfg: Config, opts: ScanOptions): Promise<Report> {
  if (cfg.provider !== 'openai-compatible') throw new Error('the raw engine only speaks OpenAI Chat Completions; use --engine aisdk for AGENTAUDIT_PROVIDER=anthropic');
  const sandbox = new Sandbox(opts.target, opts.hidden);
  const trace = new Trace(opts.outDir, opts.live);
  const findings: Finding[] = [];
  const tools = toolSpecs();
  const started = new Date();
  const usage = { steps: 0, model_calls: 0, prompt_tokens: 0, completion_tokens: 0, total_tokens: 0, model_ms: 0 };
  const label = path.basename(sandbox.root);
  const messages: Message[] = [
    { role: 'system', content: systemPrompt() },
    { role: 'user', content: taskPrompt(label, opts.focus) },
  ];
  let stop: Report['stop_reason'] = 'max_steps';
  let summary = '';
  let error: string | undefined;

  trace.log({ type: 'run_start', target: sandbox.root, focus: opts.focus, model: cfg.model, max_steps: cfg.maxSteps });

  loop: for (let step = 1; step <= cfg.maxSteps; step++) {
    usage.steps = step;

    // 1. Model call (with a small retry for unparseable emulated tool calls).
    let result;
    for (let attempt = 0; ; attempt++) {
      try {
        result = await chat(cfg, messages, tools);
        break;
      } catch (e) {
        const err = e as LlmError;
        if (err.code === 'invalid_provider_output' && attempt < MAX_BAD_RESPONSES) {
          trace.log({ type: 'error', step, message: `retrying: ${err.message}` });
          continue;
        }
        error = err.message;
        trace.log({ type: 'error', step, message: err.message });
        stop = 'error';
        break loop;
      }
    }
    usage.model_calls++;
    usage.prompt_tokens += result.usage.prompt_tokens;
    usage.completion_tokens += result.usage.completion_tokens;
    usage.total_tokens += result.usage.total_tokens;
    usage.model_ms += result.ms;
    const calls = result.message.tool_calls ?? [];
    trace.log({
      type: 'model_call', step, ms: result.ms, request_id: result.requestId,
      prompt_tokens: result.usage.prompt_tokens, completion_tokens: result.usage.completion_tokens,
      content: result.message.content, tool_calls: calls.map((c) => ({ name: c.function.name, arguments: c.function.arguments })),
    });
    messages.push(result.message);

    // 2. No tool call: nudge once per occurrence (tool_choice=required makes this rare).
    if (!calls.length) {
      messages.push({ role: 'user', content: 'Reply with exactly one tool call. When you are done, call finish.' });
      continue;
    }

    // 3. Run each tool call and feed the result back.
    for (const call of calls) {
      const t0 = performance.now();
      const out = runTool(call.function.name, call.function.arguments, { sandbox, findings });
      const left = cfg.maxSteps - step;
      const budgetNote = left <= 3 && !out.finished ? `\n\n[budget] ${left} step(s) left. Record any remaining verified issues now, then call finish.` : '';
      messages.push({ role: 'tool', tool_call_id: call.id, content: (out.ok ? '' : 'ERROR: ') + out.content + budgetNote });
      trace.log({
        type: 'tool_call', step, name: call.function.name, arguments: call.function.arguments, ok: out.ok,
        ms: Math.round(performance.now() - t0), result_chars: out.content.length, result_preview: out.content.slice(0, 300),
      });
      if (out.finished) {
        summary = out.finished.summary;
        stop = 'finished';
        break loop;
      }
    }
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
