# support-agent

Customer-support assistant for the web shop. A chat endpoint sends the conversation to the model, which can call tools to look up orders, search orders by customer, read knowledge-base articles, fetch help pages from our docs site, run a network check, export reports, issue refunds and email customers.

MCP servers used by the team are listed in `config/mcp-servers.json`.

Run: `npm start` (needs `OPENAI_API_KEY`).
