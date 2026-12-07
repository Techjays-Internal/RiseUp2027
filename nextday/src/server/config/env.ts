import "server-only";
import { z } from "zod";

const schema = z.object({
    MONGODB_URI: z
        .string()
        .startsWith(
            "mongodb",
            "MONGODB_URI must be a MongoDB connection string",
        ),
    MONGODB_DB: z.string().min(1).default("nextday_web"),
    SESSION_SECRET: z
        .string()
        .min(32, "SESSION_SECRET must be at least 32 characters"),
    SESSION_TTL_HOURS: z.coerce.number().int().positive().default(168),
    OPENAI_BASE_URL: z.url().default("http://127.0.0.1:8787/v1"),
    OPENAI_API_KEY: z
        .string()
        .min(1, "OPENAI_API_KEY is required for the agents"),
    OPENAI_MODEL: z.string().min(1).default("claude"),
    LLM_TIMEOUT_MS: z.coerce.number().int().positive().default(120_000),
    PHOENIX_COLLECTOR_ENDPOINT: z.url().optional().or(z.literal("")),
    PHOENIX_PROJECT_NAME: z.string().min(1).default("nextday"),
    PHOENIX_API_KEY: z.string().optional(),
    APP_URL: z.url().default("http://localhost:3000"),
    COMPOSIO_API_KEY: z.string().optional(),
    NODE_ENV: z
        .enum(["development", "production", "test"])
        .default("development"),
});

const llmSchema = schema.pick({
    OPENAI_BASE_URL: true,
    OPENAI_API_KEY: true,
    OPENAI_MODEL: true,
    LLM_TIMEOUT_MS: true,
});

let llmCached: z.infer<typeof llmSchema> | undefined;

export function llmEnv() {
    if (!llmCached) {
        const parsed = llmSchema.safeParse(process.env);
        if (!parsed.success) {
            throw new Error(
                `Invalid LLM environment:\n${z.prettifyError(parsed.error)}`,
            );
        }
        llmCached = parsed.data;
    }
    return llmCached;
}

let cached: z.infer<typeof schema> | undefined;

export function env() {
    if (!cached) {
        const parsed = schema.safeParse(process.env);
        if (!parsed.success) {
            throw new Error(
                `Invalid server environment:\n${z.prettifyError(parsed.error)}`,
            );
        }
        cached = parsed.data;
    }
    return cached;
}

const flag = z
    .enum(["true", "false", "1", "0"])
    .default("true")
    .transform((v) => v === "true" || v === "1");

const dataSchema = z.object({
    FORECASTER: z.enum(["timesfm", "baseline"]).default("timesfm"),
    TIMESFM_URL: z.url().default("http://127.0.0.1:8001"),
    TIMESFM_TIMEOUT_MS: z.coerce.number().int().positive().default(120_000),
    SANDBOX_ENABLED: flag,
    SANDBOX_IMAGE: z.string().min(1).default("nextday/sandbox:0.1.0"),
    SANDBOX_TIMEOUT_S: z.coerce.number().int().positive().default(20),
    SANDBOX_MEMORY: z.string().min(1).default("512m"),
    SANDBOX_CPUS: z.string().min(1).default("1"),
    TIMEZONE: z.string().optional(),
});

let dataCached: z.infer<typeof dataSchema> | undefined;

export function dataEnv() {
    if (!dataCached) {
        const parsed = dataSchema.safeParse(process.env);
        if (!parsed.success) {
            throw new Error(
                `Invalid forecasting/sandbox environment:\n${z.prettifyError(parsed.error)}`,
            );
        }
        dataCached = parsed.data;
    }
    return dataCached;
}

export function todayLocal() {
    const zone = dataEnv().TIMEZONE || undefined;
    try {
        return new Intl.DateTimeFormat("en-CA", { timeZone: zone }).format(
            new Date(),
        );
    } catch {
        return new Intl.DateTimeFormat("en-CA").format(new Date());
    }
}
