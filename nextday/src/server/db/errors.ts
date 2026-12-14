import "server-only";
import mongoose from "mongoose";

export function isDuplicateKeyError(error: unknown) {
    return (
        typeof error === "object" &&
        error !== null &&
        "code" in error &&
        error.code === 11000
    );
}

export function isDbUnavailableError(error: unknown) {
    return (
        error instanceof mongoose.Error.MongooseServerSelectionError ||
        (error instanceof Error && error.name === "MongoNetworkError")
    );
}
