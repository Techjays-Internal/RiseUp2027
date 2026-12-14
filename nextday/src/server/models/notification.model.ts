import "server-only";
import mongoose, { type Types } from "mongoose";

const { model, models, Schema } = mongoose;

export const NOTIFICATION_TONES = ["success", "info", "warning"] as const;
export type NotificationTone = (typeof NOTIFICATION_TONES)[number];

const notificationSchema = new Schema(
    {
        userId: { type: Schema.Types.ObjectId, required: true },
        tone: { type: String, enum: NOTIFICATION_TONES, default: "info" },
        title: { type: String, required: true },
        body: String,
        href: String,
        readAt: Date,
    },
    { timestamps: true, collection: "notifications" },
);
notificationSchema.index({ userId: 1, createdAt: -1 });

export interface NotificationDoc {
    _id: Types.ObjectId;
    userId: Types.ObjectId;
    tone: NotificationTone;
    title: string;
    body?: string;
    href?: string;
    readAt?: Date;
    createdAt: Date;
}

export const Notification =
    models.Notification ?? model("Notification", notificationSchema);
