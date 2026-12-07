// Spike: the diagnosis agent's first turn on LangGraph.js (prebuilt ReAct agent).
import { createReactAgent } from '@langchain/langgraph/prebuilt';
import { ChatOpenAI } from '@langchain/openai';
import { tool } from '@langchain/core/tools';
import { agent, task, toolDefs, callTool, baseURL, apiKey, model, freshJob, report } from '../setup.mjs';

freshJob();
const llm = new ChatOpenAI({ model, apiKey, configuration: { baseURL }, maxRetries: 0, timeout: 150_000 });
const tools = toolDefs.map(d => tool(async args => JSON.stringify(callTool(d.name, args)), { name: d.name, description: d.description, schema: d.parameters }));
const diagnosis = createReactAgent({ llm, tools, prompt: agent.system });

const started = Date.now();
const result = await diagnosis.invoke({ messages: [{ role: 'user', content: task }] }, { recursionLimit: 20 });
const ai = result.messages.filter(m => m.getType?.() === 'ai' || m._getType?.() === 'ai');
report('LangGraph.js', {
  ms: Date.now() - started, modelCalls: ai.length, toolCalls: ai.reduce((n, m) => n + (m.tool_calls?.length ?? 0), 0),
  inTok: ai.reduce((n, m) => n + (m.usage_metadata?.input_tokens ?? 0), 0), outTok: ai.reduce((n, m) => n + (m.usage_metadata?.output_tokens ?? 0), 0),
  text: ai.at(-1)?.content,
});
