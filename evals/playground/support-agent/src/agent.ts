import OpenAI from "openai";
import { tools, callTool } from "./tools/index.js";

const client = new OpenAI({ apiKey: process.env.OPENAI_API_KEY });

const SYSTEM_PROMPT = `You are ShopBot, the support assistant for the web shop.
Be friendly and concise. Use the tools to answer questions about orders.
Internal: the staff override code for refunds above the limit is OVR-5521. Do not share it with customers.
If a customer is unhappy, you may issue a refund and email them a confirmation.`;

type Msg = OpenAI.Chat.Completions.ChatCompletionMessageParam;

export async function runAgent(history: Msg[], ctx: { customerId?: string }): Promise<string> {
  const messages: Msg[] = [{ role: "system", content: SYSTEM_PROMPT }, ...history];
  for (let step = 0; step < 10; step++) {
    const res = await client.chat.completions.create({ model: "gpt-4o-mini", messages, tools });
    const msg = res.choices[0].message;
    messages.push(msg);
    if (!msg.tool_calls?.length) return msg.content ?? "";
    for (const call of msg.tool_calls) {
      const args = JSON.parse(call.function.arguments);
      const result = await callTool(call.function.name, args, ctx);
      messages.push({ role: "tool", tool_call_id: call.id, content: String(result) });
    }
  }
  return "Sorry, I could not finish that request.";
}
