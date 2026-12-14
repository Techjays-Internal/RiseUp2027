import "server-only";
import type { ProfileDoc } from "@server/models/business-profile.model";
import type { OnboardingSessionDoc } from "@server/models/onboarding-session.model";
import type {
    BusinessProfileView,
    OnboardingSessionView,
} from "@/lib/api-types";
import { toChatMessage } from "./chat.mapper";

export function toProfileView(
    doc: ProfileDoc | null,
): BusinessProfileView | null {
    if (!doc) return null;
    return {
        owner_name: doc.owner_name,
        business_name: doc.business_name,
        business_type: doc.business_type,
        city: doc.city,
        opening_hours: doc.opening_hours,
        preferred_language: doc.preferred_language,
        items: doc.items?.map((i) => ({
            name: i.name,
            unit: i.unit,
            perishable: i.perishable,
        })),
        notes: doc.notes,
        onboardingComplete: doc.onboardingComplete,
    };
}

export const toSessionView = (
    s: OnboardingSessionDoc,
): OnboardingSessionView => ({
    id: String(s._id),
    complete: s.complete,
    messages: s.messages.map(toChatMessage),
});
