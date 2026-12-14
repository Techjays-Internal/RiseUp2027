import type { LucideIcon } from "lucide-react";
import { Card } from "@/components/ui/card";

export function EmptyState({
    icon: Icon,
    title,
    text,
}: {
    icon: LucideIcon;
    title: string;
    text: string;
}) {
    return (
        <Card
            strong
            className="flex flex-col items-center gap-3 px-6 py-16 text-center"
        >
            <span className="grid size-12 place-items-center rounded-2xl bg-gold-soft text-gold-ink">
                <Icon className="size-6" aria-hidden />
            </span>
            <p className="text-lg font-semibold">{title}</p>
            <p className="max-w-sm text-sm text-muted">{text}</p>
        </Card>
    );
}
