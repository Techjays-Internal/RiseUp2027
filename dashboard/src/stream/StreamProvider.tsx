import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { STREAM_EVENT_TYPES, type StreamEvent, type StreamEventType } from "../api/types";
import { config } from "../config";
import {
  backoffDelay,
  StreamContext,
  type EventSourceFactory,
  type EventSourceLike,
  type StreamListener,
  type StreamStatus,
} from "./context";

interface Props {
  url: string;
  children: ReactNode;
  createEventSource?: EventSourceFactory;
  backoffMinMs?: number;
  backoffMaxMs?: number;
}

const defaultFactory: EventSourceFactory | undefined =
  typeof EventSource === "undefined" ? undefined : (url) => new EventSource(url);

/**
 * One SSE connection for the whole app (GET /api/stream). On error the connection is closed
 * and reopened with exponential backoff; the last seen `seq` is sent back as `last_event_id`
 * so the server can replay what was missed (EventSource cannot set Last-Event-ID itself on a
 * fresh connection).
 */
export function StreamProvider({
  url,
  children,
  createEventSource = defaultFactory,
  backoffMinMs = config.streamBackoffMinMs,
  backoffMaxMs = config.streamBackoffMaxMs,
}: Props) {
  const [status, setStatus] = useState<StreamStatus>(
    createEventSource ? "connecting" : "unsupported",
  );
  const [retryInMs, setRetryInMs] = useState<number | null>(null);
  const [attempts, setAttempts] = useState(0);
  const listeners = useRef(new Set<{ types: Set<string> | null; fn: StreamListener }>());

  const dispatch = useCallback((event: StreamEvent) => {
    for (const l of listeners.current) {
      if (l.types && !l.types.has(event.type)) continue;
      try {
        l.fn(event);
      } catch (err) {
        console.error("stream listener failed", err);
      }
    }
  }, []);

  useEffect(() => {
    if (!createEventSource) return;
    let source: EventSourceLike | null = null;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let attempt = 0;
    let lastSeq: number | null = null;
    let stopped = false;

    const onMessage = (msg: MessageEvent) => {
      let parsed: unknown;
      try {
        parsed = JSON.parse(String(msg.data));
      } catch {
        return; // ignore malformed frames
      }
      if (!parsed || typeof parsed !== "object" || !("type" in parsed)) return;
      const event = parsed as StreamEvent;
      if (typeof event.seq === "number") lastSeq = event.seq;
      dispatch(event);
    };

    const connect = () => {
      if (stopped) return;
      const target =
        lastSeq === null
          ? url
          : `${url}${url.includes("?") ? "&" : "?"}last_event_id=${encodeURIComponent(lastSeq)}`;
      let es: EventSourceLike;
      try {
        es = createEventSource(target);
      } catch {
        scheduleReconnect();
        return;
      }
      source = es;
      es.onopen = () => {
        attempt = 0;
        setAttempts(0);
        setRetryInMs(null);
        setStatus("live");
      };
      es.onerror = () => {
        if (source !== es) return;
        es.close();
        source = null;
        scheduleReconnect();
      };
      for (const type of STREAM_EVENT_TYPES) es.addEventListener(type, onMessage);
      es.addEventListener("message", onMessage);
    };

    const scheduleReconnect = () => {
      if (stopped) return;
      const delay = backoffDelay(attempt, backoffMinMs, backoffMaxMs);
      attempt += 1;
      setAttempts(attempt);
      setRetryInMs(delay);
      setStatus("reconnecting");
      timer = setTimeout(connect, delay);
    };

    connect();
    return () => {
      stopped = true;
      if (timer) clearTimeout(timer);
      source?.close();
    };
  }, [url, createEventSource, backoffMinMs, backoffMaxMs, dispatch]);

  const subscribe = useCallback((types: readonly StreamEventType[] | null, fn: StreamListener) => {
    const entry = { types: types ? new Set<string>(types) : null, fn };
    listeners.current.add(entry);
    return () => {
      listeners.current.delete(entry);
    };
  }, []);

  const value = useMemo(
    () => ({ status, retryInMs, attempts, subscribe }),
    [status, retryInMs, attempts, subscribe],
  );
  return <StreamContext.Provider value={value}>{children}</StreamContext.Provider>;
}
