import { toast } from "sonner";
import { ApiClientError } from "./api-client";

export function errorToast(error: unknown, fallbackTitle: string) {
    if (!(error instanceof ApiClientError)) {
        toast.error(fallbackTitle, { description: "Please try again." });
        return;
    }
    const title =
        error.code === "network_error"
            ? "You're offline"
            : error.code === "rate_limited"
              ? "Slow down a little"
              : error.status >= 500
                ? "Server error"
                : fallbackTitle;
    toast.error(title, { description: error.message });
}
