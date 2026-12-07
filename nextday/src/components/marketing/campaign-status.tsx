import { Badge, type BadgeTone } from "@/components/ui/badge";
import type { CampaignStatus } from "@/lib/api-types";

export const CAMPAIGN_STATUS: Record<
    CampaignStatus,
    { label: string; tone: BadgeTone; live?: boolean }
> = {
    running: { label: "Working", tone: "primary", live: true },
    needs_input: { label: "Needs your details", tone: "accent" },
    awaiting_approval: { label: "Awaiting approval", tone: "accent" },
    publishing: { label: "Publishing", tone: "primary", live: true },
    published: { label: "Posted", tone: "success" },
    failed: { label: "Not posted", tone: "accent" },
    completed: { label: "Done", tone: "neutral" },
    stopped: { label: "Stopped", tone: "neutral" },
};

export function CampaignStatusBadge({ status }: { status: CampaignStatus }) {
    const { label, tone, live } = CAMPAIGN_STATUS[status];
    return (
        <Badge tone={tone} className="gap-1.5">
            {live ? (
                <span
                    className="size-1.5 rounded-full bg-current motion-safe:animate-pulse"
                    aria-hidden
                />
            ) : null}
            {label}
        </Badge>
    );
}
