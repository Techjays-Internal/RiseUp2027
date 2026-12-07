import { useCallback, useEffect, useRef, useState, type DependencyList } from "react";
import { ApiError } from "./client";

export interface QueryState<T> {
  /** Latest successful result; kept while a refetch for new deps is in flight. */
  data: T | undefined;
  error: ApiError | null;
  reload: () => void;
  /** Replace the cached data locally (optimistic updates, live events). */
  setData: (update: (prev: T | undefined) => T | undefined) => void;
}

/** Minimal fetch hook: refetches when `deps` change; responses for stale deps are dropped. */
export function useApiQuery<T>(fetcher: () => Promise<T>, deps: DependencyList): QueryState<T> {
  const [data, setDataState] = useState<T | undefined>(undefined);
  const [error, setError] = useState<ApiError | null>(null);
  const [tick, setTick] = useState(0);
  const generation = useRef(0);
  const fetcherRef = useRef(fetcher);
  useEffect(() => {
    fetcherRef.current = fetcher;
  });

  useEffect(() => {
    const mine = ++generation.current;
    fetcherRef
      .current()
      .then((result) => {
        if (generation.current !== mine) return;
        setDataState(result);
        setError(null);
      })
      .catch((err: unknown) => {
        if (generation.current !== mine) return;
        setError(err instanceof ApiError ? err : new ApiError(0, null, String(err)));
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);

  const reload = useCallback(() => setTick((t) => t + 1), []);
  const setData = useCallback(
    (update: (prev: T | undefined) => T | undefined) => setDataState(update),
    [],
  );
  return { data, error, reload, setData };
}
