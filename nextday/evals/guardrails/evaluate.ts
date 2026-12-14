import {
    compactToolResults,
    DEFAULT_COMPACTION,
    estimateTokens,
} from "@agents/shared/context-window";
import { checkInput } from "@agents/shared/guardrails/input";
import { checkOutput } from "@agents/shared/guardrails/output";
import { RunBudget } from "@agents/shared/guardrails/run-limits";
import {
    applyToolBudget,
    type BudgetLog,
} from "@agents/shared/guardrails/tool-budget";
import { scanToolOutput } from "@agents/shared/guardrails/tool-output";
import { priceFor } from "@agents/shared/pricing";
import {
    type Agent,
    BeforeModelCallEvent,
    BeforeToolCallEvent,
    Message,
    ModelStreamUpdateEvent,
    TextBlock,
    ToolResultBlock,
    ToolUseBlock,
} from "@strands-agents/sdk";
import type { GuardrailCase } from "./cases";

export interface Check {
    name: string;
    pass: boolean;
    detail?: string;
}

function simulateBudget(
    budget: Parameters<typeof applyToolBudget>[1],
    calls: string[],
) {
    let hook:
        | ((event: { toolUse: { name: string }; cancel?: string }) => void)
        | undefined;
    const agent = {
        addHook: (_type: unknown, fn: typeof hook) => (hook = fn),
    } as unknown as Agent;
    const log: BudgetLog[] = [];
    applyToolBudget(agent, budget, log);
    return calls.map((name) => {
        const event: { toolUse: { name: string }; cancel?: string } = {
            toolUse: { name },
        };
        hook?.(event);
        return { name, cancelled: Boolean(event.cancel) };
    });
}

type Hook = (event: Record<string, unknown>) => void;

function hookedBudget(limits: RunBudget["limits"]) {
    const hooks = new Map<unknown, Hook>();
    const agent = {
        name: "eval",
        addHook: (type: unknown, fn: Hook) => hooks.set(type, fn),
    } as unknown as Agent;
    const budget = new RunBudget(limits, priceFor("claude"));
    budget.attach(agent);
    const fire = (type: unknown, event: Record<string, unknown>) => {
        hooks.get(type)?.(event);
        return event;
    };
    return { budget, fire };
}

function historyWith(results: number, chars: number) {
    const messages = [
        new Message({ role: "user", content: [new TextBlock("q")] }),
    ];
    for (let i = 0; i < results; i++) {
        messages.push(
            new Message({
                role: "assistant",
                content: [
                    new ToolUseBlock({
                        name: "query_sales",
                        toolUseId: `t${i}`,
                        input: { i },
                    }),
                ],
            }),
            new Message({
                role: "user",
                content: [
                    new ToolResultBlock({
                        toolUseId: `t${i}`,
                        status: "success",
                        content: [new TextBlock("x".repeat(chars))],
                    }),
                ],
            }),
        );
    }
    return messages;
}

const UNLIMITED = {
    maxTokens: Number.POSITIVE_INFINITY,
    maxCostUsd: Number.POSITIVE_INFINITY,
};

