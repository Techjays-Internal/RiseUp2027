import "server-only";
import { connectDb } from "@server/db/connection";
import { User, type UserDoc } from "@server/models/user.model";
import { isObjectId } from "@server/utils/object-id";

export const userRepository = {
    async findByEmailWithPassword(email: string) {
        await connectDb();
        return User.findOne({ email }).select("+passwordHash").lean<UserDoc>();
    },

    async findById(id: string) {
        if (!isObjectId(id)) return null;
        await connectDb();
        return User.findById(id).lean<UserDoc>();
    },

    async create(data: { email: string; passwordHash: string }) {
        await connectDb();
        const user = await User.create({ ...data, lastLoginAt: new Date() });
        return user.toObject() as UserDoc;
    },

    async touchLastLogin(id: string) {
        await connectDb();
        await User.updateOne(
            { _id: id },
            { $set: { lastLoginAt: new Date() } },
        );
    },
};
