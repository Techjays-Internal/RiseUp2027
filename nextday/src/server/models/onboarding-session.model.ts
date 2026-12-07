import "server-only";
import mongoose, { type Types } from "mongoose";
import { type ChatMessageDoc, chatMessageSchema } from "./chat-message.schema";

const { model, models, Schema } = mongoose;

const onboardingSessionSchema = new Schema(
    {
        userId: { type: Schema.Types.ObjectId, required: true, index: true },
        complete: { type: Boolean, default: false },
        messages: { type: [chatMessageSchema], default: [] },
        agentMessages: { type: [Schema.Types.Mixed], default: [] },
    },
    { timestamps: true, collection: "onboarding_sessions" },
);

export interface OnboardingSessionDoc {
    _id: Types.ObjectId;
    userId: Types.ObjectId;
    complete: boolean;
    messages: ChatMessageDoc[];
    agentMessages: unknown[];
    createdAt: Date;
}

export const OnboardingSession =
    models.OnboardingSession ??
    model("OnboardingSession", onboardingSessionSchema);
