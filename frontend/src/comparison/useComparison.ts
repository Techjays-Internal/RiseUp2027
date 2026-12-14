import { useEffect, useState } from "react";
import { getComparison } from "../api/sdk.gen";
import type { ComparisonStatus, Progress, RunEvent } from "../api/types.gen";

const POLL_INTERVAL_MS = 400;

export type ComparisonState = {
  status: ComparisonStatus | "starting";
  // The latest state of the comparison, without its events.
  progress: Progress | null;
  // Every event seen so far, of both agents, in the order they happened.
  events: RunEvent[];
  // Set when the API could not be reached at all.
  failure: string | null;
};

const EMPTY: ComparisonState = {
  status: "starting",
  progress: null,
  events: [],
  failure: null,
};

// Follows one comparison: asks again and again for the events after the
// last one it has, until the comparison is no longer running.
export function useComparison(comparisonId: string | undefined) {
  const [state, setState] = useState<ComparisonState>(EMPTY);

  useEffect(() => {
    setState(EMPTY);
    if (comparisonId === undefined) {
      return;
    }
    let cursor = 0;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout> | undefined;

    const poll = async () => {
      try {
        const { data } = await getComparison({
          path: { comparison_id: comparisonId },
          query: { cursor },
          throwOnError: true,
        });
        if (stopped) {
          return;
        }
        const fresh = data.progress.events ?? [];
        cursor = data.progress.next_cursor ?? cursor;
        setState((before) => ({
          status: data.status,
          progress: data.progress,
          events:
            fresh.length > 0 ? [...before.events, ...fresh] : before.events,
          failure: null,
        }));
        if (data.status === "running") {
          timer = setTimeout(poll, POLL_INTERVAL_MS);
        }
      } catch {
        if (stopped) {
          return;
        }
        setState((before) => ({
          ...before,
          failure: "The API did not answer. Is it running?",
        }));
        timer = setTimeout(poll, POLL_INTERVAL_MS * 5);
      }
    };
    poll();

    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [comparisonId]);

  return state;
}
