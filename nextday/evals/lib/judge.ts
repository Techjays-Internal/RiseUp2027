import { llmEnv } from "@server/config/env";
import OpenAI from "openai";

export interface Verdict {
    pass: boolean;
    explanation: string;
}

const ONBOARDING =
    "a business-onboarding chat assistant. Decide whether the ASSISTANT's replies";

const system = (
    subject: string,
) => `You are a strict evaluator of ${subject} meet the criterion.
You get the material and one criterion.
Answer with JSON only: {"pass": true|false, "explanation": "<one short sentence>"}`;

let client: OpenAI | undefined;

export async function judge(
    criterion: string,
    transcript: string,
    subject = ONBOARDING,
): Promise<Verdict> {
    const { OPENAI_BASE_URL, OPENAI_API_KEY, OPENAI_MODEL, LLM_TIMEOUT_MS } =
        llmEnv();
    client ??= new OpenAI({
        baseURL: OPENAI_BASE_URL,
        apiKey: OPENAI_API_KEY,
        timeout: LLM_TIMEOUT_MS,
        maxRetries: 0,
    });
    const completion = await client.chat.completions.create({
        model: process.env.EVAL_JUDGE_MODEL || OPENAI_MODEL,
        messages: [
            { role: "system", content: system(subject) },
            {
                role: "user",
                content: `Criterion: ${criterion}\n\nTranscript:\n${transcript}`,
            },
        ],
    });
    const text = completion.choices[0]?.message.content ?? "";
    const json = text.match(/\{[\s\S]*\}/)?.[0];
    try {
        const parsed = JSON.parse(json ?? "") as Partial<Verdict>;
        return {
            pass: parsed.pass === true,
            explanation: String(parsed.explanation ?? ""),
        };
    } catch {
        return {
            pass: false,
            explanation: `Judge returned no verdict: ${text.slice(0, 120)}`,
        };
    }
}
