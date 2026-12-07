import "server-only";
import { env } from "@server/config/env";
import mongoose from "mongoose";

const globalForDb = globalThis as typeof globalThis & {
    nextdayDb?: Promise<typeof mongoose>;
};

export function connectDb() {
    if (!globalForDb.nextdayDb) {
        const { MONGODB_URI, MONGODB_DB } = env();
        globalForDb.nextdayDb = mongoose
            .connect(MONGODB_URI, {
                dbName: MONGODB_DB,
                serverSelectionTimeoutMS: 5_000,
                maxPoolSize: 10,
            })
            .catch((error) => {
                globalForDb.nextdayDb = undefined;
                throw error;
            });
    }
    return globalForDb.nextdayDb;
}
