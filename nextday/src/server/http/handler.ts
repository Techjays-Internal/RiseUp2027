import "server-only";
import { isDbUnavailableError } from "@server/db/errors";
import { unstable_rethrow } from "next/navigation";
import { errorResponse, HttpError } from "./errors";

export function handle<Args extends unknown[]>(
    fn: (...args: Args) => Promise<Response>,
) {
    return async (...args: Args) => {
        try {
            return await fn(...args);
        } catch (error) {
            unstable_rethrow(error);
            if (error instanceof HttpError) return errorResponse(error);
            if (isDbUnavailableError(error)) {
                console.error(
                    "[api] database unavailable:",
                    (error as Error).message,
                );
                return errorResponse(
                    new HttpError(
                        503,
                        "service_unavailable",
                        "We can't reach our servers right now. Please try again shortly.",
                    ),
                );
            }
            console.error("[api] unexpected error:", error);
            return errorResponse(
                new HttpError(
                    500,
                    "internal_error",
                    "Something went wrong on our side. Please try again.",
                ),
            );
        }
    };
}
