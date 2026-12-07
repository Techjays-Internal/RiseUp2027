import "server-only";
import { memoryRepository } from "@server/repositories/memory.repository";
import type {
    BusinessProfileView,
    CampaignSummary,
    ChatSummary,
    InstagramStatus,
} from "@/lib/api-types";
import type { OrderView, ProcurementRunListItem } from "@/lib/procurement";
import { ROUTES } from "@/lib/routes";
import { listCampaigns } from "./campaign.service";
import { listChats } from "./chat.service";
import { getInstagramStatus } from "./instagram.service";
import {
    buyerOrders,
    getCatalog,
    listPurchaseLists,
    listRuns,
    sellerOrders,
} from "./marketplace.service";
import { getProfile } from "./profile.service";

export interface AttentionItem {
    id: string;
    tone: "accent" | "primary";
    title: string;
    text: string;
    href: string;
    action: string;
}

export interface OverviewData {
    profile: BusinessProfileView | null;
    instagram: InstagramStatus;
    stats: {
        spent: number;
        saved: number;
        completedRuns: number;
        openOrders: number;
        openOrdersValue: number;
        postedCampaigns: number;
        liveCampaigns: number;
        catalogItems: number;
        incomingOrders: number;
    };
    attention: AttentionItem[];
    runs: ProcurementRunListItem[];
    campaigns: CampaignSummary[];
    chats: ChatSummary[];
    memories: { id: string; content: string; category: string }[];
    memoryCount: number;
}

const OPEN: OrderView["status"][] = ["placed", "confirmed"];
const round = (n: number) => Math.round(n * 100) / 100;

export async function getOverview(userId: string): Promise<OverviewData> {
    const [
        profile,
        instagram,
        runs,
        bought,
        sold,
        catalog,
        lists,
        campaigns,
        chats,
        memories,
    ] = await Promise.all([
        getProfile(userId),
        getInstagramStatus(userId),
        listRuns(userId),
        buyerOrders(userId),
        sellerOrders(userId),
        getCatalog(userId),
        listPurchaseLists(userId),
        listCampaigns(userId),
        listChats(userId),
        memoryRepository.listByUser(userId),
    ]);

    const completed = runs.filter((r) => r.status === "completed");
    const openOrders = bought.filter((o) => OPEN.includes(o.status));
    const incoming = sold.filter((o) => o.status === "placed");
    const awaiting = campaigns.filter((c) => c.status === "awaiting_approval");
    const failedRuns = runs.filter((r) => r.status === "failed").slice(0, 1);

    const attention: AttentionItem[] = [
        ...awaiting.map((c) => ({
            id: `campaign-${c.id}`,
            tone: "accent" as const,
            title: "Post waiting for your approval",
            text: c.title,
            href: `${ROUTES.marketing}?campaign=${c.id}`,
            action: "Review",
        })),
        ...(incoming.length
            ? [
                  {
                      id: "incoming-orders",
                      tone: "accent" as const,
                      title: `${incoming.length} new order${incoming.length === 1 ? "" : "s"} to confirm`,
                      text: incoming.map((o) => o.buyer_name).join(", "),
                      href: ROUTES.seller,
                      action: "Open orders",
                  },
              ]
            : []),
        ...runs
            .filter((r) => r.status === "running")
            .map((r) => ({
                id: `run-${r.id}`,
                tone: "primary" as const,
                title: "Procurement in progress",
                text: `Collecting quotes for ${r.list_filename}`,
                href: ROUTES.procurementRun(r.id),
                action: "Watch",
            })),
        ...failedRuns.map((r) => ({
            id: `failed-${r.id}`,
            tone: "accent" as const,
            title: "A procurement run couldn't finish",
            text: r.list_filename,
            href: ROUTES.procurementRun(r.id),
            action: "View",
        })),
        ...(instagram.state !== "connected"
            ? [
                  {
                      id: "instagram",
                      tone: "primary" as const,
                      title: "Connect Instagram",
                      text: "Needed before the assistant can create and post campaigns.",
                      href: ROUTES.marketing,
                      action: "Connect",
                  },
              ]
            : []),
        ...(!lists.length
            ? [
                  {
                      id: "purchase-list",
                      tone: "primary" as const,
                      title: "Upload your purchase list",
                      text: "A CSV of items and quantities lets the assistant compare sellers for you.",
                      href: ROUTES.procurement,
                      action: "Upload",
                  },
              ]
            : []),
    ];

    return {
        profile,
        instagram,
        stats: {
            spent: round(completed.reduce((n, r) => n + (r.total ?? 0), 0)),
            saved: round(
                completed.reduce((n, r) => n + Math.max(r.savings ?? 0, 0), 0),
            ),
            completedRuns: completed.length,
            openOrders: openOrders.length,
            openOrdersValue: round(openOrders.reduce((n, o) => n + o.total, 0)),
            postedCampaigns: campaigns.filter((c) => c.status === "published")
                .length,
            liveCampaigns: campaigns.filter(
                (c) => c.status === "running" || c.status === "publishing",
            ).length,
            catalogItems: catalog.item_count,
            incomingOrders: incoming.length,
        },
        attention,
        runs: runs.slice(0, 4),
        campaigns: campaigns.slice(0, 4),
        chats: chats.slice(0, 4),
        memories: [...memories].reverse().slice(0, 5),
        memoryCount: memories.length,
    };
}
