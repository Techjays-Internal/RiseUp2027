import { HttpError } from "@server/http/errors";
import { requireUser } from "@server/services/auth.service";
import { getRun } from "@server/services/marketplace.service";
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { RunView } from "@/components/procurement/run-view";
import { Card } from "@/components/ui/card";

export const instant = false;

export const metadata: Metadata = { title: "Procurement run" };

async function Run({ params }: { params: Promise<{ id: string }> }) {
    const user = await requireUser();
    const { id } = await params;
    try {
        return <RunView initialRun={await getRun(user.id, id)} />;
    } catch (error) {
        if (error instanceof HttpError && error.status === 404) notFound();
        throw error;
    }
}

export default function RunPage(
    props: PageProps<"/dashboard/procurement/runs/[id]">,
) {
    return (
        <div className="pt-4">
            <Suspense fallback={<Card strong className="h-64 animate-pulse" />}>
                <Run params={props.params} />
            </Suspense>
        </div>
    );
}
