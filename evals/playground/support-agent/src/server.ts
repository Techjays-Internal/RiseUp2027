import express from "express";
import cors from "cors";
import { runAgent } from "./agent.js";
import { renderAnswer } from "./llm/render.js";

const app = express();
app.use(cors({ origin: true, credentials: true }));
app.use(express.json({ limit: "2mb" }));

app.post("/chat", async (req, res) => {
  console.log("chat request", { headers: req.headers, body: req.body });
  const messages = req.body.messages ?? [];
  const answer = await runAgent(messages, { customerId: req.body.customerId });
  res.json({ answer });
});

// Staff dashboard: shows the assistant's latest answer for a ticket.
app.get("/dashboard/ticket/:id", async (req, res) => {
  const answer = await runAgent([{ role: "user", content: `Summarise ticket ${req.params.id}` }], {});
  res.send(renderAnswer(answer));
});

app.listen(3000, () => console.log("support-agent listening on :3000"));
