import { cn } from "@/lib/cn";
import type { ThreadMessage } from "@/lib/procurement";

const SPEAKER: Record<ThreadMessage["speaker"], string> = {
    buyer_agent: "Buyer agent",
    seller_agent: "Seller agent",
    system: "Note",
};

export function ThreadMessages({
    messages,
    sellerName,
}: {
    messages: ThreadMessage[];
    sellerName: string;
}) {
    if (!messages.length)
        return (
            <p className="text-xs text-muted">Waiting for the first message…</p>
        );
    return (
        <ol className="space-y-2">
            {messages.map((m) => (
                <li
                    key={`${m.at}-${m.speaker}-${m.content.slice(0, 40)}`}
                    className={cn(
                        "rounded-xl px-3 py-2 text-xs leading-relaxed whitespace-pre-wrap",
                        m.speaker === "buyer_agent" &&
                            "mr-6 bg-primary-tint text-ink",
                        m.speaker === "seller_agent" &&
                            "ml-6 bg-white text-ink-soft shadow-sm",
                        m.speaker === "system" &&
                            "bg-surface-muted text-muted italic",
                    )}
                >
                    <span className="mb-0.5 block text-[11px] font-semibold not-italic text-faint">
                        {m.speaker === "seller_agent"
                            ? `${sellerName} · ${SPEAKER[m.speaker]}`
                            : SPEAKER[m.speaker]}
                    </span>
                    {m.content}
                </li>
            ))}
        </ol>
    );
}
