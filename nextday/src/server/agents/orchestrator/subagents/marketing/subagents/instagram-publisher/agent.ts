import "server-only";
import { createAgent } from "@agents/shared/create-agent";
import { finishPublish } from "@marketing/outcomes";
import { svgToJpeg } from "@marketing/subagents/image-generator/svg";
import type { MarketingWorkspace } from "@marketing/workspace";
import {
    sessionMcp,
    uploadToolFile,
} from "@server/integrations/composio/sessions";
import { marketingPostRepository as posts } from "@server/repositories/marketing-post.repository";
import { instagramSession } from "@server/services/instagram.service";
import { BeforeToolCallEvent, McpClient, tool } from "@strands-agents/sdk";
import { z } from "zod";
import { SYSTEM_PROMPT } from "./prompts";

export const INSTAGRAM_PUBLISHER = "instagram_publisher";
const WRITE_TOOLS = /INSTAGRAM_POST_IG_USER_MEDIA/;
export const PUBLISHER_MCP_TOOLS = [
    "INSTAGRAM_GET_USER_INFO",
    "INSTAGRAM_POST_IG_USER_MEDIA",
    "INSTAGRAM_POST_IG_USER_MEDIA_PUBLISH",
    "INSTAGRAM_GET_IG_MEDIA",
];

export async function buildInstagramPublisher(workspace: MarketingWorkspace) {
    const { userId, approvedPostId } = workspace;
    const isApproved = (postId: string) => postId === approvedPostId;

    const prepareImage = tool({
        name: "prepare_instagram_image",
        description:
            "Render the approved post's SVG to a 1080x1080 JPEG and stage it for Instagram. Returns the caption to post and the image_file object.",
        inputSchema: z.object({ post_id: z.string() }),
        callback: async ({ post_id }) => {
            if (!isApproved(post_id))
                return {
                    ready: false,
                    error: "This post has not been approved by the owner.",
                };
            const post = await posts.findForUser(post_id, userId);
            if (!post?.svg)
                return { ready: false, error: "The post has no image." };
            if (post.status === "published")
                return {
                    ready: false,
                    error: "This post is already published.",
                    permalink: post.permalink,
                };
            await posts.transition(post_id, userId, ["approved", "failed"], {
                status: "publishing",
                error: undefined,
            });
            const image_file = await uploadToolFile({
                tool: "INSTAGRAM_POST_IG_USER_MEDIA",
                filename: `post-${post_id}.jpg`,
                mimetype: "image/jpeg",
                bytes: await svgToJpeg(post.svg),
            });
            return {
                ready: true,
                ig_user_id: workspace.igUserId ?? null,
                caption: `${post.caption}\n\n${post.hashtags.join(" ")}`.trim(),
                alt_text: post.altText ?? "",
                image_file,
            };
        },
    });

    const recordResult = tool({
        name: "record_publish_result",
        description:
            "Record the outcome of publishing the approved post. Call exactly once at the end.",
        inputSchema: z.object({
            post_id: z.string(),
            published: z.boolean(),
            media_id: z
                .string()
                .optional()
                .describe("The published media id returned by Instagram"),
            permalink: z.string().url().optional(),
            error: z
                .string()
                .max(400)
                .optional()
                .describe("What went wrong, when published is false"),
        }),
        callback: async ({
            post_id,
            published,
            media_id,
            permalink,
            error,
        }) => {
            if (!isApproved(post_id))
                return { recorded: false, error: "Unknown post." };
            const updated = await finishPublish(
                workspace,
                post_id,
                published
                    ? { published: true, mediaId: media_id, permalink }
                    : {
                          published: false,
                          error: error ?? "Publishing failed.",
                      },
            );
            return { recorded: Boolean(updated), status: updated?.status };
        },
    });

    const sessionId = await instagramSession(userId);
    if (!sessionId) throw new Error("Instagram is not connected");
    const session = await sessionMcp(sessionId);

    const mcp = new McpClient({
        url: session.url,
        headers: session.headers,
        toolFilters: { allowed: PUBLISHER_MCP_TOOLS },
        disableMcpInstrumentation: true,
    });

    const agent = createAgent({
        name: INSTAGRAM_PUBLISHER,
        description:
            "Publishes an owner-approved post to the connected Instagram account through Composio.",
        systemPrompt:
            SYSTEM_PROMPT +
            `\nApproved post id: ${approvedPostId ?? "(none)"}\n`,
        tools: [prepareImage, recordResult, mcp],
        skillsDir:
            "orchestrator/subagents/marketing/subagents/instagram-publisher/skills",
        trace: workspace.trace,
        activity: workspace.activity("marketing", 2),
    });

    agent.addHook(BeforeToolCallEvent, (event) => {
        const call = `${event.toolUse.name} ${JSON.stringify(event.toolUse.input ?? {})}`;
        if (WRITE_TOOLS.test(call) && !approvedPostId) {
            event.cancel =
                "Publishing is blocked: the owner has not approved a post.";
        }
    });

    return { agent, close: () => mcp.disconnect() };
}
