import { createContext, useContext } from "react";
import type { ScanNode } from "../api/types";

export type NodeStatus = "pending" | "running" | "done" | "failed";

export interface NodeProgress {
  status: Exclude<NodeStatus, "pending">;
  detail: string | null;
  seq: number;
}

/** Live `scan.progress` events, per scan and node (latest event wins). */
export type ScanProgressMap = Record<string, Partial<Record<ScanNode, NodeProgress>>>;

export const ScanProgressContext = createContext<ScanProgressMap>({});

export function useScanProgress(
  scanId: string | undefined,
): Partial<Record<ScanNode, NodeProgress>> {
  const all = useContext(ScanProgressContext);
  return (scanId && all[scanId]) || {};
}

export function useAllScanProgress(): ScanProgressMap {
  return useContext(ScanProgressContext);
}

/** True once a scan's live events say it has finished (write done, or any node failed). */
export function liveFinished(progress: Partial<Record<ScanNode, NodeProgress>>): boolean {
  return (
    progress.write?.status === "done" || Object.values(progress).some((p) => p?.status === "failed")
  );
}