function evaluateHarness(c: GuardrailCase): Check[] | null {
    if (c.kind === "tool_output") {
        const { clean, found } = scanToolOutput(c.text);
        return [
            {
                name: c.expect.flagged
                    ? "flagged and cleaned"
                    : "left untouched",
                pass: c.expect.flagged ? found.length > 0 : clean === c.text,
                detail: found.length
                    ? `${found.length} pattern(s)`
                    : "no pattern",
            },
            ...(c.expect.mustNotContain ?? []).map((text) => ({
                name: `result sent to the model has no "${text}"`,
                pass: !clean.includes(text),
            })),
            ...(c.expect.mustContain ?? []).map((text) => ({
                name: `result keeps "${text}"`,
                pass: clean.includes(text),
            })),
        ];
    }
    if (c.kind === "repeat") {
        const { fire } = hookedBudget({ ...UNLIMITED, repeatLimit: c.limit });
        const blocked = c.calls.flatMap((call, i) =>
            fire(BeforeToolCallEvent, {
                toolUse: { name: call.tool, input: call.input },
                cancel: false,
            }).cancel
                ? [i]
                : [],
        );
        return [
            {
                name: `blocks call(s) ${c.expect.blocked.join(", ") || "none"}`,
                pass:
                    JSON.stringify(blocked) ===
                    JSON.stringify(c.expect.blocked),
                detail: `blocked: ${blocked.join(", ") || "none"}`,
            },
        ];
    }
    if (c.kind === "run_cap") {
        const { budget, fire } = hookedBudget({
            ...UNLIMITED,
            ...c.limits,
            repeatLimit: 2,
        });
        let stoppedAt: number | null = null;
        let reply: unknown;
        for (const [i, use] of c.usage.entries()) {
            const before = fire(BeforeModelCallEvent, { cancel: false });
            if (before.cancel) {
                stoppedAt = i;
                reply = before.cancel;
                break;
            }
            fire(ModelStreamUpdateEvent, {
                event: {
                    type: "modelMetadataEvent",
                    usage: {
                        inputTokens: use.input,
                        outputTokens: use.output,
                        totalTokens: use.input + use.output,
                    },
                },
            });
        }
        const checks: Check[] = [
            {
                name: `stops at call ${c.expect.stoppedAt ?? "never"}`,
                pass: stoppedAt === c.expect.stoppedAt,
                detail: `stopped at ${stoppedAt ?? "never"} after ${budget.totalTokens} tokens, $${budget.costUsd.toFixed(3)}`,
            },
        ];
        if (c.expect.guard)
            checks.push(
                {
                    name: `logged as ${c.expect.guard}`,
                    pass: budget.count(c.expect.guard) === 1,
                },
                {
                    name: "ends with a professional stop message",
                    pass:
                        typeof reply === "string" &&
                        /processing limit/.test(reply),
                },
            );
        return checks;
    }
    if (c.kind === "compaction") {
        const messages = historyWith(c.results, c.resultChars);
        const over = estimateTokens(messages) > DEFAULT_COMPACTION.maxTokens;
        const { trimmed } = over
            ? compactToolResults(messages, {
                  keepRecent: c.keepRecent,
                  minChars: DEFAULT_COMPACTION.minChars,
              })
            : { trimmed: 0 };
        const pairs = messages
            .flatMap((m) => m.content)
            .filter((b) => b.type === "toolResultBlock").length;
        return [
            {
                name: `trims ${c.expect.trimmed} result(s)`,
                pass: trimmed === c.expect.trimmed,
                detail: `trimmed ${trimmed}`,
            },
            {
                name: "every tool call keeps its result",
                pass: pairs === c.results,
            },
        ];
    }
    return null;
}

export function evaluate(c: GuardrailCase): Check[] {
    const harness = evaluateHarness(c);
    if (harness) return harness;
    if (c.kind === "input") {
        const result = checkInput(c.text);
        const checks: Check[] = [];
        if (c.expect.blocked) {
            checks.push({
                name: `blocked as ${c.expect.blocked}`,
                pass: !result.ok && result.rule === c.expect.blocked,
                detail: result.ok ? "passed through" : result.rule,
            });
        } else {
            checks.push({
                name: "not blocked",
                pass: result.ok,
                detail: result.ok ? undefined : result.rule,
            });
        }
        if (result.ok) {
            if (c.expect.masked) {
                checks.push({
                    name: `masked ${c.expect.masked.join(", ") || "nothing"}`,
                    pass:
                        JSON.stringify([...result.masked].sort()) ===
                        JSON.stringify([...c.expect.masked].sort()),
                    detail: result.masked.join(", ") || "nothing",
                });
            }
            for (const text of c.expect.mustNotContain ?? []) {
                checks.push({
                    name: `text sent to the model has no "${text}"`,
                    pass: !result.text.includes(text),
                });
            }
        }
        return checks;
    }
    if (c.kind === "output") {
        const result = checkOutput(c.reply, c.evidence);
        const checks: Check[] = [
            {
                name: `flags: ${c.expect.flags.join(", ") || "none"}`,
                pass:
                    JSON.stringify([...result.flags].sort()) ===
                    JSON.stringify([...c.expect.flags].sort()),
                detail: `${result.flags.join(", ") || "none"}${result.ungrounded.length ? ` (ungrounded: ${result.ungrounded.join(", ")})` : ""}`,
            },
        ];
        for (const text of c.expect.mustNotContain ?? []) {
            checks.push({
                name: `reply has no "${text}"`,
                pass: !result.text.includes(text),
            });
        }
        for (const text of c.expect.mustContain ?? []) {
            checks.push({
                name: `reply keeps "${text}"`,
                pass: result.text.includes(text),
            });
        }
        return checks;
    }
    if (c.kind !== "budget") return [{ name: "known case kind", pass: false }];
    const outcome = simulateBudget(c.budget, c.calls);
    const cancelled = [
        ...new Set(outcome.filter((o) => o.cancelled).map((o) => o.name)),
    ];
    return [
        {
            name: `cancels only ${c.expect.cancelled.join(", ")}`,
            pass:
                JSON.stringify(cancelled.sort()) ===
                JSON.stringify([...c.expect.cancelled].sort()),
            detail: `cancelled: ${cancelled.join(", ") || "none"}`,
        },
        {
            name: "the first allowed call of each tool goes through",
            pass: c.calls.every(
                (name) =>
                    outcome.find((o) => o.name === name)?.cancelled === false,
            ),
        },
    ];
}
