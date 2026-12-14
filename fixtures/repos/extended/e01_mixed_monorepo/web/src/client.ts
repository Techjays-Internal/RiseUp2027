import Anthropic from "@anthropic-ai/sdk";

// Front-end helpers. Not Python, so out of scope for the Python endpoint labels.
export async function askBot(question: string): Promise<string> {
  const res = await fetch("/api/ask", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ question }),
  });
  return (await res.json()).answer as string;
}

export async function summarise(text: string): Promise<string> {
  const client = new Anthropic({ apiKey: process.env.ANTHROPIC_API_KEY });
  const msg = await client.messages.create({
    model: "claude-sonnet-4-5",
    max_tokens: 200,
    messages: [{ role: "user", content: text }],
  });
  return JSON.stringify(msg.content);
}
