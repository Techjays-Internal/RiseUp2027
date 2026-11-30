// The agent loop, on LangGraph. One graph holds the three agents; every tool call goes through
// the shop's custom MCP server. One "turn" = the person says something, then the chosen agent
// calls the model and tools until the model answers in text. Every step goes into the trace.
//
//   START -> counter | diagnosis | estimate  <->  tools (MCP)  -> END
//                          |      ^
//                          v      |
//                        review (interrupt: waits for the technician)
//                        nudge  (the agent answered the review but saved nothing: send it back)
//
// Each conversation is a thread saved in SQLite after every step, so it survives a restart, and
// the diagnosis pauses at the review node until the technician's results arrive.
import { mkdir, writeFile } from 'node:fs/promises';
import { mkdirSync } from 'node:fs';
import { randomUUID } from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { StateGraph, MessagesAnnotation, Annotation, START, END, interrupt, Command } from '@langchain/langgraph';
import { SqliteSaver } from '@langchain/langgraph-checkpoint-sqlite';
import { ChatOpenAI } from '@langchain/openai';
import { SystemMessage, HumanMessage, ToolMessage } from '@langchain/core/messages';
import { agents } from './agents.mjs';
import { readJobs, recordTechnicianReview } from './tools.mjs';
import { listTools, callTool, closeMcp } from './mcp-client.mjs';
import { BASE_URL, API_KEY, MODEL, MAX_STEPS, callModel } from './model.mjs';
import { runTurnRaw } from './raw-loop.mjs';

export { MODEL, callModel, closeMcp };
const root = join(dirname(fileURLToPath(import.meta.url)), '..');
export const LOOP = process.env.AGENT_LOOP === 'raw' ? 'raw' : 'langgraph+mcp';
const llm = new ChatOpenAI({ model: MODEL, apiKey: API_KEY, configuration: { baseURL: BASE_URL }, maxRetries: 2, timeout: 150_000 });

export const newTrace = label => ({ label, model: MODEL, loop: LOOP, started: new Date().toISOString(), transcript: [], steps: [] });

// What the graph keeps for one conversation: the messages, which agent is working, the job it is
// about, and how many model calls the current turn has made (0 starts a new count).
const TurnState = Annotation.Root({
  ...MessagesAnnotation.spec,
  agent: Annotation(),
  jobId: Annotation(),
  modelCalls: Annotation({ reducer: (count, more) => more === 0 ? 0 : count + more, default: () => 0 }),
  // What was saved on the job when the technician's review came in, and how many times the agent
  // has been told since then that it saved nothing.
  savedAtReview: Annotation(),
  nudges: Annotation(),
});
const savedMark = job => `${JSON.stringify(job?.assessment ?? null).length}:${job?.assessment_history?.length ?? 0}:${Boolean(job?.findings)}`;
const MAX_NUDGES = 2;
const textOf = message => typeof message.content === 'string' ? message.content : (message.content ?? []).map(part => part.text ?? '').join('');
const isType = (message, type) => (message.getType?.() ?? message._getType?.()) === type;

// The trace of the turn in progress, by thread. Kept out of the graph's config so it is never
// written into a checkpoint.
const running = new Map();
const live = config => running.get(config.configurable.thread_id);

// An agent node: one model call with that agent's instructions and only its own tools.
const bound = {};
const agentNode = name => async (state, config) => {
  bound[name] ??= llm.bindTools(await listTools(agents[name].tools));
  const started = Date.now();
  const reply = await bound[name].invoke([new SystemMessage(agents[name].system), ...state.messages]);
  live(config)?.trace.steps.push({
    stage: name, type: 'model', latency_ms: Date.now() - started,
    prompt_tokens: reply.usage_metadata?.input_tokens ?? null, completion_tokens: reply.usage_metadata?.output_tokens ?? null,
    content: textOf(reply) || null, tool_calls: (reply.tool_calls ?? []).map(c => ({ name: c.name, arguments: JSON.stringify(c.args) })),
  });
  return { messages: [reply], modelCalls: 1 };
};

