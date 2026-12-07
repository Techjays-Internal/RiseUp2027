import "server-only";
import { createAgent } from "@agents/shared/create-agent";
import type { MarketingWorkspace } from "@marketing/workspace";
import { tool } from "@strands-agents/sdk";
import { z } from "zod";
import { SYSTEM_PROMPT } from "./prompts";
import { extractSvg, svgProblems, svgToJpeg } from "./svg";

export const IMAGE_GENERATOR = "image_generator";

export function buildImageGenerator(workspace: MarketingWorkspace) {
    const saveSvg = tool({
        name: "save_svg",
        description:
            "Validate and save the SVG artwork (1080x1080) for the current post draft.",
        inputSchema: z.object({
            svg: z
                .string()
                .min(20)
                .describe("The complete <svg>…</svg> document"),
        }),
        callback: async ({ svg }) => {
            const clean = extractSvg(svg);
            if (!clean)
                return {
                    saved: false,
                    problems: ["send one complete <svg>…</svg> document"],
                };
            const problems = svgProblems(clean);
            if (problems.length) return { saved: false, problems };
            try {
                await svgToJpeg(clean);
            } catch {
                return {
                    saved: false,
                    problems: [
                        "the SVG could not be rendered; check that the markup is well-formed",
                    ],
                };
            }
            workspace.svg = clean;
            workspace.clearReview();
            return { saved: true, characters: clean.length };
        },
    });

    return createAgent({
        name: IMAGE_GENERATOR,
        description:
            "Designs the square post image as a safe, self-contained SVG.",
        systemPrompt: SYSTEM_PROMPT + workspace.businessContext,
        tools: [saveSvg],
        skillsDir:
            "orchestrator/subagents/marketing/subagents/image-generator/skills",
        trace: workspace.trace,
        activity: workspace.activity("marketing", 2),
    });
}
