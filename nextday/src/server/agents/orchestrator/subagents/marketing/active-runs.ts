import "server-only";
import type { MarketingWorkspace } from "./workspace";

const globalRuns = globalThis as typeof globalThis & {
    __nextdayMarketingRuns?: Map<string, MarketingWorkspace>;
};
globalRuns.__nextdayMarketingRuns ??= new Map();
const runs = globalRuns.__nextdayMarketingRuns;

export const activeRun = (campaignId: string) => runs.get(campaignId);

export function trackRun(workspace: MarketingWorkspace) {
    runs.set(workspace.campaignId, workspace);
    return () => {
        if (runs.get(workspace.campaignId) === workspace)
            runs.delete(workspace.campaignId);
    };
}
