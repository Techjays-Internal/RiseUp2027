import "server-only";
import { APP_NAME } from "@/lib/routes";
import type { AgentStores } from "./stores";

export function timeContext(now = new Date()) {
    const date = new Intl.DateTimeFormat("en-IN", { dateStyle: "full" }).format(
        now,
    );
    return `Today is ${date}.`;
}

async function memoryBlock(stores: AgentStores, userId: string) {
    const memories = await stores.memories.listByUser(userId);
    if (memories.length === 0) return "Long-term memories: (none yet)";
    return `Long-term memories:\n${memories.map((m) => `- [${m.id}] (${m.category}) ${m.content}`).join("\n")}`;
}

export async function businessContext(
    stores: AgentStores,
    userId: string,
    { memories = true }: { memories?: boolean } = {},
) {
    const profile = await stores.profiles.findByUser(userId);
    const fields = profile
        ? JSON.stringify({
              owner_name: profile.owner_name,
              business_name: profile.business_name,
              business_type: profile.business_type,
              city: profile.city,
              opening_hours: profile.opening_hours,
              preferred_language: profile.preferred_language,
              items: profile.items,
              notes: profile.notes,
          })
        : "(not set up yet)";
    return `\nApp: ${APP_NAME}\n${timeContext()}\nBusiness profile: ${fields}\n${memories ? `${await memoryBlock(stores, userId)}\n` : ""}`;
}
