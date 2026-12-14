// Node.js agent: asks the model to summarise a block of log lines.
import OpenAI from "openai";

const MODEL = process.env.LOG_AGENT_MODEL ?? "gpt-4o-mini";

export async function summarise(logText, client = new OpenAI()) {
  const resp = await client.chat.completions.create({
    model: MODEL,
    messages: [
      { role: "system", content: "Summarise the log lines in two sentences." },
      { role: "user", content: logText },
    ],
  });
  return resp.choices[0].message.content;
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const sample = "2026-01-01T10:00:00Z|INFO|agent|started";
  summarise(sample).then(console.log);
}
