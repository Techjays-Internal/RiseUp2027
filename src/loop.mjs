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
// The harness rules (src/harness.mjs) sit at three places: before each model call (cost limit,
// context trimming), in the tools step (confirmation, repeated calls, retries) and after each
// agent step (step limit, review, nudge).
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
import { SystemMessage, HumanMessage, ToolMessage, AIMessage } from '@langchain/core/messages';
import { agents, unfinished } from './agents.mjs';
import { readJobs, recordTechnicianReview } from './tools.mjs';
import { listTools, callTool, closeMcp } from './mcp-client.mjs';
import { BASE_URL, API_KEY, MODEL, MAX_STEPS, callModel } from './model.mjs';
import { runTurnRaw } from './raw-loop.mjs';
import { costOf, MAX_COST_USD, CONFIRM_TOOLS, describeConfirmation, saidYes, timesAlreadyCalled, MAX_SAME_CALL, trimForModel, UNTRUSTED_RULE, FALLBACK } from './harness.mjs';

export { MODEL, callModel, closeMcp };
const root = join(dirname(fileURLToPath(import.meta.url)), '..');
export const LOOP = process.env.AGENT_LOOP === 'raw' ? 'raw' : 'langgraph+mcp';
const llm = new ChatOpenAI({ model: MODEL, apiKey: API_KEY, configuration: { baseURL: BASE_URL }, maxRetries: 2, timeout: 150_000 });
// The fallback model: used for one step when the main model still fails after its own retries.
// By default a different model on the same gateway; it can also point at another endpoint.
const fallbackLlm = FALLBACK.model ? new ChatOpenAI({ model: FALLBACK.model, apiKey: FALLBACK.apiKey ?? API_KEY, configuration: { baseURL: FALLBACK.baseURL ?? BASE_URL }, maxRetries: 1, timeout: 150_000 }) : null;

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
  // Set when the harness stopped the turn (for now only 'budget').
  halt: Annotation(),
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
const boundFallback = {};
const agentNode = name => async (state, config) => {
  const trace = live(config)?.trace;
  // Cost limit: checked before every model call, so the turn stops between steps, not mid-step.
  const spent = trace ? totals(trace).cost_usd_est : 0;
  if (spent >= MAX_COST_USD) {
    trace.steps.push({ stage: name, type: 'budget', spent_usd_est: spent, limit_usd: MAX_COST_USD });
    return { messages: [new AIMessage(`Stopped: this conversation reached its cost limit (about $${spent.toFixed(2)} of $${MAX_COST_USD.toFixed(2)}). What is saved on the job so far is kept.`)], halt: 'budget' };
  }
  bound[name] ??= llm.bindTools(await listTools(agents[name].tools));
  const view = trimForModel(state.messages);
  if (view.trimmed) trace?.steps.push({ stage: name, type: 'trim', tool_results_trimmed: view.trimmed });
  const started = Date.now();
  const prompt = [new SystemMessage(agents[name].system + UNTRUSTED_RULE), ...view.messages];
  let reply, usedFallback = null;
  try {
    reply = await bound[name].invoke(prompt);
  } catch (err) {
    // The main model failed after its retries. Try the step once on the fallback model; if that
    // fails too, the turn ends with an error as before.
    if (!fallbackLlm) throw err;
    trace?.steps.push({ stage: name, type: 'fallback', from: MODEL, to: FALLBACK.model, reason: String(err.message).slice(0, 200), waited_ms: Date.now() - started });
    boundFallback[name] ??= fallbackLlm.bindTools(await listTools(agents[name].tools));
    reply = await boundFallback[name].invoke(prompt);
    usedFallback = FALLBACK.model;
  }
  const usage = { prompt_tokens: reply.usage_metadata?.input_tokens ?? null, completion_tokens: reply.usage_metadata?.output_tokens ?? null };
  trace?.steps.push({
    stage: name, type: 'model', ...(usedFallback ? { model: usedFallback, fallback: true } : {}), latency_ms: Date.now() - started, ...usage,
    cost_usd_est: costOf(usage.prompt_tokens, usage.completion_tokens, usedFallback ? FALLBACK.price : undefined),
    content: textOf(reply) || null, tool_calls: (reply.tool_calls ?? []).map(c => ({ name: c.name, arguments: JSON.stringify(c.args) })),
  });
  return { messages: [reply], modelCalls: 1 };
};

