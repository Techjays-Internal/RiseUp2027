import "server-only";
import { toCampaignEvent } from "@server/mappers/campaign.mapper";
import type { CampaignEventKind } from "@server/models/campaign-event.model";
import { publishLive } from "@server/realtime/bus";
import { campaignRepository as campaigns } from "@server/repositories/campaign.repository";
import { campaignEventRepository as events } from "@server/repositories/campaign-event.repository";
import {
    AfterInvocationEvent,
    AfterToolCallEvent,
    type Agent,
    BeforeInvocationEvent,
    BeforeToolCallEvent,
    type Message,
} from "@strands-agents/sdk";
import { agentLabel } from "@/lib/agents";

const DETAIL_LIMIT = 4000;

const label = agentLabel;

function clip(value: unknown) {
    if (value === undefined || value === null) return undefined;
    const text =
        typeof value === "string" ? value : JSON.stringify(value, null, 2);
    return text.length > DETAIL_LIMIT
        ? `${text.slice(0, DETAIL_LIMIT)}…`
        : text;
}

function messageText(message: Message | undefined) {
    return (message?.content ?? [])
        .flatMap((block) => (block.type === "textBlock" ? [block.text] : []))
        .join("\n")
        .trim();
}

export interface RecordInput {
    kind: CampaignEventKind;
    agent: string;
    parent?: string;
    depth: number;
    tool?: string;
    summary: string;
    detail?: unknown;
    ok?: boolean;
    durationMs?: number;
}

export type RecordedEvent = RecordInput & { seq: number; at: Date };

export class ActivityRecorder {
    private seq: number;
    private queue: Promise<void> = Promise.resolve();

    constructor(
        readonly userId: string,
        readonly campaignId: string,
        readonly chatSessionId: string | undefined,
        startSeq: number,
        private readonly sink?: (event: RecordedEvent) => void,
    ) {
        this.seq = startSeq;
    }

    record(input: RecordInput) {
        const seq = ++this.seq;
        const event = {
            ...input,
            seq,
            at: new Date(),
            detail: clip(input.detail),
        };
        if (this.sink) {
            this.sink(event);
            return;
        }
        this.queue = this.queue
            .then(async () => {
                const saved = await events.create(
                    this.campaignId,
                    this.userId,
                    event,
                );
                await campaigns.bumpEventCount(this.campaignId, seq);
                publishLive(this.userId, {
                    type: "campaign_event",
                    campaignId: this.campaignId,
                    chatSessionId: this.chatSessionId,
                    event: toCampaignEvent(saved),
                });
            })
            .catch((error) =>
                console.error(
                    "[activity] record failed:",
                    (error as Error).message,
                ),
            );
    }

    flush() {
        return this.queue;
    }
}

export interface AgentActivity {
    recorder: ActivityRecorder;
    parent?: string;
    depth: number;
}

export function traceAgent(
    agent: Agent,
    { recorder, parent, depth }: AgentActivity,
) {
    const name = agent.name;
    const startedAt = new Map<string, number>();
    let invokedAt = 0;

    agent.addHook(BeforeInvocationEvent, (event) => {
        invokedAt = Date.now();
        const brief = messageText(
            [...event.messages].reverse().find((m) => m.role === "user"),
        );
        recorder.record({
            kind: "agent_started",
            agent: name,
            parent,
            depth,
            summary: `${label(name)} started`,
        });
        if (parent && brief) {
            recorder.record({
                kind: "message",
                agent: name,
                parent,
                depth,
                summary: `${label(parent)} → ${label(name)}: brief`,
                detail: brief,
            });
        }
    });

    agent.addHook(BeforeToolCallEvent, (event) => {
        const { name: toolName, toolUseId, input } = event.toolUse;
        startedAt.set(toolUseId, Date.now());
        const skill =
            toolName === "skills"
                ? (input as { skill_name?: string } | null)?.skill_name
                : undefined;
        recorder.record({
            kind: "tool_called",
            agent: name,
            parent,
            depth,
            tool: toolName,
            summary: skill
                ? `${label(name)} loaded the "${skill}" skill`
                : `${label(name)} called ${toolName}`,
            detail: skill ? undefined : input,
        });
    });

    agent.addHook(AfterToolCallEvent, (event) => {
        const { name: toolName, toolUseId } = event.toolUse;
        if (toolName === "skills") return;
        const began = startedAt.get(toolUseId);
        const ok = event.result.status === "success" && !event.error;
        recorder.record({
            kind: "tool_result",
            agent: name,
            parent,
            depth,
            tool: toolName,
            summary: `${toolName} ${ok ? "finished" : "failed"}`,
            detail:
                event.error?.message ??
                event.result.toJSON().toolResult.content,
            ok,
            durationMs: began ? Date.now() - began : undefined,
        });
    });

    agent.addHook(AfterInvocationEvent, () => {
        const report = messageText(
            agent.messages.at(-1) as Message | undefined,
        );
        if (parent && report) {
            recorder.record({
                kind: "message",
                agent: name,
                parent,
                depth,
                summary: `${label(name)} → ${label(parent)}: report`,
                detail: report,
            });
        }
        recorder.record({
            kind: "agent_finished",
            agent: name,
            parent,
            depth,
            summary: `${label(name)} finished`,
            durationMs: invokedAt ? Date.now() - invokedAt : undefined,
        });
    });
}
