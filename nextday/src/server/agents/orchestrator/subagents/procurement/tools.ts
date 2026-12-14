import "server-only";
import {
    latestRunSummary,
    resolvePurchaseList,
    startRun,
} from "@server/services/marketplace.service";
import { tool } from "@strands-agents/sdk";
import { z } from "zod";
import { ROUTES } from "@/lib/routes";

export function procurementTools(
    userId: string,
    sessionId: string,
    runIds: Set<string>,
) {
    const startProcurement = tool({
        name: "start_procurement",
        description:
            "Start a procurement run for one of the owner's uploaded purchase lists. A team of buyer agents asks every seller on the marketplace for a quote in parallel, the cheapest mix is chosen and orders are placed. Runs in the background.",
        inputSchema: z.object({
            purchase_list: z
                .string()
                .optional()
                .describe(
                    "File name of the purchase list to use. Leave empty when the owner has only one list.",
                ),
        }),
        callback: async ({ purchase_list }) => {
            const resolved = await resolvePurchaseList(userId, purchase_list);
            if (!resolved.ok) {
                if (resolved.reason === "none") {
                    return {
                        status: "no_list",
                        next: `Ask the owner to upload a purchase list (CSV with item, quantity, unit) on the Procurement page (${ROUTES.procurement}).`,
                    };
                }
                return {
                    status:
                        resolved.reason === "ambiguous"
                            ? "choose_list"
                            : "not_found",
                    lists: resolved.lists,
                    next: "Ask the owner which purchase list to use, then call again with its file name.",
                };
            }
            try {
                const run = await startRun(
                    userId,
                    String(resolved.list._id),
                    sessionId,
                );
                runIds.add(run.run_id);
                return {
                    ...run,
                    status: "started",
                    link: ROUTES.procurementRun(run.run_id),
                    next: "Running now in the background. Tell the owner it has started and that they can watch every seller conversation live on the run page; a notification arrives when orders are placed. Do not invent results.",
                };
            } catch (error) {
                return { status: "busy", error: (error as Error).message };
            }
        },
    });

    const procurementStatus = tool({
        name: "procurement_status",
        description:
            "Get the status and result of a procurement run: sellers contacted, total, savings, unfilled items and orders. Without run_id, returns the latest run.",
        inputSchema: z.object({ run_id: z.string().optional() }),
        callback: async ({ run_id }) =>
            (await latestRunSummary(userId, run_id)) ?? {
                status: "none",
                note: "No procurement runs yet.",
            },
    });

    return [startProcurement, procurementStatus];
}
