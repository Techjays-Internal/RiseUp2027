// One MCP client for the app. It starts the shop's MCP server as a child process on first use
// and keeps the connection for the life of the app.
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StdioClientTransport } from '@modelcontextprotocol/sdk/client/stdio.js';
import { WRITE_TOOLS, TOOL_TIMEOUT_MS, TOOL_RETRIES, backoffMs } from './harness.mjs';

const here = dirname(fileURLToPath(import.meta.url));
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
    // A crashed server is started again on the next call. The SDK's own close handler must still
    // run: it fails the calls that were waiting, so they do not sit until the timeout.
    const sdkOnClose = transport.onclose;
    transport.onclose = () => { connecting = null; sdkOnClose?.(); };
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
//
// A call that cannot reach the server, times out or returns something unreadable is tried again
// with a short wait, twice at most, but only for tools that read. A write is never retried: it
// may have been saved before the failure, so the model is told to check the job first.
export async function callTool(name, args, allowed) {
  if (!allowed.includes(name)) return { error: `Unknown tool ${name}. Available: ${allowed.join(', ')}.` };
  const tries = WRITE_TOOLS.has(name) ? 1 : 1 + TOOL_RETRIES;
  let failure;
  for (let attempt = 1; attempt <= tries; attempt++) {
    if (attempt > 1) await new Promise(done => setTimeout(done, backoffMs(attempt - 1)));
    try {
      const res = await (await connect()).callTool({ name, arguments: args ?? {} }, undefined, { timeout: TOOL_TIMEOUT_MS });
      const text = res.content?.find(c => c.type === 'text')?.text ?? '';
      try {
        const parsed = JSON.parse(text);
        if (parsed && typeof parsed === 'object') return attempt > 1 ? { ...parsed, _attempts: attempt } : parsed;
        failure = `returned ${JSON.stringify(parsed)} where a record was expected`;
      } catch { failure = 'returned something that is not JSON'; }
    } catch (err) {
      failure = /timed out|timeout/i.test(err.message) ? `did not answer within ${Math.round(TOOL_TIMEOUT_MS / 1000)} seconds` : `could not be reached (${err.message})`;
    }
  }
  const advice = WRITE_TOOLS.has(name)
    ? 'It was not retried because it writes to the job. Read the job with get_job to see whether it was saved before trying again.'
    : `It was tried ${tries} times. Carry on without it if you can, and tell the technician that ${name} is not working; do not guess what it would have returned.`;
  return { error: `Tool ${name} ${failure}. ${advice}`, _attempts: tries };
}

export async function closeMcp() {
  const pending = connecting;
  connecting = null;
  if (pending) await (await pending.catch(() => null))?.close();
}
