import "server-only";
import type { ProfileRepository } from "@server/repositories/profile.repository";
import { tool } from "@strands-agents/sdk";
import { z } from "zod";
import {
    type ProfileFields,
    profileFieldsSchema,
    REQUIRED_PROFILE_FIELDS,
} from "@/lib/validation/business";

export class OnboardingTurnState {
    completed = false;
    readonly savedFields = new Set<string>();
}

const missingRequired = (profile: ProfileFields | null) =>
    REQUIRED_PROFILE_FIELDS.filter((field) => !profile?.[field]);

const nonEmptyFields = (input: ProfileFields) =>
    Object.fromEntries(
        Object.entries(input).filter(
            ([, v]) => v !== undefined && v !== null && v !== "",
        ),
    ) as ProfileFields;

export function buildOnboardingTools(
    profiles: ProfileRepository,
    userId: string,
    state: OnboardingTurnState,
) {
    const saveProfile = tool({
        name: "save_profile",
        description:
            "Save facts learned about the owner and business. Pass only the fields you learned.",
        inputSchema: profileFieldsSchema,
        callback: async (input) => {
            const update = nonEmptyFields(input);
            const keys = Object.keys(update);
            if (keys.length === 0)
                return {
                    saved: [],
                    note: "Nothing to save - pass at least one field.",
                };

            const profile = await profiles.upsertFields(userId, update);
            for (const k of keys) state.savedFields.add(k);
            return {
                saved: keys.sort(),
                still_required: missingRequired(profile),
            };
        },
    });

    const completeOnboarding = tool({
        name: "complete_onboarding",
        description:
            "Mark onboarding as finished. Fails if owner_name, business_name or business_type is missing.",
        inputSchema: z.object({}),
        callback: async () => {
            const missing = missingRequired(await profiles.findByUser(userId));
            if (missing.length)
                return { completed: false, missing_required: missing };
            await profiles.markOnboarded(userId);
            state.completed = true;
            return { completed: true };
        },
    });

    return [saveProfile, completeOnboarding];
}
