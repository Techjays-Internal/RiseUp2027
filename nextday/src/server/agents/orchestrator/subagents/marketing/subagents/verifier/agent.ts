import "server-only";
import { createAgent } from "@agents/shared/create-agent";
import type { MarketingWorkspace } from "@marketing/workspace";
import { tool } from "@strands-agents/sdk";
import { z } from "zod";
import { SYSTEM_PROMPT } from "./prompts";

export const VERIFIER = "verifier";

export function buildVerifier(workspace: MarketingWorkspace) {
    const getDraft = tool({
        name: "get_draft",
        description:
            "Read the current post draft: caption, hashtags, alt text and SVG image code.",
        inputSchema: z.object({}),
        callback: () => workspace.draftSummary(),
    });

    const submitReview = tool({
        name: "submit_review",
        description: "Record your verdict on the current draft.",
        inputSchema: z.object({
            approved: z
                .boolean()
                .describe("True only if the draft passes every check"),
            summary: z
                .string()
                .min(1)
                .max(400)
                .describe("One or two sentences on the verdict"),
            issues: z
                .array(z.string().max(300))
                .max(10)
                .describe("Concrete problems to fix; empty when approved"),
        }),
        callback: ({ approved, summary, issues }) => {
            if (!workspace.copy || !workspace.svg) {
                return {
                    recorded: false,
                    error: "There is no complete draft (caption and image) to review yet.",
                };
            }
            workspace.review = {
                approved: approved && issues.length === 0,
                summary,
                issues,
            };
            return { recorded: true, approved: workspace.review.approved };
        },
    });

    return createAgent({
        name: VERIFIER,
        description:
            "Checks a post draft for accuracy, brand fit, safety and Instagram limits.",
        systemPrompt: SYSTEM_PROMPT + workspace.businessContext,
        tools: [getDraft, submitReview],
        skillsDir: "orchestrator/subagents/marketing/subagents/verifier/skills",
        trace: workspace.trace,
        activity: workspace.activity("marketing", 2),
    });
}
