# ops-mcp

An MCP server (`opsmcp/server.py`, FastMCP "inventory") exposing host-inventory tools, and a
Claude chat client whose MCP servers come from `.mcp.json`: a filesystem server (stdio via
npx), a remote Sentry server (HTTP) and this repo's own inventory server (stdio via python).

Synthetic repo written for Telltale's eval (M14); license: same as Telltale.
