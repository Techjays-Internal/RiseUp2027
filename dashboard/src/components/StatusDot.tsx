import { useStream } from "../stream/useStream";

const LABEL = {
  live: "Live",
  connecting: "Connecting",
  reconnecting: "Reconnecting",
  unsupported: "Live updates unavailable",
} as const;

const COLOR = {
  live: "bg-emerald-500",
  connecting: "bg-slate-400",
  reconnecting: "bg-amber-500",
  unsupported: "bg-slate-400",
} as const;

/** Live-updates indicator for the SSE stream. */
export function StatusDot() {
  const { status, retryInMs } = useStream();
  const retry =
    status === "reconnecting" && retryInMs !== null
      ? ` (retry in ${Math.max(1, Math.round(retryInMs / 1000))}s)`
      : "";
  const label = `Live updates: ${LABEL[status]}${retry}`;
  return (
    <span
      role="status"
      aria-label={label}
      title={label}
      data-stream-status={status}
      className="inline-flex items-center gap-2 text-xs text-slate-600"
    >
      <span
        aria-hidden="true"
        className={`h-2.5 w-2.5 rounded-full ${COLOR[status]} ${status === "live" ? "" : "animate-pulse"}`}
      />
      <span aria-hidden="true">{LABEL[status]}</span>
    </span>
  );
}
