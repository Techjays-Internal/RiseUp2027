// Baseline: the hand-written loop on the same task.
import { agent, task, freshJob, report } from './setup.mjs';
import { startSession } from '../src/agents.mjs';
import { runTurn, newTrace, totals } from '../src/loop.mjs';
freshJob();
const trace = newTrace('spike-raw');
const started = Date.now();
const { reply } = await runTurn(startSession('diagnosis'), task, trace);
const t = totals(trace);
report('raw loop', { ms: Date.now() - started, modelCalls: t.model_calls, toolCalls: t.tool_calls, inTok: t.prompt_tokens, outTok: t.completion_tokens, text: reply });
