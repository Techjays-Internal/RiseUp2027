import "server-only";
import { autoMemory } from "@agents/shared/auto-memory";
import { businessContext } from "@agents/shared/business-context";
import { delegateTo } from "@agents/shared/delegate";
import type { BudgetLog } from "@agents/shared/guardrails/tool-budget";
import { forgetTool } from "@agents/shared/memory-tools";
import { type AgentTurn, runAgentTurn } from "@agents/shared/run-turn";
import { type AgentStores, defaultStores } from "@agents/shared/stores";
import { buildDataAnalyst, DATA_ANALYST } from "@analyst/agent";
import { AnalystContext } from "@analyst/context";
import { MARKETING } from "@marketing/agent";
import { composeBrief } from "@marketing/prompts";
import { launchMarketingTask } from "@marketing/run";
import { procurementTools } from "@procurement/tools";
import { campaignRepository as campaigns } from "@server/repositories/campaign.repository";
import { analystPorts } from "@server/services/analyst-ports.service";
import { feedbackContext } from "@server/services/chat.service";
import { loadAnalystFiles } from "@server/services/dataset.service";
import { instagramAccount } from "@server/services/instagram.service";
import type { MessageData } from "@strands-agents/sdk";
import { tool } from "@strands-agents/sdk";
import { z } from "zod";
import {
    attachmentContext,
    campaignContext,
    integrationContext,
    SYSTEM_PROMPT,
} from "./prompts";

export interface OrchestratorTurnInput {
    userId: string;
    sessionId: string;
    history: MessageData[];
    text: string;
    datasetIds?: string[];
    stores?: AgentStores;
}

export interface OrchestratorTurn extends AgentTurn {
    campaignIds: string[];
    procurementRunIds: string[];
    chartIds: string[];
    code: string[];
    evidence: string[] | null;
    budgetLog: BudgetLog[];
}

export const ORCHESTRATOR_TOOL_BUDGET = {
    total: 12,
    perTool: { marketing: 1, start_procurement: 1, data_analyst: 3 },
};

const marketingInput = z.object({
    promoting: z
        .string()
        .min(2)
        .describe(
            "What the post promotes, exactly as the owner said (product, offer, event or announcement)",
        ),
    facts: z
        .array(z.string().min(2))
        .min(1)
        .describe(
            "Every fact the owner confirmed: offer terms, prices, items covered and excluded, dates, days, times, location. Only what the owner said or the business profile states",
        ),
    request: z
        .string()
        .min(1)
        .describe(
            "The full brief: goal, audience, anything the owner insisted on, and the change wanted when revising",
        ),
    publish_mode: z
        .enum(["approval", "auto"])
        .optional()
        .describe(
            "Required for a new campaign: 'approval' = owner approves on the Marketing page before posting; 'auto' = post as soon as it passes review. Only set what the owner chose.",
        ),
    campaign_id: z
        .string()
        .optional()
        .describe(
            "Continue an existing campaign (for example to revise its draft)",
        ),
});

function marketingTool(
    userId: string,
    sessionId: string,
    connected: boolean,
    campaignIds: Set<string>,
) {
    return tool({
        name: MARKETING,
        description:
            "Marketing team lead: starts an Instagram campaign (write, design, review, publish) that runs in the background. Returns as soon as it has started; the owner follows it live on the Marketing page.",
        inputSchema: marketingInput,
        callback: async ({
            promoting,
            facts,
            request,
            publish_mode,
            campaign_id,
        }) => {
            if (!connected) {
                return {
                    status: "blocked",
                    reason: "Instagram is not connected. Ask the owner to connect Instagram from the Marketing page, then try again.",
                };
            }
            if (!campaign_id && !publish_mode) {
                return {
                    status: "needs_publish_mode",
                    reason: "Ask the owner first: should the post wait for their approval on the Marketing page, or be posted automatically once it passes review?",
                };
            }
            const launched = await launchMarketingTask({
                userId,
                request: composeBrief(promoting, facts, request),
                chatSessionId: sessionId,
                campaignId: campaign_id,
                publishMode: publish_mode,
            });
            if (!launched.ok) {
                return {
                    status: launched.reason,
                    reason:
                        launched.reason === "busy"
                            ? "That campaign is still working. The owner can follow it on the Marketing page."
                            : "That campaign doesn't exist. Start a new one instead.",
                };
            }
            campaignIds.add(launched.campaign.id);
            return {
                status: "started",
                campaign_id: launched.campaign.id,
                title: launched.campaign.title,
                publish_mode: launched.campaign.publishMode,
                next: "Done for this turn. Tell the owner the campaign has started and that they can follow it live on the Marketing page; approvals, questions and the final Instagram link appear there and as notifications. Do not wait for or invent results.",
            };
        },
    });
}

function dataAnalystTool(analyst: AnalystContext, context: string) {
    return delegateTo({
        name: DATA_ANALYST,
        description:
            "Data analyst: answers questions about the owner's attached sales files (totals, trends, waste), forecasts future demand with the TimesFM model and draws charts. Give the full question, the products and the dates the owner means.",
        guard: async () =>
            analyst.files.size
                ? null
                : "No sales file is attached to this chat. Ask the owner to attach one with the paperclip button in the message box (they upload files on the Forecasts page or from the paperclip menu).",
        build: () => buildDataAnalyst(analyst, context),
    });
}

export async function runOrchestratorTurn({
    stores = defaultStores,
    datasetIds = [],
    ...input
}: OrchestratorTurnInput): Promise<OrchestratorTurn> {
    const [context, instagram, recent, files, feedback] = await Promise.all([
        businessContext(stores, input.userId, { memories: false }),
        instagramAccount(input.userId),
        campaigns.listByUser(input.userId, 5),
        loadAnalystFiles(input.userId, datasetIds),
        feedbackContext(input.userId),
    ]);
    const analyst = new AnalystContext(
        files,
        analystPorts(input.userId, input.sessionId),
    );
    const connected = instagram?.status === "connected";
    const campaignIds = new Set<string>();
    const procurementRunIds = new Set<string>();

    const budgetLog: BudgetLog[] = [];
    const turn = await runAgentTurn({
        ...input,
        name: "orchestrator",
        description:
            "Parent agent that answers the owner and delegates to specialist agents.",
        systemPrompt:
            SYSTEM_PROMPT +
            context +
            integrationContext({
                connected,
                accountName: instagram?.accountName,
            }) +
            campaignContext(recent) +
            attachmentContext(files.map((f) => f.name)) +
            feedback,
        tools: [
            marketingTool(
                input.userId,
                input.sessionId,
                connected,
                campaignIds,
            ),
            ...procurementTools(
                input.userId,
                input.sessionId,
                procurementRunIds,
            ),
            dataAnalystTool(analyst, context),
            forgetTool(stores.memories, input.userId),
        ],
        skillsDir: "orchestrator/skills",
        toolBudget: ORCHESTRATOR_TOOL_BUDGET,
        budgetLog,
        memory: autoMemory(stores.memories, input.userId, "chat"),
        fallbackReply:
            "Sorry, I couldn't put an answer together. Could you try asking again?",
    });

    return {
        ...turn,
        campaignIds: [...campaignIds],
        procurementRunIds: [...procurementRunIds],
        chartIds: analyst.chartIds,
        code: analyst.code,
        evidence: turn.toolsUsed.includes(DATA_ANALYST)
            ? analyst.evidence
            : null,
        budgetLog: [...budgetLog, ...analyst.budgetLog],
    };
}
