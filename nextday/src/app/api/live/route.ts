import { subscribeLive } from "@server/realtime/bus";
import { getCurrentUser } from "@server/services/auth.service";
import type { LiveEvent } from "@/lib/api-types";

const PING_MS = 20_000;

export async function GET(request: Request) {
    const user = await getCurrentUser();
    if (!user) return new Response(null, { status: 401 });

    const encoder = new TextEncoder();
    let cleanup = () => {};
    const stream = new ReadableStream<Uint8Array>({
        start(controller) {
            const send = (chunk: string) => {
                try {
                    controller.enqueue(encoder.encode(chunk));
                } catch {
                    cleanup();
                }
            };
            send("retry: 3000\n\n");
            const unsubscribe = subscribeLive(user.id, (event: LiveEvent) =>
                send(
                    `event: ${event.type}\ndata: ${JSON.stringify(event)}\n\n`,
                ),
            );
            const ping = setInterval(() => send(": ping\n\n"), PING_MS);
            cleanup = () => {
                clearInterval(ping);
                unsubscribe();
            };
            request.signal.addEventListener("abort", () => {
                cleanup();
                try {
                    controller.close();
                } catch {}
            });
        },
        cancel() {
            cleanup();
        },
    });

    return new Response(stream, {
        headers: {
            "Content-Type": "text/event-stream",
            "Cache-Control": "no-store, no-transform",
            Connection: "keep-alive",
            "X-Accel-Buffering": "no",
        },
    });
}
