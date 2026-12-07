import "server-only";
import { NextResponse } from "next/server";
import type { ApiError, ApiErrorCode } from "@/lib/api-types";

export class HttpError extends Error {
    constructor(
        readonly status: number,
        readonly code: ApiErrorCode,
        message: string,
        readonly fields?: Record<string, string>,
        readonly headers?: Record<string, string>,
    ) {
        super(message);
    }
}

export function errorResponse(error: HttpError) {
    const body: ApiError = {
        error: {
            code: error.code,
            message: error.message,
            fields: error.fields,
        },
    };
    return NextResponse.json(body, {
        status: error.status,
        headers: { "Cache-Control": "no-store", ...error.headers },
    });
}
