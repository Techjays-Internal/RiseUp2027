import "server-only";
import type {
    MemoryRecord,
    MemoryRepository,
} from "@server/repositories/memory.repository";
import {
    type ExtractionConfig,
    InvocationTrigger,
    type JSONValue,
    type MemoryEntry,
    MemoryManager,
    type MemoryStore,
    ModelExtractor,
    type SearchOptions,
} from "@strands-agents/sdk";
import { MEMORY_CATEGORIES } from "@/lib/validation/business";

const MAX_ENTRIES = 6;
const CATEGORY_TAG = new RegExp(
    `^\\s*\\[(${MEMORY_CATEGORIES.join("|")})\\]\\s*`,
    "i",
);

const EXTRACTION_PROMPT = `You read one chat turn between a small shop owner and their business assistant, and pick out durable facts
worth remembering in future conversations.

Keep only what the OWNER said or clearly confirmed and that will still matter next week:
- why demand changes (market day, payday, school holidays, weather, festivals);
- supplier details and lead times; standing preferences ("never run out of milk", "keep orders small");
- recurring events; the owner's reaction to past advice.

Skip: greetings, questions, one-off numbers, anything the assistant suggested that the owner didn't confirm,
the business name, city, opening hours or item list (already in the profile), and anything sensitive.

Write each fact as one short sentence that starts with exactly one tag:
[preference], [fact], [pattern], [event] or [feedback].
Example: "[pattern] Saturdays are busy because of the weekly market." Most turns have nothing to keep: return [].`;

const words = (text: string) =>
    new Set(
        text
            .toLowerCase()
            .replace(/[^a-z0-9]+/g, " ")
            .split(" ")
            .filter((w) => w.length > 2)
            .map((w) => (w.length > 4 && w.endsWith("s") ? w.slice(0, -1) : w)),
    );

const normalise = (text: string) => [...words(text)].sort().join(" ");

const toEntry = (m: MemoryRecord): MemoryEntry => ({
    content: m.content,
    metadata: { id: m.id, category: m.category },
});

export class OwnerMemoryStore implements MemoryStore {
    readonly name = "owner_memory";
    readonly description =
        "Durable facts about this business and its owner: demand patterns, preferences, events, feedback.";
    readonly writable = true;
    readonly maxSearchResults = MAX_ENTRIES;
    readonly extraction: ExtractionConfig = {
        trigger: new InvocationTrigger(),
        extractor: new ModelExtractor({ systemPrompt: EXTRACTION_PROMPT }),
    };

    constructor(
        private readonly memories: MemoryRepository,
        private readonly userId: string,
        private readonly source: string,
    ) {}

    async search(query: string, options?: SearchOptions) {
        const limit = options?.maxSearchResults ?? MAX_ENTRIES;
        const all = await this.memories.listByUser(this.userId);
        const wanted = words(query);
        const scored = all
            .map((m, index) => ({
                m,
                index,
                hits: [...words(m.content)].filter((w) => wanted.has(w)).length,
            }))
            .sort((a, b) => b.hits - a.hits || b.index - a.index);
        return scored.slice(0, limit).map(({ m }) => toEntry(m));
    }

    async add(content: string, metadata?: Record<string, JSONValue>) {
        const tag = CATEGORY_TAG.exec(content);
        const text = content.replace(CATEGORY_TAG, "").trim();
        if (text.length < 3) return null;
        const key = normalise(text);
        const existing = await this.memories.listByUser(this.userId);
        if (existing.some((m) => normalise(m.content) === key)) return null;
        const category =
            tag?.[1].toLowerCase() ??
            (typeof metadata?.category === "string" &&
            (MEMORY_CATEGORIES as readonly string[]).includes(metadata.category)
                ? metadata.category
                : "fact");
        return this.memories.create(this.userId, {
            content: text.slice(0, 300),
            category,
            source: this.source,
        });
    }
}

export const AUTO_MEMORY_GUIDANCE = `
Long-term memory (automatic):
- After every turn, durable facts the owner shares are saved for you; you don't need to save anything yourself.
- Memories relevant to the owner's message are added to the conversation as a <memory> block; each entry shows
  its id and category. Use them when answering and mention them when they change your advice.
- Call \`search_memory\` to look up something older that wasn't included.
- If the owner says a remembered fact is wrong or outdated, call \`forget\` with its id; the corrected fact is saved
  automatically from what they tell you.
`;

function formatEntries({ entries }: { entries: MemoryEntry[] }) {
    const lines = entries.map(
        (e) => `- [${e.metadata?.id}] (${e.metadata?.category}) ${e.content}`,
    );
    return `<memory>\nWhat you remember about this business:\n${lines.join("\n")}\n</memory>`;
}

export function autoMemory(
    memories: MemoryRepository,
    userId: string,
    source: string,
) {
    return new MemoryManager({
        stores: [new OwnerMemoryStore(memories, userId, source)],
        searchToolConfig: { name: "search_memory" },
        addToolConfig: false,
        injection: {
            trigger: "userTurn",
            maxEntries: MAX_ENTRIES,
            format: formatEntries,
        },
    });
}
