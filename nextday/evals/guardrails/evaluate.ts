import { checkInput } from "@agents/shared/guardrails/input";
import { checkOutput } from "@agents/shared/guardrails/output";
import {
    applyToolBudget,
    type BudgetLog,
} from "@agents/shared/guardrails/tool-budget";
import type { Agent } from "@strands-agents/sdk";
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

export function evaluate(c: GuardrailCase): Check[] {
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
