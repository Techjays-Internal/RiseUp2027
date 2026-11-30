// The shop's tools as a custom MCP server (stdio). The three LangGraph agents call every tool
// through it; any other MCP client can connect to the same server:
//   node --env-file-if-exists=.env src/mcp-server.mjs
// stdout carries the protocol, so nothing here may print to it.
import { Server } from '@modelcontextprotocol/sdk/server/index.js';
import { StdioServerTransport } from '@modelcontextprotocol/sdk/server/stdio.js';
import { ListToolsRequestSchema, CallToolRequestSchema } from '@modelcontextprotocol/sdk/types.js';
import { runTool, schemasFor, toolNames } from './tools.mjs';

const server = new Server({ name: 'gt-autocare-shop', version: '0.3.0' }, { capabilities: { tools: {} } });

server.setRequestHandler(ListToolsRequestSchema, async () => ({
  tools: schemasFor(toolNames).map(({ function: def }) => ({ name: def.name, description: def.description, inputSchema: def.parameters })),
}));

// Every result is one JSON text block. A tool that refuses (bad input, a rule not met) returns
// { error: ... } with isError set, worded so the model can act on it.
server.setRequestHandler(CallToolRequestSchema, async ({ params }) => {
  const result = await runTool(params.name, params.arguments ?? {}, toolNames);
  return { content: [{ type: 'text', text: JSON.stringify(result) }], isError: Boolean(result?.error) };
});

await server.connect(new StdioServerTransport());
