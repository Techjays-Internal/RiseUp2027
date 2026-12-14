// The agent loop: our hand-written "framework".
// The LLM decides. This code only passes messages, runs tools, enforces limits and logs.
import { spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, writeFileSync } from 'node:fs';
import { homedir, tmpdir } from 'node:os';
import { join } from 'node:path';
import { tools, toolSpecs } from './tools.mjs';

const MAX_STEPS = Number(process.env.MAX_STEPS || 6);
const MODEL = process.env.CLAUDE_MODEL || 'claude-sonnet-5-5';
const TODAY = process.env.TODAY || new Date().toISOString().slice(0, 10);

// Prefer the native Claude CLI (irm install); fall back to whatever is on PATH.
const nativeBin = join(homedir(), '.local', 'bin', process.platform === 'win32' ? 'claude.exe' : 'claude');
const CLAUDE_BIN = process.env.CLAUDE_BIN || (existsSync(nativeBin) ? nativeBin : 'claude');

const SYSTEM_PROMPT = `You are a staffing assistant for a delivery manager. Today is ${TODAY}.
You answer staffing questions ONLY by using the tools below. Never invent people, skills or availability.

Tools:
${toolSpecs.map((t) => `- ${t.name}: ${t.description}\n  args: ${JSON.stringify(t.args)}`).join('\n')}

Reply with ONE JSON object and nothing else, in one of these two shapes:
{"thought": "<one short sentence: why>", "tool": "<tool name>", "args": { ... }}
{"thought": "<one short sentence>", "final": "<your answer to the manager>"}

Rules:
- One tool call per reply. You will get the tool result back, then decide the next step.
- If you are not sure of the exact skill name (e.g. "QA", "backend"), call list_skills first.
- If an exact match is not found, offer alternatives: people partly free now, and people in "free_later" with the date they become free.
- Stop searching and answer as soon as you can name who fits, or have shown that nobody does and listed the alternatives.
- When you give options, say the trade-off of each.
- If the question is outside staffing, or something does not exist, say so in "final" without guessing.`;

function askClaude(transcript) {
  const started = Date.now();
  const res = spawnSync(
    CLAUDE_BIN,
    ['-p', '--output-format', 'json', '--model', MODEL, '--tools', '', '--strict-mcp-config', '--no-session-persistence',
     '--system-prompt', SYSTEM_PROMPT],
    { input: transcript, encoding: 'utf8', cwd: tmpdir(), maxBuffer: 10 * 1024 * 1024, timeout: 120_000 },
  );
  const latencyMs = Date.now() - started;
  if (res.error) throw new Error(`Could not run Claude CLI (${CLAUDE_BIN}): ${res.error.message}`);
  if (res.status !== 0) throw new Error(`Claude CLI failed: ${res.stderr || res.stdout}`);
  const out = JSON.parse(res.stdout);
  return {
    text: out.result ?? '',
    latencyMs,
    inputTokens: (out.usage?.input_tokens ?? 0) + (out.usage?.cache_read_input_tokens ?? 0) + (out.usage?.cache_creation_input_tokens ?? 0),
    outputTokens: out.usage?.output_tokens ?? 0,
    costUsd: out.total_cost_usd ?? 0,
  };
}

// Pull the first {...} block out of the model's reply.
function parseDecision(text) {
  const start = text.indexOf('{');
  const end = text.lastIndexOf('}');
  if (start === -1 || end === -1) throw new Error('reply was not JSON');
  return JSON.parse(text.slice(start, end + 1));
}

const short = (v, n = 160) => {
  const s = typeof v === 'string' ? v : JSON.stringify(v);
  return s.length > n ? s.slice(0, n) + '…' : s;
};

