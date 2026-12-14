import { createContext, useContext } from "react";
import type { Api } from "./client";

export type Reachability = "unknown" | "reachable" | "unreachable";

export interface ApiContextValue {
  api: Api;
  reachability: Reachability;
  /** Re-check /api/health now. */
  recheck: () => void;
}

export const ApiContext = createContext<ApiContextValue | null>(null);

export function useApiContext(): ApiContextValue {
  const ctx = useContext(ApiContext);
  if (!ctx) throw new Error("useApi must be used inside <ApiProvider>");
  return ctx;
}

export function useApi(): Api {
  return useApiContext().api;
}
