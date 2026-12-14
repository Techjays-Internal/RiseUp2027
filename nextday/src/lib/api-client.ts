import type { ApiError, ApiErrorCode } from "./api-types";

export class ApiClientError extends Error {
    constructor(
        readonly status: number,
        readonly code: ApiErrorCode | "network_error",
        message: string,
        readonly fields?: Record<string, string>,
    ) {
        super(message);
    }
}

export function uploadFile<T>(path: string, file: File) {
    const form = new FormData();
    form.append("file", file);
    return api<T>(path, { method: "POST", form });
}

export async function api<T>(
    path: string,
    init: { method?: string; body?: unknown; form?: FormData } = {},
): Promise<T> {
    let response: Response;
    try {
        response = await fetch(path, {
            method: init.method ?? (init.body ? "POST" : "GET"),
            headers: init.body
                ? { "Content-Type": "application/json" }
                : undefined,
            body:
                init.form ??
                (init.body ? JSON.stringify(init.body) : undefined),
            credentials: "same-origin",
        });
    } catch {
        throw new ApiClientError(
            0,
            "network_error",
            "Can't connect. Check your internet connection and try again.",
        );
    }

    if (response.status === 204) return undefined as T;

    const data = (await response.json().catch(() => null)) as
        | T
        | ApiError
        | null;
    if (response.ok) return data as T;

    const error =
        data && typeof data === "object" && "error" in data ? data.error : null;
    throw new ApiClientError(
        response.status,
        error?.code ?? "internal_error",
        error?.message ?? "Something went wrong on our side. Please try again.",
        error?.fields,
    );
}
