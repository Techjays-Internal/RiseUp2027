import { createContext } from "react";
import type { StreamEvent, StreamEventType } from "../api/types";

export type StreamStatus = "connecting" | "live" | "reconnecting" | "unsupported";

export type StreamListener = (event: StreamEvent) => void;

export interface StreamContextValue {
  status: StreamStatus;
  /** Milliseconds until the next reconnect attempt (when reconnecting). */
  retryInMs: number | null;
  /** Consecutive failed attempts since the last successful open. */
  attempts: number;
  subscribe: (types: readonly StreamEventType[] | null, listener: StreamListener) => () => void;
}

export const StreamContext = createContext<StreamContextValue | null>(null);

/** Minimal EventSource surface, so tests can inject a fake. */
export interface EventSourceLike {
  readonly readyState: number;
  onopen: ((ev: Event) => unknown) | null;
  onerror: ((ev: Event) => unknown) | null;
  addEventListener(type: string, listener: (ev: MessageEvent) => void): void;
  close(): void;
}

export type EventSourceFactory = (url: string) => EventSourceLike;

/** Exponential backoff: min, 2×min, 4×min … capped at max. */
export function backoffDelay(attempt: number, minMs: number, maxMs: number): number {
  return Math.min(maxMs, minMs * 2 ** Math.max(0, attempt));
}
