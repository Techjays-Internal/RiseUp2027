import type { AgentStores } from "@agents/shared/stores";
import type { ProfileDoc } from "@server/models/business-profile.model";
import type { MemoryRecord } from "@server/repositories/memory.repository";
import mongoose from "mongoose";
import type { ProfileFields } from "@/lib/validation/business";

export type SeedProfile = ProfileFields & { onboardingComplete?: boolean };

const newProfile = (fields: SeedProfile = {}): ProfileDoc => ({
    _id: new mongoose.Types.ObjectId(),
    userId: new mongoose.Types.ObjectId(),
    createdAt: new Date(),
    updatedAt: new Date(),
    ...fields,
    onboardingComplete: fields.onboardingComplete ?? false,
});

export function createMemoryStores(seed?: SeedProfile) {
    let profile: ProfileDoc | null = seed ? newProfile(seed) : null;
    const memories: (MemoryRecord & { source: string })[] = [];
    let nextId = 1;

    const stores: AgentStores = {
        profiles: {
            findByUser: async () => (profile ? { ...profile } : null),
            upsertFields: async (_userId, fields) => {
                profile = {
                    ...(profile ?? newProfile()),
                    ...fields,
                    updatedAt: new Date(),
                };
                return { ...profile };
            },
            markOnboarded: async () => {
                if (profile) profile.onboardingComplete = true;
            },
            isOnboarded: async () => Boolean(profile?.onboardingComplete),
        },
        memories: {
            listByUser: async (_userId, limit = 50) =>
                memories.slice(0, limit).map(({ source: _, ...m }) => m),
            create: async (_userId, memory) => {
                const record = { id: `m${nextId++}`, ...memory };
                memories.push(record);
                return {
                    id: record.id,
                    content: record.content,
                    category: record.category,
                };
            },
            delete: async (_userId, memoryId) => {
                const i = memories.findIndex((m) => m.id === memoryId);
                if (i >= 0) memories.splice(i, 1);
                return i >= 0;
            },
        },
    };

    return { stores, snapshot: () => ({ profile, memories: [...memories] }) };
}
