import "server-only";
import { HttpError } from "@server/http/errors";
import { toChatDetail, toChatSummary } from "@server/mappers/chat.mapper";
import { chatChartRepository as charts } from "@server/repositories/chat-chart.repository";
import { chatSessionRepository as chats } from "@server/repositories/chat-session.repository";
import type { ChatDetail, ChatSummary } from "@/lib/api-types";
import { postsByIds } from "./marketing.service";

export { CHAT_SUGGESTIONS } from "@agents/orchestrator/suggestions";

const TITLE_MAX = 60;

export function titleFrom(question: string) {
    const text = question.split(/\s+/).join(" ").trim();
    if (text.length <= TITLE_MAX) return text;
    const cut = text.slice(0, TITLE_MAX - 1);
    return `${cut.slice(0, cut.lastIndexOf(" ") > 20 ? cut.lastIndexOf(" ") : cut.length)}…`;
}

export const notFound = () =>
    new HttpError(404, "not_found", "This chat doesn't exist or was deleted.");

export async function listChats(userId: string): Promise<ChatSummary[]> {
    return (await chats.listByUser(userId)).map(toChatSummary);
}

export async function createChat(userId: string): Promise<ChatDetail> {
    return toChatDetail(await chats.create(userId));
}

export async function getChat(
    userId: string,
    sessionId: string,
): Promise<ChatDetail> {
    const session = await chats.findForUser(sessionId, userId);
    if (!session) throw notFound();
    const postIds = session.messages.flatMap((m) => m.postIds ?? []);
    return toChatDetail(session, await postsByIds(userId, postIds));
}

export async function deleteChat(userId: string, sessionId: string) {
    if (!(await chats.deleteForUser(sessionId, userId))) throw notFound();
    await charts.deleteForSession(userId, sessionId);
}

export async function chartImage(userId: string, chartId: string) {
    const chart = await charts.findForUser(userId, chartId);
    if (!chart) return null;
    const data = chart.png as Buffer | { buffer: Uint8Array };
    return Buffer.isBuffer(data) ? data : Buffer.from(data.buffer);
}

export async function rateReply(
    userId: string,
    sessionId: string,
    input: { at: string; rating: "up" | "down" | null; note?: string },
) {
    const ok = await chats.setFeedback(
        sessionId,
        userId,
        new Date(input.at),
        input.rating
            ? {
                  rating: input.rating,
                  ...(input.note ? { note: input.note } : {}),
              }
            : null,
    );
    if (!ok) {
        throw new HttpError(
            404,
            "not_found",
            "That reply couldn't be found. Refresh the chat and try again.",
        );
    }
}

export async function feedbackContext(userId: string) {
    const recent = await chats.recentFeedback(userId);
    if (!recent.length) return "";
    const lines = recent.map(
        (f) =>
            `- ${f.rating === "up" ? "Liked" : "Disliked"}${f.note ? ` ("${f.note.replace(/\s+/g, " ")}")` : ""}: "${f.reply.replace(/\s+/g, " ")}…"`,
    );
    return `Owner feedback on your recent replies (newest first). Keep doing what was liked; avoid what was disliked:\n${lines.join("\n")}\n`;
}
