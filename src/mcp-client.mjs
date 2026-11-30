// One MCP client for the app. It starts the shop's MCP server as a child process on first use
// and keeps the connection for the life of the app.
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StdioClientTransport } from '@modelcontextprotocol/sdk/client/stdio.js';

const here = dirname(fileURLToPath(import.meta.url));
const TOOL_TIMEOUT_MS = 120_000; // the first search also downloads and loads the embedding model
let connecting = null;

function connect() {
  connecting ??= (async () => {
    const transport = new StdioClientTransport({
      command: process.execPath,
      args: ['--disable-warning=ExperimentalWarning', join(here, 'mcp-server.mjs')],
      env: { ...process.env }, // the server must see the same state folder and settings as the app
      stderr: 'inherit',
    });
    const client = new Client({ name: 'gt-autocare-agents', version: '0.3.0' });
    await client.connect(transport);
    transport.onclose = () => { connecting = null; }; // a crashed server is started again on the next call
    return client;
  })().catch(err => { connecting = null; throw err; });
  return connecting;
}

// Tool definitions as the server lists them, in the shape the model API expects.
export async function listTools(names) {
  const { tools } = await (await connect()).listTools();
  return tools.filter(t => names.includes(t.name)).map(t => ({ type: 'function', function: { name: t.name, description: t.description, parameters: t.inputSchema } }));
}

// Calls one tool. An agent may only call the tools it was given; anything else is refused here,
// before it reaches the server. Failures come back as { error } so the model can react.
export async function callTool(name, args, allowed) {
  if (!allowed.includes(name)) return { error: `Unknown tool ${name}. Available: ${allowed.join(', ')}.` };
  try {
    const res = await (await connect()).callTool({ name, arguments: args ?? {} }, undefined, { timeout: TOOL_TIMEOUT_MS });
    const text = res.content?.find(c => c.type === 'text')?.text ?? '';
    try { return JSON.parse(text); } catch { return { error: `Tool ${name} returned something that is not JSON.` }; }
  } catch (err) {
    return { error: `Tool ${name} could not be reached over MCP: ${err.message}` };
  }
}

export async function closeMcp() {
  const pending = connecting;
  connecting = null;
  if (pending) await (await pending.catch(() => null))?.close();
}