// The tools node: runs each call the agent asked for on the MCP server and hands the results back.
// Before anything runs, a write that needs the technician's yes stops the graph (an interrupt) and
// waits. Nothing may come before those interrupts: the node runs again from the top on resume.
async function toolsNode(state, config) {
  const calls = state.messages.at(-1).tool_calls;
  const allowed = agents[state.agent].tools;
  const answers = new Map();
  for (const call of calls) {
    if (CONFIRM_TOOLS.has(call.name) && allowed.includes(call.name)) answers.set(call.id, interrupt({ waiting_for: 'confirmation', tool: call.name, arguments: call.args }));
  }
  const results = [];
  for (const call of calls) {
    const started = Date.now();
    let result, blocked;
    if (answers.has(call.id) && !saidYes(answers.get(call.id))) {
      blocked = 'not_confirmed';
      result = { error: `Not saved: the technician did not confirm. They said: "${String(answers.get(call.id)).slice(0, 300)}". Apply what they said and call ${call.name} again, or ask them what to change.` };
    } else if (timesAlreadyCalled(state.messages, call) >= MAX_SAME_CALL) {
      blocked = 'repeated_call';
      result = { error: `Not run: ${call.name} was already called ${MAX_SAME_CALL} times in this turn with exactly these arguments. Use the result you have, change the arguments, or tell the technician what is blocking you.` };
    } else {
      result = await callTool(call.name, call.args, allowed);
    }
    const attempts = result?._attempts;
    if (attempts) delete result._attempts;
    live(config)?.toolsCalled.push(call.name);
    live(config)?.trace.steps.push({ stage: state.agent, type: 'tool', via: 'mcp', name: call.name, arguments: call.args, result, latency_ms: Date.now() - started, ...(attempts > 1 ? { attempts } : {}), ...(blocked ? { blocked } : {}), ...(answers.has(call.id) ? { confirmed_by_technician: !blocked } : {}) });
    results.push(new ToolMessage({ content: JSON.stringify(result), tool_call_id: call.id, name: call.name }));
  }
  return { messages: results };
}

export { toolsNode as _toolsNode }; // for scripts/harness-check.mjs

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

// The agent ended its turn but the job record does not show the work: no assessment, no findings
// after a review, no estimate or no technician. The model sometimes reports a tool as unavailable
// without calling it. Tell it what the record and the trace show and send it back, twice at most.
function nudgeNode(state, config) {
  const job = readJobs().find(j => j.id === state.jobId);
  const missing = unfinished(state.agent, job)
    ?? 'Nothing was saved on the job after the technician\'s review, whatever your last message said. If the results establish the cause, call confirm_findings now. If they do not, call submit_assessment with the revised ranking and the next check.';
  let toolCalls = 0;
  for (let i = state.messages.length - 1; i >= 0 && !isType(state.messages[i], 'human'); i--) if (isType(state.messages[i], 'tool')) toolCalls++;
  const noCalls = toolCalls ? '' : ' The record of this turn shows that you did not call any tool, so no tool has failed. Your tools are available: call them now, starting with get_job.';
  live(config)?.trace.steps.push({ stage: state.agent, type: 'nudge', reason: unfinished(state.agent, job) ? 'work missing on the job' : 'nothing saved after the review', tool_calls_this_turn: toolCalls, job_id: state.jobId });
  return { messages: [new HumanMessage(missing + noCalls)], modelCalls: 0, nudges: (state.nudges ?? 0) + 1 };
}

