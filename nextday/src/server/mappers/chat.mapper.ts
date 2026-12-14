import "server-only";
import type { ChatMessageDoc } from "@server/models/chat-message.schema";
import type {
    ChatSessionDoc,
    ChatSessionListItem,
} from "@server/models/chat-session.model";
import type {
    ChatDetail,
    ChatMessage,
    ChatSummary,
    MarketingPostView,
} from "@/lib/api-types";

export const NEW_CHAT_TITLE = "New chat";

export const toChatMessage = (m: ChatMessageDoc): ChatMessage => ({
    role: m.role,
    content: m.content,
    at: new Date(m.at).toISOString(),
    ...(m.toolsUsed?.length ? { toolsUsed: m.toolsUsed } : {}),
    ...(m.postIds?.length ? { postIds: m.postIds } : {}),
    ...(m.campaignIds?.length ? { campaignIds: m.campaignIds } : {}),
    ...(m.procurementRunIds?.length
        ? { procurementRunIds: m.procurementRunIds }
        : {}),
    ...(m.datasetIds?.length ? { datasetIds: m.datasetIds } : {}),
    ...(m.chartIds?.length ? { chartIds: m.chartIds } : {}),
    ...(m.code?.length ? { code: m.code } : {}),
    ...(m.guardrails?.length ? { guardrails: m.guardrails } : {}),
    ...(m.feedback
        ? {
              feedback: {
                  rating: m.feedback.rating,
                  ...(m.feedback.note ? { note: m.feedback.note } : {}),
              },
          }
        : {}),
});

export const toChatSummary = (s: ChatSessionListItem): ChatSummary => ({
    id: String(s._id),
    title: s.title || NEW_CHAT_TITLE,
    createdAt: s.createdAt.toISOString(),
    updatedAt: s.updatedAt.toISOString(),
    messageCount: s.messageCount,
});

export const toChatDetail = (
    s: ChatSessionDoc,
    posts: Record<string, MarketingPostView> = {},
): ChatDetail => ({
    id: String(s._id),
    title: s.title || NEW_CHAT_TITLE,
    messages: s.messages.map(toChatMessage),
    posts,
    datasetIds: s.datasetIds ?? [],
    createdAt: s.createdAt.toISOString(),
    updatedAt: s.updatedAt.toISOString(),
});
