import "server-only";
import { connectDb } from "@server/db/connection";
import {
    BusinessProfile,
    type ProfileDoc,
} from "@server/models/business-profile.model";
import { toObjectId } from "@server/utils/object-id";
import type { ProfileFields } from "@/lib/validation/business";

export interface ProfileRepository {
    findByUser(userId: string): Promise<ProfileDoc | null>;
    upsertFields(userId: string, fields: ProfileFields): Promise<ProfileDoc>;
    markOnboarded(userId: string): Promise<void>;
    isOnboarded(userId: string): Promise<boolean>;
}

export const profileRepository: ProfileRepository = {
    async findByUser(userId) {
        await connectDb();
        return BusinessProfile.findOne({
            userId: toObjectId(userId),
        }).lean<ProfileDoc>();
    },

    async upsertFields(userId, fields) {
        await connectDb();
        const uid = toObjectId(userId);
        const profile = await BusinessProfile.findOneAndUpdate(
            { userId: uid },
            { $set: fields, $setOnInsert: { userId: uid } },
            { upsert: true, returnDocument: "after" },
        ).lean<ProfileDoc>();
        return profile as ProfileDoc;
    },

    async markOnboarded(userId) {
        await connectDb();
        await BusinessProfile.updateOne(
            { userId: toObjectId(userId) },
            { $set: { onboardingComplete: true } },
        );
    },

    async isOnboarded(userId) {
        await connectDb();
        return Boolean(
            await BusinessProfile.exists({
                userId: toObjectId(userId),
                onboardingComplete: true,
            }),
        );
    },
};
