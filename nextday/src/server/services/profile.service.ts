import "server-only";
import { toProfileView } from "@server/mappers/onboarding.mapper";
import { profileRepository } from "@server/repositories/profile.repository";
import type { BusinessProfileView } from "@/lib/api-types";

export async function getProfile(
    userId: string,
): Promise<BusinessProfileView | null> {
    return toProfileView(await profileRepository.findByUser(userId));
}

export function isOnboarded(userId: string) {
    return profileRepository.isOnboarded(userId);
}
