import { useContext, useEffect, useRef } from "react";
import type { StreamEvent, StreamEventType } from "../api/types";
import { StreamContext, type StreamContextValue } from "./context";

/**
 * Subscribe to the app's SSE stream. Returns the connection state (status dot, retry timer).
 * `types` limits which events reach `onEvent`; omit it to receive all of them.
 */
export function useStream(
  onEvent?: (event: StreamEvent) => void,
  types?: readonly StreamEventType[],
): Omit<StreamContextValue, "subscribe"> {
  const ctx = useContext(StreamContext);
  if (!ctx) throw new Error("useStream must be used inside <StreamProvider>");
  const handler = useRef(onEvent);
  useEffect(() => {
    handler.current = onEvent;
  }, [onEvent]);

  const typesKey = types ? types.join(",") : "*";
  const { subscribe } = ctx;
  useEffect(() => {
    const list = typesKey === "*" ? null : (typesKey.split(",") as StreamEventType[]);
    return subscribe(list, (event) => handler.current?.(event));
  }, [subscribe, typesKey]);

  return { status: ctx.status, retryInMs: ctx.retryInMs, attempts: ctx.attempts };
}