export async function runAgent(question, { log = console.log } = {}) {
  const trace = { question, model: MODEL, today: TODAY, started_at: new Date().toISOString(), steps: [] };
  const history = [`Manager's question: ${question}`];
  let answer = null;

  log(`\nQ: ${question}\n`);

  for (let step = 1; step <= MAX_STEPS + 1; step++) {
    // Harness job: never end empty-handed. On the last step, and on one extra
    // "answer only" step after it, the model must give a final answer.
    const lastStep = step >= MAX_STEPS;
    const prompt = lastStep
      ? `${history.join('\n\n')}\n\nThis is your LAST step. Do not call a tool. Reply with {"thought": ..., "final": ...}: answer with what you found, and say plainly what you did not get to check.`
      : history.join('\n\n');
    const llm = askClaude(prompt);
    const entry = { step, latency_ms: llm.latencyMs, input_tokens: llm.inputTokens, output_tokens: llm.outputTokens, cost_usd: llm.costUsd };

    let decision;
    try {
      decision = parseDecision(llm.text);
    } catch (e) {
      // Framework job: catch a bad reply and give the model a chance to fix it.
      entry.error = `bad reply: ${e.message}`;
      entry.raw = llm.text;
      trace.steps.push(entry);
      log(`[${step}] ✗ model reply was not valid JSON, asking again  (${llm.latencyMs} ms)`);
      history.push(`Your last reply was not valid JSON. Reply with ONE JSON object only.`);
      continue;
    }

    entry.thought = decision.thought;

    if (decision.final) {
      entry.final = decision.final;
      trace.steps.push(entry);
      log(`[${step}] ✓ final answer  (${llm.latencyMs} ms)  — ${decision.thought ?? ''}`);
      answer = decision.final;
      break;
    }

    if (lastStep) {
      // It asked for a tool on the last step anyway: refuse it and ask once more.
      entry.error = 'tool call refused on last step';
      trace.steps.push(entry);
      log(`[${step}] ✗ asked for a tool on the last step, refused  (${llm.latencyMs} ms)`);
      continue;
    }

    entry.tool = decision.tool;
    entry.args = decision.args;
    let result;
    if (!tools[decision.tool]) {
      // Framework job: unknown tool → tell the model, don't crash.
      result = { error: `No tool named "${decision.tool}". Available: ${Object.keys(tools).join(', ')}` };
    } else {
      try {
        result = tools[decision.tool](decision.args ?? {});
      } catch (e) {
        // Framework job: tool error → return it in a form the model can act on.
        result = { error: e.message };
      }
    }
    entry.result = result;
    trace.steps.push(entry);
    log(`[${step}] → ${decision.tool}(${short(decision.args, 100)})  (${llm.latencyMs} ms)\n      thought: ${decision.thought ?? ''}\n      result:  ${short(result)}`);

    history.push(`You called: ${JSON.stringify({ tool: decision.tool, args: decision.args })}`);
    history.push(`Tool result: ${JSON.stringify(result)}`);
  }

  if (answer === null) {
    // Framework job: enforce the step limit.
    answer = `Stopped after ${MAX_STEPS} steps without a final answer.`;
    trace.stopped = 'max_steps';
    log(`[!] stopped: step limit (${MAX_STEPS}) reached`);
  }

  trace.answer = answer;
  trace.totals = {
    steps: trace.steps.length,
    tool_calls: trace.steps.filter((s) => s.tool).length,
    latency_ms: trace.steps.reduce((a, s) => a + s.latency_ms, 0),
    input_tokens: trace.steps.reduce((a, s) => a + s.input_tokens, 0),
    output_tokens: trace.steps.reduce((a, s) => a + s.output_tokens, 0),
    cost_usd: Number(trace.steps.reduce((a, s) => a + s.cost_usd, 0).toFixed(4)),
  };

  log(`\nAnswer:\n${answer}\n`);
  const t = trace.totals;
  log(`— ${t.steps} steps · ${t.tool_calls} tool calls · ${(t.latency_ms / 1000).toFixed(1)} s · ${t.input_tokens} in / ${t.output_tokens} out tokens · $${t.cost_usd}`);

  mkdirSync('traces', { recursive: true });
  const file = join('traces', `trace-${Date.now()}.json`);
  writeFileSync(file, JSON.stringify(trace, null, 2));
  log(`— full trace saved to ${file}`);
  return trace;
}

// CLI: node src/agent.mjs "your question"
if (process.argv[1] && process.argv[1].endsWith('agent.mjs')) {
  const question = process.argv.slice(2).join(' ');
  if (!question) {
    console.error('Usage: node src/agent.mjs "Replace Vikram on Project X, he leaves on 20 Dec."');
    process.exit(1);
  }
  runAgent(question).catch((e) => {
    console.error(`Error: ${e.message}`);
    process.exit(1);
  });
}
