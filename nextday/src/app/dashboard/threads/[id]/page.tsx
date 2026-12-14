import { HttpError } from "@server/http/errors";
import { requireUser } from "@server/services/auth.service";
import { getThread } from "@server/services/marketplace.service";
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { ThreadView } from "@/components/procurement/thread-view";
import { Card } from "@/components/ui/card";

export const instant = false;

export const metadata: Metadata = { title: "Agent conversation" };

async function Thread({ params }: { params: Promise<{ id: string }> }) {
    const user = await requireUser();
    const { id } = await params;
    try {
        const { thread, events } = await getThread(user.id, id);
        return <ThreadView thread={thread} events={events} />;
    } catch (error) {
        if (error instanceof HttpError && error.status === 404) notFound();
        throw error;
    }
}

export default function ThreadPage(
    props: PageProps<"/dashboard/threads/[id]">,
) {
    return (
        <div className="pt-4">
            <Suspense fallback={<Card strong className="h-64 animate-pulse" />}>
                <Thread params={props.params} />
            </Suspense>
        </div>
    );
}
