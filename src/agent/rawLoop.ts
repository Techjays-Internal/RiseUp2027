// RAW AGENT LOOP (the Week 1 baseline engine) — no framework: model call -> tool call -> tool result -> repeat.
// Week 2 adds the harness from ./harness.ts: retries (in chat.ts), a token + step budget with a low-budget
// warning and a record/finish-only last step, trimming of old tool results, and the loop guard (in runTool).
import path from 'node:path';
import type { Config } from '../config.ts';
import { TOOL_NAME } from '../config.ts';
import type { Finding, Report } from '../findings.ts';
import { chat, LlmError, type Message } from '../llm/chat.ts';
import { runTool, toolSpecs } from '../tools/index.ts';
import { Sandbox } from '../tools/sandbox.ts';
import { Trace } from '../trace.ts';
import { budgetNote, estimateCost, FINAL_TOOLS, finalStep, indexesToTrim, lowBudget, trimStub, type BudgetState } from './harness.ts';
import { systemPrompt, taskPrompt } from './prompt.ts';

export interface ScanOptions { target: string; focus?: string; hidden?: string[]; outDir: string; /** print each step to the terminal */ live?: boolean }

const MAX_BAD_RESPONSES = 2; // per step: retries when the gateway can't parse the model's tool call

export async function scanRaw(cfg: Config, opts: ScanOptions): Promise<Report> {
  if (cfg.provider !== 'openai-compatible') throw new Error('the raw engine only speaks OpenAI Chat Completions; use --engine aisdk for AGENTAUDIT_PROVIDER=anthropic');
  const sandbox = new Sandbox(opts.target, opts.hidden);
  const trace = new Trace(opts.outDir, opts.live);
  const findings: Finding[] = [];
  const ctx = { sandbox, findings, calls: new Map<string, number>() };
  const allTools = toolSpecs();
  const finalTools = allTools.filter((t) => (FINAL_TOOLS as readonly string[]).includes(t.function.name));
  const started = new Date();
  const usage = { steps: 0, model_calls: 0, prompt_tokens: 0, completion_tokens: 0, total_tokens: 0, model_ms: 0, est_cost_usd: 0 };
  const harness = { retries: 0, trimmed: 0, loop_blocks: 0, budget_warnings: 0 };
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
    const budget: BudgetState = { step, maxSteps: cfg.maxSteps, tokens: usage.total_tokens, maxTokens: cfg.maxTokens };

    // 0. Harness before the call: token budget, context trimming, budget warning, final-step tool restriction.
    if (usage.total_tokens >= cfg.maxTokens) {
      trace.log({ type: 'harness', step, event: 'budget_stop', detail: `${usage.total_tokens} tokens used, budget ${cfg.maxTokens}` });
      usage.steps = step - 1;
      stop = 'budget';
      break;
    }
    const toolMsgs = messages.filter((m): m is Extract<Message, { role: 'tool' }> => m.role === 'tool' && !m.content.startsWith('[trimmed by harness'));
    for (const i of indexesToTrim(toolMsgs.map((m) => m.content.length), cfg.keepToolResults, cfg.trimOverChars)) {
      trace.log({ type: 'harness', step, event: 'trim', detail: `tool result ${toolMsgs[i].tool_call_id}: ${toolMsgs[i].content.length} chars -> stub` });
      toolMsgs[i].content = trimStub(toolMsgs[i].content);
      harness.trimmed++;
    }
    const last = finalStep(budget);
    let callMessages = messages;
    if (lowBudget(budget)) {
      harness.budget_warnings++;
      trace.log({ type: 'harness', step, event: last ? 'final_step' : 'budget_warning', detail: budgetNote(budget) });
      callMessages = [...messages, { role: 'user', content: budgetNote(budget) }];
    }

    // 1. Model call. chat() retries 429/5xx/timeouts with backoff; here we also retry unparseable tool calls.
    let result;
    for (let attempt = 0; ; attempt++) {
      try {
        result = await chat(cfg, callMessages, last ? finalTools : allTools, {
          onRetry: (n, wait, err) => {
            harness.retries++;
            trace.log({ type: 'harness', step, event: 'retry', detail: `attempt ${n} in ${Math.round(wait / 1000)}s after: ${err.message}` });
          },
        });
        break;
      } catch (e) {
        const err = e as LlmError;
        if (err.code === 'invalid_provider_output' && attempt < MAX_BAD_RESPONSES) {
          harness.retries++;
          trace.log({ type: 'harness', step, event: 'retry', detail: `unparseable tool call: ${err.message}` });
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

    // 2. No tool call: nudge (tool_choice=required makes this rare).
    if (!calls.length) {
      messages.push({ role: 'user', content: 'Reply with exactly one tool call. When you are done, call finish.' });
      continue;
    }

    // 3. Run each tool call (validated, sandboxed and loop-guarded in runTool) and feed the result back.
    for (const call of calls) {
      const t0 = performance.now();
      const out = runTool(call.function.name, call.function.arguments, ctx);
      if (!out.ok && out.content.startsWith('loop guard')) {
        harness.loop_blocks++;
        trace.log({ type: 'harness', step, event: 'loop_block', detail: `${call.function.name} ${call.function.arguments}` });
      }
      messages.push({ role: 'tool', tool_call_id: call.id, content: (out.ok ? '' : 'ERROR: ') + out.content });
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