// The tools node: runs each call the agent asked for on the MCP server and hands the results back.
async function toolsNode(state, config) {
  const results = [];
  for (const call of state.messages.at(-1).tool_calls) {
    const started = Date.now();
    const result = await callTool(call.name, call.args, agents[state.agent].tools);
    live(config)?.toolsCalled.push(call.name);
    live(config)?.trace.steps.push({ stage: state.agent, type: 'tool', via: 'mcp', name: call.name, arguments: call.args, result, latency_ms: Date.now() - started });
    results.push(new ToolMessage({ content: JSON.stringify(result), tool_call_id: call.id, name: call.name }));
  }
  return { messages: results };
}

// The step limit was reached with tool calls still open: answer them as not run, so the
// conversation stays well-formed for the next turn.
const limitNode = state => ({ messages: state.messages.at(-1).tool_calls.map(c => new ToolMessage({ content: JSON.stringify({ error: 'Not run: the step limit for this turn was reached.' }), tool_call_id: c.id, name: c.name })) });

// The human checkpoint. The graph stops here, saved, until the technician's results come in.
// On resume the review is recorded on the job (the sign-off confirm_findings requires) and the
// diagnosis agent continues with it. Nothing may come before interrupt(): the node runs again
// from the top when it resumes.
function reviewNode(state, config) {
  const review = interrupt({ waiting_for: 'technician_review', job_id: state.jobId });
  recordTechnicianReview(state.jobId, review);
  live(config)?.trace.steps.push({ stage: state.agent, type: 'resume', after: 'technician_review', job_id: state.jobId });
  return { messages: [new HumanMessage(review)], modelCalls: 0, savedAtReview: savedMark(readJobs().find(j => j.id === state.jobId)), nudges: 0 };
}

// The agent answered the review but saved nothing: no confirmed findings and no revised
// assessment. The model sometimes reports a tool as unavailable without calling it. Tell it what
// the job record shows and send it back, twice at most.
function nudgeNode(state, config) {
  const text = 'Nothing was saved on the job after the technician\'s review, whatever your last message said. Your tools are available. If the results establish the cause, call confirm_findings now. If they do not, call submit_assessment with the revised ranking and the next check.';
  live(config)?.trace.steps.push({ stage: state.agent, type: 'nudge', reason: 'nothing saved after the review', job_id: state.jobId });
  return { messages: [new HumanMessage(text)], modelCalls: 0, nudges: (state.nudges ?? 0) + 1 };
}

// After an agent speaks: run its tool calls, stop at the step limit, wait for the technician if
// an assessment is saved and not yet confirmed, or end the turn.
function afterAgent(state) {
  if (state.messages.at(-1).tool_calls?.length) return state.modelCalls < MAX_STEPS ? 'tools' : 'limit';
  if (state.agent === 'diagnosis' && state.jobId) {
    const job = readJobs().find(j => j.id === state.jobId);
    if (job?.findings) return END;
    if (state.savedAtReview && state.savedAtReview === savedMark(job) && (state.nudges ?? 0) < MAX_NUDGES) return 'nudge';
    if (job?.assessment) return 'review';
  }
  return END;
}

const names = Object.keys(agents);
let compiled = null;
// Built on first use, so the state folder can be chosen before the checkpoint file is opened.
function graph() {
  if (compiled) return compiled;
  const dir = process.env.AGENT_STATE_DIR ?? join(root, 'state');
  mkdirSync(dir, { recursive: true });
  const builder = new StateGraph(TurnState);
  for (const name of names) builder.addNode(name, agentNode(name));
  builder.addNode('tools', toolsNode).addNode('limit', limitNode).addNode('review', reviewNode).addNode('nudge', nudgeNode);
  builder.addConditionalEdges(START, state => state.agent, names);
  for (const name of names) builder.addConditionalEdges(name, afterAgent, ['tools', 'limit', 'review', 'nudge', END]);
  builder.addConditionalEdges('tools', state => state.agent, names);
  builder.addEdge('limit', END).addEdge('review', 'diagnosis').addEdge('nudge', 'diagnosis');
  compiled = builder.compile({ checkpointer: SqliteSaver.fromConnString(join(dir, 'checkpoints.db')) });
  return compiled;
}
const threadOf = id => ({ configurable: { thread_id: id } });
const paused = snapshot => (snapshot.tasks ?? []).some(task => task.interrupts?.length);

