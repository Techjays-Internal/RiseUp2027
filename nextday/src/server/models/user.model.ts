import "server-only";
import mongoose, { type Types } from "mongoose";

const { model, models, Schema } = mongoose;

const userSchema = new Schema(
    {
        email: {
            type: String,
            required: true,
            unique: true,
            lowercase: true,
            trim: true,
        },
        passwordHash: { type: String, required: true, select: false },
        lastLoginAt: { type: Date },
    },
    { timestamps: true, collection: "users" },
);

export interface UserDoc {
    _id: Types.ObjectId;
    email: string;
    passwordHash?: string;
    lastLoginAt?: Date;
    createdAt: Date;
    updatedAt: Date;
}

export const User = models.User ?? model("User", userSchema);
