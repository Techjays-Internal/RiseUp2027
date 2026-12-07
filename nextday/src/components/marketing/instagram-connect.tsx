"use client";

import { Camera, Link2Off, MessageSquare } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button, LinkButton } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { api } from "@/lib/api-client";
import type { InstagramStatus } from "@/lib/api-types";
import { errorToast } from "@/lib/error-toast";
import { ROUTES } from "@/lib/routes";

export function InstagramConnect({ status }: { status: InstagramStatus }) {
    const router = useRouter();
    const result = useSearchParams().get("instagram");
    const [busy, setBusy] = useState<"connect" | "disconnect" | null>(null);
    const connected = status.state === "connected";

    useEffect(() => {
        if (!result) return;
        if (result === "connected") toast.success("Instagram connected");
        else
            toast.error("Instagram not connected", {
                description: status.error ?? "Please try again.",
            });
        window.history.replaceState(null, "", ROUTES.marketing);
    }, [result, status.error]);

    const connect = async () => {
        setBusy("connect");
        try {
            const { redirectUrl } = await api<{ redirectUrl: string }>(
                "/api/integrations/instagram/connect",
                {
                    method: "POST",
                },
            );
            window.location.assign(redirectUrl);
        } catch (error) {
            errorToast(error, "Couldn't start the Instagram connection");
            setBusy(null);
        }
    };

    const disconnect = async () => {
        setBusy("disconnect");
        try {
            await api("/api/integrations/instagram", { method: "DELETE" });
            toast.success("Instagram disconnected");
            router.refresh();
        } catch (error) {
            errorToast(error, "Couldn't disconnect Instagram");
        } finally {
            setBusy(null);
        }
    };

    return (
        <Card
            strong
            className="flex flex-col gap-5 p-6 sm:flex-row sm:items-center"
        >
            <span className="grid size-12 shrink-0 place-items-center rounded-2xl bg-gold-soft text-gold-ink">
                <Camera className="size-6" aria-hidden />
            </span>
            <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                    <h2 className="text-lg font-semibold">Instagram</h2>
                    {connected ? (
                        <Badge tone="success">Connected</Badge>
                    ) : status.state === "pending" ? (
                        <Badge tone="primary">Waiting for Instagram</Badge>
                    ) : status.state === "failed" ? (
                        <Badge tone="accent">Not connected</Badge>
                    ) : null}
                </div>
                <p className="mt-1 text-sm text-muted">
                    {connected
                        ? `Posting as ${status.accountName ? `@${status.accountName}` : "your business account"}. Ask the assistant in chat to create a post; nothing is published until you approve it.`
                        : "Connect your Instagram Business or Creator account so the assistant can create posts for you and publish them once you approve."}
                </p>
                {!status.available && !connected ? (
                    <p className="mt-2 text-xs text-accent-ink">
                        Instagram connections aren't available right now.
                    </p>
                ) : null}
            </div>
            <div className="flex shrink-0 flex-wrap gap-2">
                {connected ? (
                    <>
                        <LinkButton
                            href={ROUTES.chat}
                            icon={
                                <MessageSquare className="size-4" aria-hidden />
                            }
                        >
                            Continue in chat
                        </LinkButton>
                        <Button
                            variant="secondary"
                            loading={busy === "disconnect"}
                            icon={<Link2Off className="size-4" aria-hidden />}
                            onClick={disconnect}
                        >
                            Disconnect
                        </Button>
                    </>
                ) : (
                    <Button
                        loading={busy === "connect"}
                        disabled={!status.available}
                        icon={<Camera className="size-4" aria-hidden />}
                        onClick={connect}
                    >
                        {status.state === "failed" || status.state === "pending"
                            ? "Try again"
                            : "Connect to Instagram"}
                    </Button>
                )}
            </div>
        </Card>
    );
}
