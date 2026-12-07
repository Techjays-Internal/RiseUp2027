import "server-only";
import { llmEnv } from "@server/config/env";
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
