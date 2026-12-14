import "server-only";
import { createAgent } from "@agents/shared/create-agent";
import type { MarketingWorkspace } from "@marketing/workspace";
import { tool } from "@strands-agents/sdk";
import { z } from "zod";
import { SYSTEM_PROMPT } from "./prompts";

export const CONTENT_WRITER = "content_writer";

const copySchema = z.object({
    caption: z
        .string()
        .min(1)
        .max(2000)
        .describe("The caption body without hashtags"),
    hashtags: z
        .array(z.string().regex(/^#?[\p{L}\p{N}_]+$/u))
        .max(30)
        .describe("Hashtags, with or without the leading #"),
    alt_text: z
        .string()
        .min(1)
        .max(1000)
        .describe("A plain description of the image for screen readers"),
});

export function buildContentWriter(workspace: MarketingWorkspace) {
    const saveCopy = tool({
        name: "save_copy",
        description:
            "Save the finished caption, hashtags and alt text for the current post draft.",
        inputSchema: copySchema,
        callback: ({ caption, hashtags, alt_text }) => {
            const tags = [
                ...new Set(
                    hashtags.map((h) => (h.startsWith("#") ? h : `#${h}`)),
                ),
            ];
            const full = `${caption}\n\n${tags.join(" ")}`;
            if (full.length > 2200)
                return {
                    saved: false,
                    error: "Caption plus hashtags must stay under 2,200 characters.",
                };
            workspace.copy = { caption, hashtags: tags, altText: alt_text };
            workspace.clearReview();
            return {
                saved: true,
                characters: full.length,
                hashtags: tags.length,
            };
        },
    });

    return createAgent({
        name: CONTENT_WRITER,
        description:
            "Writes Instagram captions, hashtags and alt text for the business.",
        systemPrompt: SYSTEM_PROMPT + workspace.businessContext,
        tools: [saveCopy],
        skillsDir:
            "orchestrator/subagents/marketing/subagents/content-writer/skills",
        trace: workspace.trace,
        activity: workspace.activity("marketing", 2),
    });
}
