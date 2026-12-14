import "server-only";
import {
    RUN_LIMITS,
    RunBudget,
    withRunBudget,
} from "@agents/shared/guardrails/run-limits";
import { RunTrace } from "@agents/shared/run-trace";
import type { ProcurementPorts, ProcurementRunInput } from "@procurement/ports";
import { runProcurementGraph } from "./agent";

export const MAX_ACTIVE_RUNS = 2;

const registry = globalThis as typeof globalThis & {
    __nextdayProcurementRuns?: Set<string>;
};

function activeRuns() {
    registry.__nextdayProcurementRuns ??= new Set();
    return registry.__nextdayProcurementRuns;
}

export const hasRunSlot = () => activeRuns().size < MAX_ACTIVE_RUNS;

export async function executeProcurementRun(
    input: ProcurementRunInput,
    ports: ProcurementPorts,
    options: { tracePath?: string; trace?: RunTrace; budget?: RunBudget } = {},
) {
    const trace = options.trace ?? new RunTrace(input.runId);
    const budget = options.budget ?? new RunBudget(RUN_LIMITS.procurement);
    budget.onEvent((event) => trace.guard(event));
    activeRuns().add(input.runId);
    await ports.publish(input.runId, "run_started", {
        items: input.lines.length,
    });
    try {
        const state = await withRunBudget(budget, () =>
            runProcurementGraph(input, { ports, trace }),
        );
        await ports.updateRun(input.runId, {
            status: "completed",
            decision: state.decision,
            orderIds: state.orderIds,
            finishedAt: new Date(),
        });
        await ports.publish(input.runId, "run_completed", {
            orders: state.orderIds.length,
            total: state.decision?.total ?? 0,
            savings: state.decision?.savings ?? 0,
            unfilled: state.decision?.unfilled.length ?? 0,
            usage: trace.totals(),
            guards: budget.summary().guards,
        });
        return { ok: true as const, state, trace, budget };
    } catch (error) {
        console.error(`[procurement] run ${input.runId} failed:`, error);
        await ports.updateRun(input.runId, {
            status: "failed",
            error: "The procurement run stopped because of a server error.",
            finishedAt: new Date(),
        });
        await ports.publish(input.runId, "run_failed", {
            error: "server error",
        });
        return { ok: false as const, error, trace, budget };
    } finally {
        activeRuns().delete(input.runId);
        if (options.tracePath)
            await trace.writeJsonl(options.tracePath).catch(() => undefined);
    }
}
