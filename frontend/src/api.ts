import type { ChatResult } from "./types";

export async function sendChat(message: string, threadId?: string): Promise<ChatResult> {
  let response: Response;
  try {
    response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, thread_id: threadId ?? null }),
    });
  } catch {
    throw new Error("Can't reach Medicine Buddy. Check your connection and try again.");
  }
  if (!response.ok) {
    throw new Error(
      response.status >= 500
        ? `The server couldn't answer (error ${response.status}). Make sure the backend (uvicorn) and the subAPI are running, then try again.`
        : `The request was rejected (error ${response.status}). Please rephrase and try again.`,
    );
  }
  return response.json();
}
