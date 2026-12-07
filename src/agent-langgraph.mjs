// The same staffing agent on a second framework: LangGraph.js.
// The model is reached through SubAPI (Arjun's local OpenAI-compatible gateway
// over the logged-in Claude Code CLI), so it runs on the Claude subscription.
// Start SubAPI first (see README), then: node src/agent-langgraph.mjs "question"
import { StateGraph, MessagesAnnotation, START, END } from '@langchain/langgraph';
import { ToolNode, toolsCondition } from '@langchain/langgraph/prebuilt';
import { ChatOpenAI } from '@langchain/openai';
import { tool } from '@langchain/core/tools';
import { SystemMessage, HumanMessage } from '@langchain/core/messages';
import { z } from 'zod';
import { mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { tools as impl } from './tools.mjs';

const MODEL = process.env.CLAUDE_MODEL || 'claude-sonnet-5-5';
const MAX_STEPS = Number(process.env.MAX_STEPS || 6);
const TODAY = process.env.TODAY || new Date().toISOString().slice(0, 10);
const BASE_URL = process.env.OPENAI_BASE_URL || 'http://127.0.0.1:8787/v1';
// API-equivalent price of Claude Sonnet 5.5 ($ per million tokens), so runs are costed
// the same way as the other agents. SubAPI reports tokens, not dollars.
const PRICE_IN = 2, PRICE_OUT = 10;

// Same plain tool functions as the other agents. Errors go back to the model as data.
const wrap = (name) => async (args) => {
  try {
    return JSON.stringify(impl[name](args));
  } catch (e) {
    return JSON.stringify({ error: e.message });
  }
};

const lcTools = [
  tool(wrap('list_skills'), {
    name: 'list_skills',
    description: 'List every skill and every role in the team, with how many people have each. Call this first when you are not sure of the exact skill name (e.g. "QA" or "backend").',
    schema: z.object({}),
  }),
  tool(wrap('get_person'), {
    name: 'get_person',
    description: 'Look up one person by name: role, skills, leaving date, and current projects with % and end dates.',
    schema: z.object({ name: z.string().describe('full or first name') }),
  }),
  tool(wrap('find_people'), {
    name: 'find_people',
    description: 'Find people with a skill (exact name from list_skills) and their availability. Returns "free_on_date" (at least free_percent free on the date) and "free_later" (busy on the date, free enough later, with the date). Excludes people who have left.',
    schema: z.object({
      skill: z.string().describe('exact skill name, e.g. "Node.js" or "Playwright"'),
      free_percent: z.number().describe('0-100, how much free time is needed (0 = any)'),
      date: z.string().describe('YYYY-MM-DD, the date they must be free on'),
    }),
  }),
];

const SYSTEM_PROMPT = `You are a staffing assistant for a delivery manager. Today is ${TODAY}. Use ${TODAY} as today for every date.
Answer staffing questions ONLY from what your tools return. Never invent people, skills or availability.

- If you are not sure of the exact skill name (e.g. "QA", "backend"), call list_skills first.
- If an exact match is not found, offer alternatives: people partly free now, and people in "free_later" with the date they become free. Say the trade-off of each.
- Stop searching and answer as soon as you can name who fits, or have shown that nobody does and listed the alternatives.
- If the question is outside staffing, or a person or project does not exist, say so without guessing.
- Answer in plain text for a busy manager: short, options first.`;

// SubAPI rejects temperature / max_tokens, so none are set.
const llm = new ChatOpenAI({ model: MODEL, apiKey: process.env.OPENAI_API_KEY || 'local-dev', configuration: { baseURL: BASE_URL } });
const llmWithTools = llm.bindTools(lcTools);

// Node: the model decides. On the last allowed step it gets no tools and must answer.
async function agentNode(state) {
  const steps = state.messages.filter((m) => m._getType() === 'ai').length;
  const lastStep = steps >= MAX_STEPS - 1;
  const msgs = [new SystemMessage(SYSTEM_PROMPT), ...state.messages];
  if (lastStep) {
    msgs.push(new HumanMessage('This is your LAST step. Do not call a tool. Answer with what you found, and say plainly what you did not get to check.'));
    return { messages: [await llm.invoke(msgs)] };
  }
  return { messages: [await llmWithTools.invoke(msgs)] };
}

// The graph: agent → (tool calls?) → tools → agent … → END
const graph = new StateGraph(MessagesAnnotation)
  .addNode('agent', agentNode)
  .addNode('tools', new ToolNode(lcTools))
  .addEdge(START, 'agent')
  .addConditionalEdges('agent', toolsCondition, { tools: 'tools', [END]: END })
  .addEdge('tools', 'agent')
  .compile();

const short = (v, n = 160) => {
  const s = typeof v === 'string' ? v : JSON.stringify(v);
  return s.length > n ? s.slice(0, n) + '…' : s;
};

export async function runAgent(question, { log = console.log } = {}) {
  const trace = { agent: 'langgraph', question, model: MODEL, today: TODAY, started_at: new Date().toISOString(), steps: [] };
  const started = Date.now();
  log(`\nQ: ${question}\n`);

  let messages = [];
  try {
    // Stream node by node so every step is logged as it happens.
    for await (const update of await graph.stream(
      { messages: [new HumanMessage(question)] },
      { streamMode: 'values', recursionLimit: MAX_STEPS * 2 + 2 },
    )) {
      messages = update.messages;
    }
  } catch (e) {
    trace.stopped = `error: ${e.message}`;
  }

  // Build the trace from the message history.
  const results = new Map(messages.filter((m) => m._getType() === 'tool').map((m) => [m.tool_call_id, m.content]));
  let inTok = 0, outTok = 0, turns = 0;
  for (const m of messages) {
    if (m._getType() !== 'ai') continue;
    turns++;
    inTok += m.usage_metadata?.input_tokens ?? 0;
    outTok += m.usage_metadata?.output_tokens ?? 0;
    for (const call of m.tool_calls ?? []) {
      let result = results.get(call.id);
      try { result = JSON.parse(result); } catch {}
      const entry = { step: trace.steps.length + 1, tool: call.name, args: call.args, result };
      trace.steps.push(entry);
      log(`[${entry.step}] → ${call.name}(${short(call.args, 100)})\n      result:  ${short(result)}`);
    }
  }
  const last = messages.at(-1);
  const answer = last && last._getType() === 'ai' && !(last.tool_calls?.length) ? String(last.content) : null;
  if (!answer && !trace.stopped) trace.stopped = 'no_final_answer';

  trace.answer = answer ?? `Stopped (${trace.stopped}) without a final answer.`;
  trace.totals = {
    steps: turns,
    tool_calls: trace.steps.length,
    latency_ms: Date.now() - started,
    input_tokens: inTok,
    output_tokens: outTok,
    cost_usd: Number(((inTok * PRICE_IN + outTok * PRICE_OUT) / 1e6).toFixed(4)),
  };

  log(`\nAnswer:\n${trace.answer}\n`);
  const t = trace.totals;
  log(`— ${t.steps} model calls · ${t.tool_calls} tool calls · ${(t.latency_ms / 1000).toFixed(1)} s · ${t.input_tokens} in / ${t.output_tokens} out tokens · ~$${t.cost_usd} (API-equivalent)`);

  mkdirSync('traces', { recursive: true });
  const file = join('traces', `trace-langgraph-${Date.now()}.json`);
  writeFileSync(file, JSON.stringify(trace, null, 2));
  log(`— full trace saved to ${file}`);
  return trace;
}

if (process.argv[1] && process.argv[1].endsWith('agent-langgraph.mjs')) {
  const question = process.argv.slice(2).join(' ');
  if (!question) {
    console.error('Usage: node src/agent-langgraph.mjs "Replace Vikram on Project X, he leaves on 20 Dec."');
    process.exit(1);
  }
  runAgent(question).catch((e) => {
    console.error(`Error: ${e.message}`);
    process.exit(1);
  });
}
