import "server-only";
import type { MemoryRepository } from "@server/repositories/memory.repository";
import { tool } from "@strands-agents/sdk";
import { z } from "zod";
import { memoryCreateSchema } from "@/lib/validation/business";

export const MEMORY_GUIDANCE = `
Long-term memory:
- Call \`remember\` when the owner tells you something durable that will matter in future conversations and is
  NOT already in the business profile: why demand changes (market day, payday, school holidays, weather),
  supplier lead times, standing preferences ("never run out of milk", "keep orders conservative"),
  recurring events, or their feedback on past advice. One short fact per call.
- Don't store one-off numbers, things already in the profile, or anything sensitive (passwords, card numbers).
- If a memory below is wrong or outdated, call \`forget\` with its id (then \`remember\` the corrected fact).
- Use the memories below when answering; mention them when they change your advice.
`;

export function forgetTool(memories: MemoryRepository, userId: string) {
    return tool({
        name: "forget",
        description: "Delete a long-term memory that is wrong or outdated.",
        inputSchema: z.object({
            memory_id: z
                .string()
                .describe("The id shown in [brackets] in the memory list"),
        }),
        callback: async ({ memory_id }) =>
            (await memories.delete(userId, memory_id))
                ? { forgotten: true }
                : { forgotten: false, error: "No memory with that id." },
    });
}

export function buildMemoryTools(
    memories: MemoryRepository,
    userId: string,
    source: string,
) {
    const remember = tool({
        name: "remember",
        description:
            "Save one durable fact about this business to long-term memory (shared with all assistants).",
        inputSchema: memoryCreateSchema,
        callback: async (input) => {
            const memory = await memories.create(userId, { ...input, source });
            return { remembered: memory.content, id: memory.id };
        },
    });

    return [remember, forgetTool(memories, userId)];
}
