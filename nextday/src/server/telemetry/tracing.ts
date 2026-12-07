import "server-only";
import { context, trace } from "@opentelemetry/api";

export function asRootTrace<T>(fn: () => Promise<T>) {
    return context.with(trace.deleteSpan(context.active()), fn);
}
