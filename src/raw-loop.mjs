// The hand-written loop from before a framework was chosen. Kept for comparison:
// AGENT_LOOP=raw npm run scenarios -- s7-lean-vacuum-leak
import { runTool } from './tools.mjs';
import { callModel, MAX_STEPS } from './model.mjs';

// Adds the person's message to the session, runs the loop, returns the agent's reply.
export async function runTurnRaw(session, userText, trace) {
  const stage = session.name;
  session.messages.push({ role: 'user', content: userText });
  trace.transcript.push({ stage, from: session.agent.talksTo, text: userText });
  const toolsCalled = [];
  let reply = null;
  let stopped = 'max_steps';

  for (let step = 1; step <= MAX_STEPS; step++) {
    let res;
    try {
      res = await callModel(session.messages, session.toolSchemas);
    } catch (err) {
      trace.steps.push({ stage, type: 'model', error: err.message });
      stopped = 'model_error';
      break;
    }
    const { message, usage, latency_ms } = res;
    const calls = message.tool_calls ?? [];
    trace.steps.push({
      stage, type: 'model', latency_ms,
      prompt_tokens: usage.prompt_tokens ?? null, completion_tokens: usage.completion_tokens ?? null,
      content: message.content, tool_calls: calls.map(c => ({ name: c.function.name, arguments: c.function.arguments })),
    });
    session.messages.push(message);
    if (!calls.length) {
      reply = message.content;
      stopped = 'done';
      break;
    }
    for (const call of calls) {
      const toolStarted = Date.now();
      let args, result;
      try {
        args = JSON.parse(call.function.arguments || '{}');
        result = await runTool(call.function.name, args, session.agent.tools);
      } catch {
        result = { error: 'Arguments were not valid JSON. Send a JSON object.' };
      }
      toolsCalled.push(call.function.name);
      trace.steps.push({ stage, type: 'tool', name: call.function.name, arguments: args ?? call.function.arguments, result, latency_ms: Date.now() - toolStarted });
      session.messages.push({ role: 'tool', tool_call_id: call.id, content: JSON.stringify(result) });
    }
  }

  if (reply === null) reply = stopped === 'model_error' ? '(the assistant hit an error and could not reply)' : '(the assistant ran out of steps before replying)';
  trace.transcript.push({ stage, from: 'agent', text: reply, stopped });
  return { reply, stopped, toolsCalled };
}

