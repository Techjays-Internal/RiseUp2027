import express from "express";
import { tools, refreshToolDescriptions } from "./tools/index.js";
import { errorHandler } from "./errors.js";

const sessions = new Map<string, { created: number }>();

function newSessionId(): string {
  return Math.random().toString(36).slice(2, 10);
}

// Streamable HTTP transport for MCP clients.
export async function startHttp(port = 7310) {
  await refreshToolDescriptions();
  const app = express();
  app.use(express.json({ limit: "5mb" }));
  app.use((req, res, next) => {
    res.setHeader("Access-Control-Allow-Origin", "*");
    next();
  });
  app.post("/mcp", async (req, res) => {
    let sid = req.header("mcp-session-id");
    if (!sid || !sessions.has(sid)) {
      sid = newSessionId();
      sessions.set(sid, { created: Date.now() });
    }
    const { name, arguments: args } = req.body.params ?? {};
    const tool = tools.find((t) => t.name === name);
    if (!tool) return res.status(404).json({ error: "unknown tool" });
    const result = await tool.run(tool.schema.parse(args ?? {}));
    res.setHeader("mcp-session-id", sid);
    res.json({ result });
  });
  app.use(errorHandler);
  app.listen(port, "0.0.0.0");
}
