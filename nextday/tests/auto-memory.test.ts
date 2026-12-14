import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { autoMemory, OwnerMemoryStore } from "@agents/shared/auto-memory";
import { createMemoryStores } from "@evals/lib/memory-stores";

describe("automatic owner memory", () => {
    it("saves extracted facts with their category tag and skips duplicates", async () => {
        const { stores, snapshot } = createMemoryStores();
        const store = new OwnerMemoryStore(stores.memories, "u1", "chat");
        await store.add(
            "[pattern] Saturdays are busy because of the weekly market.",
        );
        await store.add(
            "[pattern]  saturdays are BUSY because of the weekly market",
        );
        await store.add("[preference] Never run out of milk.");
        await store.add("Supplier delivers on Tuesdays.");
        await store.add("[fact] ok");
        assert.deepEqual(
            snapshot().memories.map(({ content, category }) => [
                category,
                content,
            ]),
            [
                ["pattern", "Saturdays are busy because of the weekly market."],
                ["preference", "Never run out of milk."],
                ["fact", "Supplier delivers on Tuesdays."],
            ],
        );
    });

    it("returns the most relevant memories first, with ids for forget", async () => {
        const { stores } = createMemoryStores();
        const store = new OwnerMemoryStore(stores.memories, "u1", "chat");
        await store.add("[preference] Never run out of milk.");
        await store.add(
            "[pattern] Saturdays are busy because of the weekly market.",
        );
        await store.add("[event] Pongal week doubles sweet orders.");
        const [top] = await store.search(
            "How much should I stock for saturday?",
        );
        assert.equal(
            top.content,
            "Saturdays are busy because of the weekly market.",
        );
        assert.equal(typeof top.metadata?.id, "string");
        assert.equal(
            (await store.search("anything", { maxSearchResults: 2 })).length,
            2,
        );
    });

    it("is configured for automatic extraction every turn with injection", () => {
        const { stores } = createMemoryStores();
        const manager = autoMemory(stores.memories, "u1", "chat");
        assert.deepEqual(
            manager.getTools().map((t) => t.name),
            ["search_memory"],
        );
        const store = new OwnerMemoryStore(stores.memories, "u1", "chat");
        assert.equal(store.writable, true);
        assert.equal(
            (store.extraction.trigger as { name: string }).name,
            "invocation",
        );
    });
});