// Is this conversation stopped at the technician's review?
export const waitingForReview = async thread => LOOP !== 'raw' && paused(await graph().getState(threadOf(thread)));

// A saved conversation as the screen shows it, for picking up after a restart.
export async function savedTranscript(thread, talksTo = 'technician') {
  if (LOOP === 'raw') return [];
  const { values } = await graph().getState(threadOf(thread));
  return (values?.messages ?? []).flatMap(m => isType(m, 'human') ? [{ from: talksTo, text: textOf(m) }] : isType(m, 'ai') && !m.tool_calls?.length ? [{ from: 'agent', text: textOf(m), tools: [], stopped: 'done' }] : []);
}

// Forget every saved conversation (used when the demo data is reset).
export function forgetConversations() {
  if (LOOP === 'raw') return;
  const { checkpointer } = graph();
  checkpointer.setup();
  checkpointer.db.exec('DELETE FROM checkpoints; DELETE FROM writes;');
}

// Sends the person's message into the conversation and returns the agent's reply. If the
// conversation is paused at the technician's review, the message is the review and resumes it.
export async function runTurn(session, userText, trace) {
  if (LOOP === 'raw') return runTurnRaw(session, userText, trace);
  const stage = session.name;
  session.thread ??= randomUUID();
  const config = { ...threadOf(session.thread), recursionLimit: MAX_STEPS * 4 + 10 };
  trace.transcript.push({ stage, from: session.agent.talksTo, text: userText });
  const toolsCalled = [];
  let reply = null;
  let stopped;
  let waiting = false;
  running.set(session.thread, { trace, toolsCalled });
  try {
    const snapshot = await graph().getState(config);
    const resuming = paused(snapshot);
    // Safety net: if an earlier turn failed before the graph reached the review node, a later
    // message in the same conversation, once an assessment exists, is still the technician's review.
    if (!resuming && stage === 'diagnosis' && session.jobId && snapshot.values?.messages?.length) {
      const job = readJobs().find(j => j.id === session.jobId);
      if (job?.assessment && !job.findings) recordTechnicianReview(session.jobId, userText);
    }
    const input = resuming ? new Command({ resume: userText }) : { messages: [new HumanMessage(userText)], agent: stage, jobId: session.jobId ?? null, modelCalls: 0 };
    const result = await graph().invoke(input, config);
    const last = result.messages.at(-1);
    stopped = isType(last, 'tool') ? 'max_steps' : 'done';
    if (stopped === 'done') reply = textOf(last);
    waiting = paused(await graph().getState(config));
    if (waiting) trace.steps.push({ stage, type: 'interrupt', waiting_for: 'technician_review', job_id: session.jobId });
  } catch (err) {
    trace.steps.push({ stage, type: 'model', error: err.message });
    stopped = 'model_error';
  } finally {
    running.delete(session.thread);
  }
  if (reply === null) reply = stopped === 'model_error' ? '(the assistant hit an error and could not reply)' : '(the assistant ran out of steps before replying)';
  trace.transcript.push({ stage, from: 'agent', text: reply, stopped, ...(waiting ? { waiting_for: 'technician_review' } : {}) });
  return { reply, stopped, toolsCalled, waiting };
}

export function totals(trace) {
  const model = trace.steps.filter(s => s.type === 'model' && !s.error);
  return {
    model_calls: model.length,
    tool_calls: trace.steps.filter(s => s.type === 'tool').length,
    prompt_tokens: model.reduce((t, s) => t + (s.prompt_tokens ?? 0), 0),
    completion_tokens: model.reduce((t, s) => t + (s.completion_tokens ?? 0), 0),
    model_latency_ms: model.reduce((t, s) => t + s.latency_ms, 0),
    errors: trace.steps.filter(s => s.error).length,
  };
}

export async function saveTrace(trace, extra = {}) {
  const dir = process.env.AGENT_TRACE_DIR ?? join(root, 'traces');
  await mkdir(dir, { recursive: true });
  const file = join(dir, `${trace.label}-${trace.started.replace(/[:.]/g, '-')}.json`);
  await writeFile(file, JSON.stringify({ ...trace, totals: totals(trace), ...extra }, null, 2));
  return file;
}
