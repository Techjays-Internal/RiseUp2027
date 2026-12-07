import { Card } from "@/components/ui/card";

export function MarketingSkeleton() {
    return (
        <div className="space-y-6">
            <Card strong className="h-28 animate-pulse" />
            <Card className="h-64 animate-pulse" />
        </div>
    );
}
