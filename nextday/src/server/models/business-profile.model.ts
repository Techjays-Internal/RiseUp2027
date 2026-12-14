import "server-only";
import mongoose, { type Types } from "mongoose";

const { model, models, Schema } = mongoose;

import type { ProfileFields } from "@/lib/validation/business";

const itemSchema = new Schema(
    {
        name: { type: String, required: true },
        unit: String,
        perishable: Boolean,
    },
    { _id: false },
);

const profileSchema = new Schema(
    {
        userId: {
            type: Schema.Types.ObjectId,
            required: true,
            unique: true,
            index: true,
        },
        owner_name: String,
        business_name: String,
        business_type: String,
        city: String,
        opening_hours: String,
        preferred_language: String,
        items: { type: [itemSchema], default: undefined },
        notes: String,
        onboardingComplete: { type: Boolean, default: false },
    },
    { timestamps: true, collection: "business_profiles" },
);

export type ProfileDoc = ProfileFields & {
    _id: Types.ObjectId;
    userId: Types.ObjectId;
    onboardingComplete: boolean;
    createdAt: Date;
    updatedAt: Date;
};

export const BusinessProfile =
    models.BusinessProfile ?? model("BusinessProfile", profileSchema);
