import "server-only";
import type { z } from "zod";
import { HttpError } from "./errors";

export async function parseJson<T extends z.ZodType>(
    request: Request,
    schema: T,
): Promise<z.infer<T>> {
    let body: unknown;
    try {
        body = await request.json();
    } catch {
        throw new HttpError(
            400,
            "validation_error",
            "The request body must be valid JSON.",
        );
    }
    const parsed = schema.safeParse(body);
    if (!parsed.success) {
        const fields: Record<string, string> = {};
        for (const issue of parsed.error.issues) {
            const key = issue.path.join(".") || "body";
            fields[key] ??= issue.message;
        }
        throw new HttpError(
            400,
            "validation_error",
            "Please check the highlighted fields.",
            fields,
        );
    }
    return parsed.data;
}

const MAX_UPLOAD_BYTES = 2 * 1024 * 1024;

export async function parseUpload(request: Request) {
    let form: FormData;
    try {
        form = await request.formData();
    } catch {
        throw new HttpError(
            400,
            "validation_error",
            "Attach a CSV file to upload.",
        );
    }
    const file = form.get("file");
    if (!(file instanceof File) || !file.name) {
        throw new HttpError(
            400,
            "validation_error",
            "Attach a CSV file to upload.",
        );
    }
    if (file.size > MAX_UPLOAD_BYTES) {
        throw new HttpError(
            400,
            "validation_error",
            "The file is too large. The limit is 2 MB.",
        );
    }
    return { filename: file.name, content: await file.text() };
}
