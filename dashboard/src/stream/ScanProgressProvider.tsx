import { useCallback, useState, type ReactNode } from "react";
import type { ScanProgressEvent, StreamEvent } from "../api/types";
import { ScanProgressContext, type ScanProgressMap } from "./scanProgress";
import { useStream } from "./useStream";

const TYPES = ["scan.progress"] as const;

/**
 * Collects live `scan.progress` events app-wide, so a scan started on one page (Endpoints,
 * Scans) shows its progress on the scan page even if events arrived before it was opened.
 */
export function ScanProgressProvider({ children }: { children: ReactNode }) {
  const [progress, setProgress] = useState<ScanProgressMap>({});
  const onEvent = useCallback((event: StreamEvent) => {
    if (event.type !== "scan.progress") return;
    const e = event as ScanProgressEvent;
    setProgress((prev) => {
      const scan = prev[e.scan_id] ?? {};
      const cur = scan[e.node];
      if (cur && cur.seq > e.seq) return prev; // out-of-order replay
      return {
        ...prev,
        [e.scan_id]: {
          ...scan,
          [e.node]: { status: e.status, detail: e.detail ?? null, seq: e.seq },
        },
      };
    });
  }, []);
  useStream(onEvent, TYPES);
  return <ScanProgressContext.Provider value={progress}>{children}</ScanProgressContext.Provider>;
}
