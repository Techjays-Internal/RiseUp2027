import { useEffect, useMemo, useState, type ReactNode } from "react";
import { config } from "../config";
import { createApi, createHealthChecker } from "./client";
import { ApiContext, type Reachability } from "./context";

interface Props {
  children: ReactNode;
  baseUrl?: string;
  healthRetryMs?: number;
}

/**
 * Owns the API client and the server's reachability. Reachability comes from /api/health:
 * checked on mount, re-checked whenever a request fails with a network error or 5xx, and
 * polled every `healthRetryMs` while the server is unreachable.
 */
export function ApiProvider({
  children,
  baseUrl = config.apiBase,
  healthRetryMs = config.healthRetryMs,
}: Props) {
  const [reachability, setReachability] = useState<Reachability>("unknown");
  const healthApi = useMemo(() => createApi({ baseUrl }), [baseUrl]);

  const check = useMemo(() => createHealthChecker(healthApi, setReachability), [healthApi]);

  const api = useMemo(
    () =>
      createApi({
        baseUrl,
        onServerProblem: check,
        onServerOk: () => setReachability("reachable"),
      }),
    [baseUrl, check],
  );

  useEffect(() => {
    check();
  }, [check]);

  useEffect(() => {
    if (reachability !== "unreachable") return;
    const timer = setInterval(check, healthRetryMs);
    return () => clearInterval(timer);
  }, [reachability, check, healthRetryMs]);

  const value = useMemo(() => ({ api, reachability, recheck: check }), [api, reachability, check]);
  return <ApiContext.Provider value={value}>{children}</ApiContext.Provider>;
}