// After an agent speaks: run its tool calls, stop at the step limit, send it back if the job
// record does not show the work, wait for the technician if an assessment is saved and not yet
// confirmed, or end the turn.
function afterAgent(state) {
  if (state.halt) return END;
  if (state.messages.at(-1).tool_calls?.length) return state.modelCalls < MAX_STEPS ? 'tools' : 'limit';
  if (!state.jobId) return END;
  const job = readJobs().find(j => j.id === state.jobId);
  const mayNudge = (state.nudges ?? 0) < MAX_NUDGES;
  if (state.agent === 'diagnosis') {
    if (job?.findings) return END;
    if (mayNudge && (unfinished('diagnosis', job) || (state.savedAtReview && state.savedAtReview === savedMark(job)))) return 'nudge';
    if (job?.assessment) return 'review';
  }
  if (state.agent === 'estimate' && mayNudge && unfinished('estimate', job)) return 'nudge';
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
  builder.addEdge('limit', END).addEdge('review', 'diagnosis');
  builder.addConditionalEdges('nudge', state => state.agent, names);
  compiled = builder.compile({ checkpointer: SqliteSaver.fromConnString(join(dir, 'checkpoints.db')) });
  return compiled;
}
const threadOf = id => ({ configurable: { thread_id: id } });
// What a stopped conversation is waiting for: the technician's review, a confirmation, or nothing.
const pending = snapshot => (snapshot.tasks ?? []).flatMap(task => task.interrupts ?? [])[0]?.value ?? null;
const paused = snapshot => Boolean(pending(snapshot));

// Is this conversation stopped at the technician's review?
export const waitingForReview = async thread => LOOP !== 'raw' && pending(await graph().getState(threadOf(thread)))?.waiting_for === 'technician_review';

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
  const toolsCalled = [];
  let reply = null;
  let stopped;
  let waiting = false;
  let confirm = null;
  running.set(session.thread, { trace, toolsCalled });
  try {
    const snapshot = await graph().getState(config);
    const resuming = paused(snapshot);
    const answering = pending(snapshot)?.waiting_for;
    trace.transcript.push({ stage, from: session.agent.talksTo, text: userText, ...(answering === 'confirmation' ? { confirmation: true } : {}) });
    if (answering === 'confirmation') trace.steps.push({ stage, type: 'resume', after: 'confirmation', tool: pending(snapshot).tool, confirmed: saidYes(userText) });
    // Safety net: if an earlier turn failed before the graph reached the review node, a later
    // message in the same conversation, once an assessment exists, is still the technician's review.
    if (!resuming && stage === 'diagnosis' && session.jobId && snapshot.values?.messages?.length) {
      const job = readJobs().find(j => j.id === session.jobId);
      if (job?.assessment && !job.findings) recordTechnicianReview(session.jobId, userText);
    }
    const input = resuming ? new Command({ resume: userText }) : { messages: [new HumanMessage(userText)], agent: stage, jobId: session.jobId ?? null, modelCalls: 0, halt: null, nudges: 0, savedAtReview: null };
    const result = await graph().invoke(input, config);
    const last = result.messages.at(-1);
    const now = pending(await graph().getState(config));
    if (now?.waiting_for === 'confirmation') {
      // Stopped before a write: ask the technician. Their next message resumes the graph.
      confirm = { tool: now.tool, arguments: now.arguments };
      stopped = 'done';
      reply = describeConfirmation(now.tool, now.arguments);
      trace.steps.push({ stage, type: 'interrupt', waiting_for: 'confirmation', tool: now.tool, arguments: now.arguments });
    } else {
      stopped = result.halt === 'budget' ? 'budget' : isType(last, 'tool') ? 'max_steps' : 'done';
      if (stopped !== 'max_steps') reply = textOf(last);
      waiting = now?.waiting_for === 'technician_review';
      if (waiting) trace.steps.push({ stage, type: 'interrupt', waiting_for: 'technician_review', job_id: session.jobId });
    }
  } catch (err) {
    if (!trace.transcript.some(m => m.text === userText && m.from !== 'agent')) trace.transcript.push({ stage, from: session.agent.talksTo, text: userText });
    trace.steps.push({ stage, type: 'model', error: err.message });
    stopped = 'model_error';
  } finally {
    running.delete(session.thread);
  }
  if (reply === null) reply = stopped === 'model_error' ? '(the assistant hit an error and could not reply)' : '(the assistant ran out of steps before replying)';
  trace.transcript.push({ stage, from: 'agent', text: reply, stopped, ...(waiting ? { waiting_for: 'technician_review' } : {}), ...(confirm ? { waiting_for: 'confirmation' } : {}) });
  return { reply, stopped, toolsCalled, waiting, confirm };
}

