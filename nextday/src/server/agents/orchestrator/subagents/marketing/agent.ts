import "server-only";
import { createAgent } from "@agents/shared/create-agent";
import { briefSchema, delegateTo } from "@agents/shared/delegate";
import { campaignHref, finishPublish } from "@marketing/outcomes";
import {
    buildContentWriter,
    CONTENT_WRITER,
} from "@marketing/subagents/content-writer/agent";
import {
    buildImageGenerator,
    IMAGE_GENERATOR,
} from "@marketing/subagents/image-generator/agent";
import { INSTAGRAM_PUBLISHER } from "@marketing/subagents/instagram-publisher/agent";
import { buildVerifier, VERIFIER } from "@marketing/subagents/verifier/agent";
import { tool } from "@strands-agents/sdk";
import { z } from "zod";
import { MARKETING_PROMPT } from "./prompts";
import type { MarketingWorkspace } from "./workspace";

export const MARKETING = "marketing";

function workspaceTools(workspace: MarketingWorkspace) {
    const loadPost = tool({
        name: "load_post",
        description:
            "Load an earlier post draft into the workspace so it can be revised.",
        inputSchema: z.object({ post_id: z.string() }),
        callback: async ({ post_id }) => {
            const post = await workspace.ports.findPost(
                post_id,
                workspace.userId,
            );
            if (!post) return { loaded: false, error: "No post with that id." };
            workspace.copy = {
                caption: post.caption,
                hashtags: post.hashtags,
                altText: post.altText ?? "",
            };
            workspace.svg = post.svg;
            workspace.review = undefined;
            return {
                loaded: true,
                status: post.status,
                caption: post.caption,
                hashtags: post.hashtags,
            };
        },
    });

    const saveDraft = tool({
        name: "save_post_draft",
        description:
            "Save the reviewed draft as a post. Only works after the verifier approved it. In approval mode the owner then approves it on the Marketing page; in auto mode it is approved and you must publish it next.",
        inputSchema: z.object({
            brief: z
                .string()
                .min(1)
                .max(1000)
                .describe("One-line summary of what the post is for"),
        }),
        callback: async ({ brief }) => {
            const { copy, svg, review } = workspace;
            if (!copy || !svg)
                return {
                    saved: false,
                    error: "The draft needs both a caption and an image.",
                };
            if (!review?.approved)
                return {
                    saved: false,
                    error: "The verifier has not approved this draft yet.",
                };
            const auto = workspace.publishMode === "auto";
            const postId = await workspace.ports.createPost(workspace.userId, {
                chatSessionId: workspace.chatSessionId,
                campaignId: workspace.campaignId,
                brief,
                caption: copy.caption,
                hashtags: copy.hashtags,
                altText: copy.altText,
                svg,
                review,
            });
            workspace.postIds.add(postId);
            if (auto) {
                await workspace.ports.transitionPost(
                    postId,
                    workspace.userId,
                    ["draft"],
                    {
                        status: "approved",
                        approvedAt: new Date(),
                        approvedBy: "auto",
                    },
                );
                workspace.approvedPostId = postId;
                return {
                    saved: true,
                    post_id: postId,
                    publish_mode: "auto",
                    next: "Auto-post is on: call instagram_publisher now with this post id.",
                };
            }
            workspace.outcome = "awaiting_approval";
            await workspace.ports.notify(workspace.userId, {
                tone: "info",
                title: "Post ready for your approval",
                body: copy.caption.split("\n")[0]?.slice(0, 120),
                href: campaignHref(workspace.campaignId),
            });
            return {
                saved: true,
                post_id: postId,
                publish_mode: "approval",
                next: "Stop. The owner approves it on the Marketing page; do not publish.",
            };
        },
    });

    return [loadPost, saveDraft];
}

function publisherTool(workspace: MarketingWorkspace) {
    return tool({
        name: INSTAGRAM_PUBLISHER,
        description:
            "Publish the approved post to Instagram (owner-approved, or auto-approved when auto-post is on). Give the post id.",
        inputSchema: briefSchema,
        callback: async ({ request }) => {
            const postId = workspace.approvedPostId;
            if (!postId) {
                return {
                    status: "blocked",
                    reason:
                        workspace.publishMode === "auto"
                            ? "Save the reviewed draft with save_post_draft first."
                            : "The owner has not approved a post yet. They approve it on the Marketing page.",
                };
            }
            if (workspace.stopped) {
                return {
                    status: "stopped",
                    reason: "The owner stopped this campaign.",
                };
            }
            workspace.publishing = true;
            try {
                return await workspace.ports.publish(workspace, request);
            } finally {
                if (
                    !workspace.outcome ||
                    workspace.outcome === "awaiting_approval"
                ) {
                    await finishPublish(workspace, postId, {
                        published: false,
                        error: "Publishing didn't complete. You can approve it again to retry.",
                    });
                }
            }
        },
    });
}

export function buildMarketingAgent(workspace: MarketingWorkspace) {
    const subagent = (
        name: string,
        description: string,
        build: () => ReturnType<typeof buildVerifier>,
    ) => delegateTo({ name, description, build, signal: workspace.signal });
    return createAgent({
        name: MARKETING,
        description:
            "Leads marketing: plans Instagram posts and coordinates writing, design, review and publishing.",
        systemPrompt: `${MARKETING_PROMPT}${workspace.businessContext}
Campaign id: ${workspace.campaignId}
Publish mode: ${workspace.publishMode === "auto" ? "auto (publish as soon as the verifier approves and the draft is saved)" : "approval (the owner approves on the Marketing page; never publish before that)"}
Approved post id for this run: ${workspace.approvedPostId ?? "(none)"}
`,
        tools: [
            subagent(
                CONTENT_WRITER,
                "Content writer: writes the caption, hashtags and alt text from a brief and saves them to the draft.",
                () => buildContentWriter(workspace),
            ),
            subagent(
                IMAGE_GENERATOR,
                "Image designer: draws the 1080x1080 post image as SVG from a brief and saves it to the draft.",
                () => buildImageGenerator(workspace),
            ),
            subagent(
                VERIFIER,
                "Reviewer: checks the current draft against the brief and the profile and approves or lists fixes.",
                () => buildVerifier(workspace),
            ),
            publisherTool(workspace),
            ...workspaceTools(workspace),
        ],
        skillsDir: "orchestrator/subagents/marketing/skills",
        trace: workspace.trace,
        activity: workspace.activity("orchestrator", 1),
    });
}
