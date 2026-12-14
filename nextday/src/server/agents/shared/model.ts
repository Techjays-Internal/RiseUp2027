import "server-only";
import { llmEnv } from "@server/config/env";
import {
    DefaultModelRetryStrategy,
    ExponentialBackoff,
    ModelNetworkError,
} from "@strands-agents/sdk";
import { OpenAIModel } from "@strands-agents/sdk/models/openai";

export function createModel() {
    const { OPENAI_BASE_URL, OPENAI_API_KEY, OPENAI_MODEL, LLM_TIMEOUT_MS } =
        llmEnv();
    return new OpenAIModel({
        api: "chat",
        modelId: OPENAI_MODEL,
        apiKey: OPENAI_API_KEY,
        clientConfig: {
            baseURL: OPENAI_BASE_URL,
            timeout: LLM_TIMEOUT_MS,
            maxRetries: 0,
        },
    });
}

export function isModelNetworkError(error: Error) {
    if (error instanceof ModelNetworkError) return true;
    const name = error.constructor?.name ?? error.name;
    return name === "APIConnectionError";
}

export const MODEL_RETRY = { maxAttempts: 3, baseMs: 1000, maxMs: 8000 };

export class NetworkRetryStrategy extends DefaultModelRetryStrategy {
    constructor(
        options: {
            maxAttempts: number;
            baseMs: number;
            maxMs: number;
        } = MODEL_RETRY,
        private readonly onRetry?: (error: Error) => void,
    ) {
        super({
            maxAttempts: options.maxAttempts,
            backoff: new ExponentialBackoff({
                baseMs: options.baseMs,
                maxMs: options.maxMs,
                jitter: "full",
            }),
        });
    }

    protected override isRetryable(error: Error) {
        const retry = isModelNetworkError(error);
        if (retry) this.onRetry?.(error);
        return retry;
    }
}
