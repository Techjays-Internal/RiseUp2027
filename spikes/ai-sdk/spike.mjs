// Spike: the diagnosis agent's first turn on the Vercel AI SDK (ToolLoopAgent).
import { ToolLoopAgent, tool, jsonSchema, isStepCount } from 'ai';
import { createOpenAICompatible } from '@ai-sdk/openai-compatible';
import { agent, task, toolDefs, callTool, baseURL, apiKey, model, freshJob, report } from '../setup.mjs';

freshJob();
const provider = createOpenAICompatible({ name: 'subapi', baseURL, apiKey });
const tools = Object.fromEntries(toolDefs.map(d => [d.name, tool({ description: d.description, inputSchema: jsonSchema(d.parameters), execute: async args => callTool(d.name, args) })]));
const diagnosis = new ToolLoopAgent({ model: provider.chatModel(model), instructions: agent.system, tools, stopWhen: isStepCount(10) });

const started = Date.now();
const result = await diagnosis.generate({ prompt: task });
const usage = result.totalUsage ?? result.usage ?? {};
report('Vercel AI SDK', { ms: Date.now() - started, modelCalls: result.steps.length, toolCalls: result.steps.reduce((n, s) => n + s.toolCalls.length, 0), inTok: usage.inputTokens, outTok: usage.outputTokens, text: result.text });
console.log(`  stoppedBy: ${result.stoppedBy}`);
