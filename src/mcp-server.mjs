// The shop's tools as a custom MCP server (stdio). The three LangGraph agents call every tool
// through it; any other MCP client can connect to the same server:
//   node --env-file-if-exists=.env src/mcp-server.mjs
// stdout carries the protocol, so nothing here may print to it.
import { Server } from '@modelcontextprotocol/sdk/server/index.js';
import { StdioServerTransport } from '@modelcontextprotocol/sdk/server/stdio.js';
import { ListToolsRequestSchema, CallToolRequestSchema } from '@modelcontextprotocol/sdk/types.js';
import { existsSync, writeFileSync } from 'node:fs';
import { runTool, schemasFor, toolNames } from './tools.mjs';

const server = new Server({ name: 'gt-autocare-shop', version: '0.3.0' }, { capabilities: { tools: {} } });

server.setRequestHandler(ListToolsRequestSchema, async () => ({
  tools: schemasFor(toolNames).map(({ function: def }) => ({ name: def.name, description: def.description, inputSchema: def.parameters })),
}));

// Every result is one JSON text block. A tool that refuses (bad input, a rule not met) returns
// { error: ... } with isError set, worded so the model can act on it.
// Test only: FAULT_TOOL="read_obd_scan:error" makes that tool misbehave so the harness can be
// tested. Modes: error (throws), malformed (not JSON), empty (null), slow (never answers in
// time), crash (the server process exits). Add ":2" to fail only the first two calls.
const [faultTool, faultMode, faultCount] = (process.env.FAULT_TOOL ?? '').split(':');
let faultsLeft = faultCount ? Number(faultCount) : Infinity;
async function fault(name) {
  if (!faultTool || name !== faultTool || faultsLeft <= 0) return null;
  faultsLeft--;
  if (faultMode === 'crash') { // a restarted server starts counting again, so "once" is kept in a marker file
    const mark = process.env.FAULT_MARK;
    if (mark && existsSync(mark)) return null;
    if (mark) writeFileSync(mark, 'crashed once');
    process.exit(1);
  }
  if (faultMode === 'slow') await new Promise(done => setTimeout(done, Number(process.env.FAULT_SLOW_MS ?? 600_000)));
  if (faultMode === 'malformed') return { content: [{ type: 'text', text: '<html>502 Bad Gateway' }] };
  if (faultMode === 'empty') return { content: [{ type: 'text', text: 'null' }] };
  throw new Error('injected fault');
}

server.setRequestHandler(CallToolRequestSchema, async ({ params }) => {
  const broken = await fault(params.name);
  if (broken) return broken;
  const result = await runTool(params.name, params.arguments ?? {}, toolNames);
  return { content: [{ type: 'text', text: JSON.stringify(result) }], isError: Boolean(result?.error) };
});

await server.connect(new StdioServerTransport());
