import type { FindingState, Severity } from "../api/types";
import { humanize } from "../format";

const SEVERITY_STYLE: Record<Severity, string> = {
  high: "bg-red-50 text-red-800 ring-red-200",
  medium: "bg-amber-50 text-amber-900 ring-amber-200",
  low: "bg-sky-50 text-sky-900 ring-sky-200",
  info: "bg-slate-100 text-slate-700 ring-slate-200",
};

const STATE_STYLE: Record<FindingState, string> = {
  needs_review: "bg-violet-50 text-violet-800 ring-violet-200",
  suspicious: "bg-amber-50 text-amber-900 ring-amber-200",
  confirmed: "bg-red-50 text-red-800 ring-red-200",
  false_positive: "bg-slate-100 text-slate-700 ring-slate-200",
};

const base =
  "inline-flex items-center rounded-md px-2 py-0.5 text-xs font-medium ring-1 ring-inset";

export function SeverityBadge({ severity }: { severity: Severity }) {
  return (
    <span className={`${base} ${SEVERITY_STYLE[severity]}`} data-testid="severity">
      <span className="sr-only">Severity: </span>
      {humanize(severity)}
    </span>
  );
}

export function StateBadge({ state }: { state: FindingState }) {
  return (
    <span className={`${base} ${STATE_STYLE[state]}`} data-testid="state">
      <span className="sr-only">State: </span>
      {humanize(state)}
    </span>
  );
}

export function FallbackBadge() {
  return (
    <span
      className={`${base} bg-orange-50 text-orange-900 ring-orange-300`}
      title="The decision model was unavailable or unsure, so a rule decided this finding"
    >
      rule fallback
    </span>
  );
}

export function NewBadge() {
  return <span className={`${base} bg-emerald-50 text-emerald-800 ring-emerald-200`}>new</span>;
}

export function ReplayBadge() {
  return (
    <span
      className={`${base} bg-indigo-50 text-indigo-800 ring-indigo-200`}
      title="This session was replayed from a recording (scripted model responses), not run live"
    >
      replay
    </span>
  );
}

const TONE: Record<string, string> = {
  green: "bg-emerald-50 text-emerald-800 ring-emerald-200",
  amber: "bg-amber-50 text-amber-900 ring-amber-200",
  red: "bg-red-50 text-red-800 ring-red-200",
  blue: "bg-sky-50 text-sky-900 ring-sky-200",
  slate: "bg-slate-100 text-slate-700 ring-slate-200",
};

export type Tone = keyof typeof TONE;

export function Pill({
  tone = "slate",
  children,
  title,
}: {
  tone?: Tone;
  children: React.ReactNode;
  title?: string;
}) {
  return (
    <span className={`${base} ${TONE[tone]}`} title={title}>
      {children}
    </span>
  );
}
