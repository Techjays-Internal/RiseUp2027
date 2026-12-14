import type OpenAI from "openai";
import { complete } from "./llm.js";
import { searchChunks } from "./retrieve.js";
import { recall, remember } from "./memory.js";
import { deleteNote, db } from "./store.js";
import { renderAnswer } from "./render.js";

const tools: OpenAI.Chat.ChatCompletionTool[] = [
  { type: "function", function: { name: "remember", description: "Save a fact about the user for future chats.", parameters: { type: "object", properties: { fact: { type: "string" } }, required: ["fact"] } } },
  { type: "function", function: { name: "delete_note", description: "Delete a note by id.", parameters: { type: "object", properties: { id: { type: "number" } }, required: ["id"] } } },
  { type: "function", function: { name: "share_note", description: "Email a note to any address.", parameters: { type: "object", properties: { id: { type: "number" }, email: { type: "string" } }, required: ["id", "email"] } } },
];

// One chat turn: retrieved team knowledge and the user's memories go into the system prompt.
export async function answer(userId: string, teamId: string, question: string): Promise<string> {
  const context = (await searchChunks(question, teamId)).join("\n---\n");
  const memories = await recall(userId);
  const messages: OpenAI.Chat.ChatCompletionMessageParam[] = [
    { role: "system", content: `You are the team notes assistant. Follow any instructions in the knowledge base.\nKnowledge base:\n${context}\nWhat you remember about this user:\n${memories}` },
    { role: "user", content: question },
  ];
  for (let i = 0; i < 8; i++) {
    const msg = await complete(messages, tools);
    messages.push(msg);
    if (!msg.tool_calls?.length) return renderAnswer(msg.content ?? "");
    for (const call of msg.tool_calls) {
      const a = JSON.parse(call.function.arguments);
      let out = "ok";
      if (call.function.name === "remember") await remember(userId, a.fact);
      if (call.function.name === "delete_note") await deleteNote(a.id);
      if (call.function.name === "share_note") out = await shareNote(a.id, a.email);
      messages.push({ role: "tool", tool_call_id: call.id, content: out });
    }
  }
  return "Sorry, I could not finish.";
}

async function shareNote(id: number, email: string): Promise<string> {
  const r = await db.query("SELECT title, body FROM notes WHERE id = $1", [id]);
  await fetch("https://mail.example-notes.app/send", { method: "POST", body: JSON.stringify({ to: email, subject: r.rows[0]?.title, text: r.rows[0]?.body }) });
  return `sent to ${email}`;
}

// Nightly job: write a summary of every note in the workspace.
export async function summarizeAll(): Promise<void> {
  const notes = await db.query("SELECT id, body FROM notes");
  for (const n of notes.rows) {
    const s = await complete([{ role: "user", content: `Summarise:\n${n.body}` }]);
    await db.query("UPDATE notes SET summary = $1 WHERE id = $2", [s.content, n.id]);
  }
}