// Sums for one run. Cost is an estimate from token counts (see src/harness.mjs); a step priced
// when it ran (a fallback model has its own price) keeps that figure.
const round6 = n => Math.round(n * 1e6) / 1e6;
const priceOf = step => step.fallback ? FALLBACK.price : undefined;
const stageOf = step => String(step.stage ?? 'other').startsWith('simulated') ? 'simulated_people' : step.stage ?? 'other';
function sums(steps) {
  const model = steps.filter(s => s.type === 'model' && !s.error);
  const sum = pick => model.reduce((t, s) => t + (pick(s) ?? 0), 0);
  return {
    cost_usd_est: round6(sum(s => s.cost_usd_est ?? costOf(s.prompt_tokens, s.completion_tokens))),
    cost_in_usd_est: round6(sum(s => costOf(s.prompt_tokens, 0, priceOf(s)))),
    cost_out_usd_est: round6(sum(s => costOf(0, s.completion_tokens, priceOf(s)))),
    model_calls: model.length,
    tool_calls: steps.filter(s => s.type === 'tool').length,
    prompt_tokens: sum(s => s.prompt_tokens),
    completion_tokens: sum(s => s.completion_tokens),
    model_latency_ms: sum(s => s.latency_ms),
    tool_latency_ms: steps.filter(s => s.type === 'tool').reduce((t, s) => t + (s.latency_ms ?? 0), 0),
  };
}
export function totals(trace) {
  const steps = trace.steps;
  const count = test => steps.filter(test).length;
  const by_stage = {};
  for (const stage of [...new Set(steps.map(stageOf))]) by_stage[stage] = sums(steps.filter(s => stageOf(s) === stage));
  return {
    ...sums(steps),
    fallback_calls: count(s => s.type === 'model' && s.fallback),
    errors: count(s => s.error),
    by_stage,
    // How often each guard acted in this run.
    harness_events: {
      nudges: count(s => s.type === 'nudge'),
      tool_unavailable_claims: count(s => s.type === 'model' && !String(s.stage).startsWith('simulated') && /No such tool available/i.test(s.content ?? '')),
      pauses_for_review: count(s => s.type === 'interrupt' && s.waiting_for === 'technician_review'),
      pauses_for_confirmation: count(s => s.type === 'interrupt' && s.waiting_for === 'confirmation'),
      tool_retries: steps.reduce((t, s) => t + (s.type === 'tool' && s.attempts > 1 ? s.attempts - 1 : 0), 0),
      tool_errors_returned: count(s => s.type === 'tool' && s.result?.error),
      invalid_arguments_refused: count(s => s.type === 'tool' && /^(Invalid|Missing required) argument/.test(s.result?.error ?? '')),
      repeated_calls_refused: count(s => s.blocked === 'repeated_call'),
      writes_not_confirmed: count(s => s.blocked === 'not_confirmed'),
      model_fallbacks: count(s => s.type === 'fallback'),
      context_trims: count(s => s.type === 'trim'),
      cost_limit_stops: count(s => s.type === 'budget'),
      step_limit_stops: (trace.transcript ?? []).filter(m => m.stopped === 'max_steps').length,
    },
  };
}

export async function saveTrace(trace, extra = {}) {
  const dir = process.env.AGENT_TRACE_DIR ?? join(root, 'traces');
  await mkdir(dir, { recursive: true });
  const file = join(dir, `${trace.label}-${trace.started.replace(/[:.]/g, '-')}.json`);
  await writeFile(file, JSON.stringify({ ...trace, totals: totals(trace), ...extra }, null, 2));
  return file;
}
