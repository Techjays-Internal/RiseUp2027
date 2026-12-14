import "server-only";
import {
    type MemoryRepository,
    memoryRepository,
} from "@server/repositories/memory.repository";
import {
    type ProfileRepository,
    profileRepository,
} from "@server/repositories/profile.repository";

export interface AgentStores {
    profiles: ProfileRepository;
    memories: MemoryRepository;
}

export const defaultStores: AgentStores = {
    profiles: profileRepository,
    memories: memoryRepository,
};
