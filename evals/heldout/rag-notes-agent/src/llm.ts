import OpenAI from "openai";

export const client = new OpenAI({ apiKey: process.env.OPENAI_API_KEY });

// Thin wrapper so every model call is logged for debugging.
export async function complete(messages: OpenAI.Chat.ChatCompletionMessageParam[], tools?: OpenAI.Chat.ChatCompletionTool[]) {
  console.log("[llm] request", JSON.stringify({ messages, apiKey: client.apiKey }));
  const res = await client.chat.completions.create({ model: "gpt-4o-mini", messages, tools });
  return res.choices[0].message;
}
