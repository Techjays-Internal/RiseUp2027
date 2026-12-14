import { Loader2 } from "lucide-react";
import { agentLabel } from "@/lib/agents";
import type { CampaignEventView } from "@/lib/api-types";

export function currentWork(events: CampaignEventView[]) {
    const working = new Map<string, CampaignEventView>();
    const pending = new Map<string, CampaignEventView>();
    for (const event of events) {
        if (event.kind === "agent_started") working.set(event.agent, event);
        if (event.kind === "agent_finished") {
            working.delete(event.agent);
            pending.delete(event.agent);
        }
        if (event.kind === "tool_called") pending.set(event.agent, event);
        if (event.kind === "tool_result") pending.delete(event.agent);
    }
    const chain = [...working.values()].sort((a, b) => a.depth - b.depth);
    const active = chain.at(-1);
    return {
        chain: chain.map((e) => agentLabel(e.agent)),
        active: active ? agentLabel(active.agent) : undefined,
        step: active ? pending.get(active.agent)?.summary : undefined,
        last: events.at(-1)?.summary,
    };
}

export function WorkingNow({ events }: { events: CampaignEventView[] }) {
    const { chain, active, step, last } = currentWork(events);
    return (
        <div
            className="flex items-start gap-3 rounded-2xl bg-primary-soft/70 p-4"
            role="status"
            aria-live="polite"
        >
            <Loader2
                className="mt-0.5 size-4 shrink-0 animate-spin text-primary"
                aria-hidden
            />
            <div className="min-w-0 text-sm">
                <p className="font-medium text-ink">
                    {active ? `${active} is working` : "Getting started"}
                </p>
                {chain.length > 1 ? (
                    <p className="text-xs text-muted">{chain.join(" → ")}</p>
                ) : null}
                <p className="mt-1 truncate text-xs text-ink-soft">
                    {step ?? last ?? "Preparing the team…"}
                </p>
            </div>
        </div>
    );
}
