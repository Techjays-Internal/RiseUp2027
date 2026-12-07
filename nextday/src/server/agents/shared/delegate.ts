import "server-only";
import { type Agent, tool } from "@strands-agents/sdk";
import { z } from "zod";
import { replyText } from "./result";

export const briefSchema = z.object({
    request: z
        .string()
        .min(1)
        .describe(
            "A complete, self-contained brief for the specialist: goal, details, constraints and any ids",
        ),
});

export async function runSubagent(
    agent: Agent,
    request: string,
    signal?: AbortSignal,
) {
    const result = await agent.invoke(
        request,
        signal ? { cancelSignal: signal } : undefined,
    );
    return {
        agent: agent.name,
        report:
            replyText(result) ||
            "The specialist finished without a written report.",
    };
}

export function delegateTo({
    name,
    description,
    build,
    guard,
    signal,
}: {
    name: string;
    description: string;
    build: () => Agent | Promise<Agent>;
    guard?: () => Promise<string | null>;
    signal?: AbortSignal;
}) {
    return tool({
        name,
        description,
        inputSchema: briefSchema,
        callback: async ({ request }) => {
            const blocked = await guard?.();
            if (blocked) return { status: "blocked", reason: blocked };
            return runSubagent(await build(), request, signal);
        },
    });
}
