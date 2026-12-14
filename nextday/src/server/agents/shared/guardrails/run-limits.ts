import "server-only";
import { AsyncLocalStorage } from "node:async_hooks";
import {
    type Agent,
    BeforeModelCallEvent,
    BeforeToolCallEvent,
    ModelStreamUpdateEvent,
} from "@strands-agents/sdk";
import { costUsd, type ModelPrice, priceFor } from "../pricing";

export interface RunLimits {
    maxTokens: number;
    maxCostUsd: number;
    repeatLimit: number;
}

export const RUN_LIMITS = {
    chat: { maxTokens: 400_000, maxCostUsd: 2, repeatLimit: 2 },
    onboarding: { maxTokens: 150_000, maxCostUsd: 0.75, repeatLimit: 2 },
    procurement: { maxTokens: 1_200_000, maxCostUsd: 6, repeatLimit: 2 },
    marketing: { maxTokens: 500_000, maxCostUsd: 2.5, repeatLimit: 2 },
} satisfies Record<string, RunLimits>;

export type GuardKind =
    | "token_cap"
    | "cost_cap"
    | "repeat_call"
    | "tool_output_injection"
    | "context_trimmed"
    | "model_retry";

export interface GuardEvent {
    kind: GuardKind;
    agent: string;
    detail: string;
    at: string;
}

export const LIMIT_REPLY =
    "I stopped here because this request reached its processing limit. The work done so far is saved; please try again with a smaller or more specific request.";

const REPEATABLE = new Set(["skills", "procurement_status"]);

export function stableJson(value: unknown): string {
    if (Array.isArray(value)) return `[${value.map(stableJson).join(",")}]`;
    if (value && typeof value === "object")
        return `{${Object.entries(value as Record<string, unknown>)
            .sort(([a], [b]) => a.localeCompare(b))
            .map(([k, v]) => `${JSON.stringify(k)}:${stableJson(v)}`)
            .join(",")}}`;
    return JSON.stringify(value ?? null);
}

export class RunBudget {
    inputTokens = 0;
    outputTokens = 0;
    readonly events: GuardEvent[] = [];
    private readonly listeners: ((event: GuardEvent) => void)[] = [];

    constructor(
        readonly limits: RunLimits,
        readonly price: ModelPrice = priceFor(process.env.OPENAI_MODEL),
    ) {}

    get totalTokens() {
        return this.inputTokens + this.outputTokens;
    }

    get costUsd() {
        return costUsd(this.price, this.inputTokens, this.outputTokens);
    }

    onEvent(listener: (event: GuardEvent) => void) {
        this.listeners.push(listener);
    }

    note(kind: GuardKind, agent: string, detail: string) {
        const event = { kind, agent, detail, at: new Date().toISOString() };
        this.events.push(event);
        for (const listener of this.listeners) listener(event);
    }

    count(kind: GuardKind) {
        return this.events.filter((e) => e.kind === kind).length;
    }

    exceeded(): GuardKind | null {
        if (this.totalTokens >= this.limits.maxTokens) return "token_cap";
        if (this.costUsd >= this.limits.maxCostUsd) return "cost_cap";
        return null;
    }

    summary() {
        return {
            inputTokens: this.inputTokens,
            outputTokens: this.outputTokens,
            costUsd: Number(this.costUsd.toFixed(4)),
            priceModel: this.price.model,
            guards: Object.fromEntries(
                [...new Set(this.events.map((e) => e.kind))].map((k) => [
                    k,
                    this.count(k),
                ]),
            ),
        };
    }

    attach(agent: Agent, label = agent.name) {
        const calls = new Map<string, number>();
        agent.addHook(ModelStreamUpdateEvent, (event) => {
            if (
                event.event.type === "modelMetadataEvent" &&
                event.event.usage
            ) {
                this.inputTokens += event.event.usage.inputTokens ?? 0;
                this.outputTokens += event.event.usage.outputTokens ?? 0;
            }
        });
        agent.addHook(BeforeModelCallEvent, (event) => {
            const hit = this.exceeded();
            if (!hit) return;
            event.cancel = LIMIT_REPLY;
            this.note(
                hit,
                label,
                hit === "token_cap"
                    ? `${this.totalTokens} of ${this.limits.maxTokens} tokens used`
                    : `$${this.costUsd.toFixed(2)} of $${this.limits.maxCostUsd} used`,
            );
        });
        agent.addHook(BeforeToolCallEvent, (event) => {
            const name = event.toolUse.name;
            if (REPEATABLE.has(name) || event.cancel) return;
            const key = `${name}:${stableJson(event.toolUse.input ?? {})}`;
            const seen = calls.get(key) ?? 0;
            if (seen >= this.limits.repeatLimit) {
                event.cancel = `You already called ${name} with exactly this input ${seen} times in this request. Use the earlier result or change the input.`;
                this.note("repeat_call", label, `${name} ×${seen + 1}`);
                return;
            }
            calls.set(key, seen + 1);
        });
        return agent;
    }
}

const current = new AsyncLocalStorage<RunBudget>();

export const withRunBudget = <T>(budget: RunBudget, task: () => T) =>
    current.run(budget, task);

export const currentRunBudget = () => current.getStore();
