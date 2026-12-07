import "server-only";
import { after } from "next/server";

export function runInBackground(label: string, work: () => Promise<unknown>) {
    const run = () =>
        work().catch((error) =>
            console.error(`[${label}] background task failed:`, error),
        );
    try {
        after(run);
    } catch {
        void run();
    }
}
