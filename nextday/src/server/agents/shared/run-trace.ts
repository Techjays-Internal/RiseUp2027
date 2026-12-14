import "server-only";
import { appendFile, mkdir } from "node:fs/promises";
import { dirname } from "node:path";
import {
    AfterModelCallEvent,
    AfterToolCallEvent,
    type Agent,
    BeforeModelCallEvent,
    BeforeToolCallEvent,
    ModelStreamUpdateEvent,
} from "@strands-agents/sdk";
import type { GuardEvent } from "./guardrails/run-limits";
import { costUsd, type ModelPrice, priceFor } from "./pricing";

const DETAIL_LIMIT = 2000;

export type TraceStep =
    | {
          kind: "model_call";
          agent: string;
          step: number;
          startedAt: string;
          latencyMs: number;
          inputTokens?: number;
          outputTokens?: number;
          totalTokens?: number;
          costUsd?: number;
          stopReason?: string;
          text?: string;
          toolRequests?: string[];
          error?: string;
      }
    | {
          kind: "tool_call";
          agent: string;
          step: number;
          startedAt: string;
          latencyMs: number;
          tool: string;
          input: string;
          status: "success" | "error";
          result: string;
      }
    | {
          kind: "guard";
          agent: string;
          step: number;
          startedAt: string;
          guard: GuardEvent["kind"];
          detail: string;
      };

const clip = (value: unknown) => {
    const text = typeof value === "string" ? value : JSON.stringify(value);
    return text.length > DETAIL_LIMIT
        ? `${text.slice(0, DETAIL_LIMIT)}…`
        : text;
};

export class RunTrace {
    readonly steps: TraceStep[] = [];
    private counter = 0;

    constructor(
        readonly runId: string,
        private readonly onStep?: (step: TraceStep) => void,
        readonly price: ModelPrice = priceFor(process.env.OPENAI_MODEL),
    ) {}

    guard(event: GuardEvent) {
        this.push({
            kind: "guard",
            agent: event.agent,
            step: ++this.counter,
            startedAt: event.at,
            guard: event.kind,
            detail: event.detail,
        });
    }

    attach(agent: Agent, label = agent.name) {
        let modelStart = 0;
        let usage: {
            inputTokens?: number;
            outputTokens?: number;
            totalTokens?: number;
        } = {};
        const toolStarts = new Map<string, number>();

        agent.addHook(BeforeModelCallEvent, () => {
            modelStart = Date.now();
            usage = {};
        });
        agent.addHook(ModelStreamUpdateEvent, (event) => {
            if (
                event.event.type === "modelMetadataEvent" &&
                event.event.usage
            ) {
                usage = {
                    inputTokens: event.event.usage.inputTokens,
                    outputTokens: event.event.usage.outputTokens,
                    totalTokens: event.event.usage.totalTokens,
                };
            }
        });
        agent.addHook(AfterModelCallEvent, (event) => {
            const content = event.stopData?.message.content ?? [];
            const text = content
                .flatMap((b) => (b.type === "textBlock" ? [b.text] : []))
                .join("\n");
            const toolRequests = content.flatMap((b) =>
                b.type === "toolUseBlock" ? [b.name] : [],
            );
            this.push({
                kind: "model_call",
                agent: label,
                step: ++this.counter,
                startedAt: new Date(modelStart).toISOString(),
                latencyMs: Date.now() - modelStart,
                ...usage,
                costUsd:
                    usage.inputTokens === undefined
                        ? undefined
                        : Number(
                              costUsd(
                                  this.price,
                                  usage.inputTokens,
                                  usage.outputTokens,
                              ).toFixed(6),
                          ),
                stopReason: event.stopData?.stopReason,
                text: text ? clip(text) : undefined,
                toolRequests: toolRequests.length ? toolRequests : undefined,
                error: event.error?.message,
            });
        });
        agent.addHook(BeforeToolCallEvent, (event) => {
            toolStarts.set(event.toolUse.toolUseId, Date.now());
        });
        agent.addHook(AfterToolCallEvent, (event) => {
            const started =
                toolStarts.get(event.toolUse.toolUseId) ?? Date.now();
            toolStarts.delete(event.toolUse.toolUseId);
            const failed =
                Boolean(event.error) || event.result.status === "error";
            this.push({
                kind: "tool_call",
                agent: label,
                step: ++this.counter,
                startedAt: new Date(started).toISOString(),
                latencyMs: Date.now() - started,
                tool: event.toolUse.name,
                input: clip(event.toolUse.input ?? {}),
                status: failed ? "error" : "success",
                result: clip(event.error?.message ?? event.result.toJSON()),
            });
        });
        return agent;
    }

    private push(step: TraceStep) {
        this.steps.push(step);
        this.onStep?.(step);
    }

    totals() {
        const models = this.steps.filter(
            (s): s is Extract<TraceStep, { kind: "model_call" }> =>
                s.kind === "model_call",
        );
        const tools = this.steps.filter((s) => s.kind === "tool_call");
        const inputTokens = models.reduce(
            (n, s) => n + (s.inputTokens ?? 0),
            0,
        );
        const outputTokens = models.reduce(
            (n, s) => n + (s.outputTokens ?? 0),
            0,
        );
        return {
            modelCalls: models.length,
            toolCalls: tools.length,
            guardEvents: this.steps.length - models.length - tools.length,
            inputTokens,
            outputTokens,
            costUsd: Number(
                costUsd(this.price, inputTokens, outputTokens).toFixed(4),
            ),
            priceModel: this.price.model,
            modelLatencyMs: models.reduce((n, s) => n + s.latencyMs, 0),
        };
    }

    async writeJsonl(path: string) {
        await mkdir(dirname(path), { recursive: true });
        const lines = [
            ...this.steps.map((s) =>
                JSON.stringify({ runId: this.runId, ...s }),
            ),
            JSON.stringify({
                runId: this.runId,
                kind: "totals",
                ...this.totals(),
            }),
        ];
        await appendFile(path, `${lines.join("\n")}\n`);
    }
}
