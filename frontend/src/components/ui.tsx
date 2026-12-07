import type { ReactNode } from "react";
import {
  CircleCheck, CircleHelp, CircleMinus, CircleX, ClipboardCheck, FileSearch, LoaderCircle, Send, Stethoscope,
} from "lucide-react";
import type { CriterionStatus, RunState, Status } from "../api";

export function cx(...c: (string | false | null | undefined)[]) {
  return c.filter(Boolean).join(" ");
}

export const STATUS_META: Record<Status, { label: string; tone: string; soft: string; ring: string; icon: typeof Send; blurb: string }> = {
  ready_to_submit: {
    label: "Ready to submit", tone: "text-emerald-700", soft: "bg-emerald-50", ring: "ring-emerald-200", icon: Send,
    blurb: "Every criterion is met or not applicable. The packet can go to the insurer after clinician sign-off.",
  },
  needs_more_info: {
    label: "Needs more info", tone: "text-amber-700", soft: "bg-amber-50", ring: "ring-amber-200", icon: FileSearch,
    blurb: "Documentation is missing. Collect the items below before submitting.",
  },
  route_to_clinician: {
    label: "Route to clinician", tone: "text-violet-700", soft: "bg-violet-50", ring: "ring-violet-200", icon: Stethoscope,
    blurb: "The chart raises a question that needs clinical judgement before anything is sent.",
  },
  no_auth_required: {
    label: "No auth required", tone: "text-sky-700", soft: "bg-sky-50", ring: "ring-sky-200", icon: ClipboardCheck,
    blurb: "This insurer does not require prior authorization for this procedure.",
  },
};

export function StatusBadge({ status, size = "sm" }: { status: Status | null | undefined; size?: "sm" | "md" }) {
  if (!status) return <span className="text-xs text-slate-400">Not run</span>;
  const m = STATUS_META[status];
  const Icon = m.icon;
  return (
    <span className={cx("inline-flex items-center gap-1.5 rounded-full font-medium ring-1 ring-inset", m.soft, m.tone, m.ring,
      size === "sm" ? "px-2 py-0.5 text-[11px]" : "px-2.5 py-1 text-xs")}>
      <Icon className={size === "sm" ? "h-3 w-3" : "h-3.5 w-3.5"} />
      {m.label}
    </span>
  );
}

export const CRIT_META: Record<CriterionStatus, { label: string; cls: string; icon: typeof CircleCheck }> = {
  met: { label: "Met", cls: "bg-emerald-50 text-emerald-700 ring-emerald-200", icon: CircleCheck },
  not_met: { label: "Not met", cls: "bg-rose-50 text-rose-700 ring-rose-200", icon: CircleX },
  not_applicable: { label: "Not applicable", cls: "bg-slate-100 text-slate-600 ring-slate-200", icon: CircleMinus },
  insufficient_evidence: { label: "Insufficient evidence", cls: "bg-amber-50 text-amber-700 ring-amber-200", icon: CircleHelp },
};

export function CriterionBadge({ status }: { status: CriterionStatus }) {
  const m = CRIT_META[status];
  const Icon = m.icon;
  return (
    <span className={cx("inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium ring-1 ring-inset", m.cls)}>
      <Icon className="h-3 w-3" /> {m.label}
    </span>
  );
}

export function RunStateBadge({ state }: { state: RunState }) {
  const map: Record<string, [string, string]> = {
    running: ["Running", "bg-teal-50 text-teal-700 ring-teal-200"],
    awaiting_review: ["Awaiting clinician", "bg-amber-50 text-amber-700 ring-amber-200"],
    completed: ["Reviewed", "bg-slate-100 text-slate-700 ring-slate-200"],
    error: ["Error", "bg-rose-50 text-rose-700 ring-rose-200"],
  };
  const [label, cls] = map[state] ?? [state, "bg-slate-100 text-slate-500 ring-slate-200"];
  return (
    <span className={cx("inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium ring-1 ring-inset", cls)}>
      {state === "running" && <LoaderCircle className="h-3 w-3 animate-spin" />}
      {label}
    </span>
  );
}

export function Card({ children, className, testId, data }: { children: ReactNode; className?: string; testId?: string; data?: Record<string, string> }) {
  return <div data-testid={testId} {...data} className={cx("rounded-xl border border-slate-200 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)]", className)}>{children}</div>;
}

export function SectionTitle({ icon: Icon, children, right }: { icon?: typeof Send; children: ReactNode; right?: ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-3 px-4 pt-3.5 pb-2.5">
      <h3 className="flex items-center gap-2 text-[13px] font-semibold text-slate-900">
        {Icon && <Icon className="h-4 w-4 text-slate-400" />}
        {children}
      </h3>
      {right}
    </div>
  );
}

export function Mono({ children, className }: { children: ReactNode; className?: string }) {
  return <span className={cx("font-mono text-[11.5px]", className)}>{children}</span>;
}

export function Button({ children, onClick, variant = "primary", disabled, className, title, testId }: {
  children: ReactNode; onClick?: () => void; variant?: "primary" | "secondary" | "ghost" | "danger" | "success";
  disabled?: boolean; className?: string; title?: string; testId?: string;
}) {
  const styles = {
    primary: "bg-teal-700 text-white hover:bg-teal-800 shadow-sm",
    success: "bg-emerald-600 text-white hover:bg-emerald-700 shadow-sm",
    secondary: "bg-white text-slate-700 ring-1 ring-inset ring-slate-200 hover:bg-slate-50",
    ghost: "text-slate-600 hover:bg-slate-100",
    danger: "bg-white text-rose-700 ring-1 ring-inset ring-rose-200 hover:bg-rose-50",
  }[variant];
  return (
    <button data-testid={testId} title={title} disabled={disabled} onClick={onClick}
      className={cx("inline-flex items-center justify-center gap-1.5 rounded-lg px-3 py-1.5 text-[13px] font-medium transition disabled:cursor-not-allowed disabled:opacity-50", styles, className)}>
      {children}
    </button>
  );
}

export function age(dob: string) {
  const d = new Date(dob);
  const now = new Date("2026-11-30");
  let a = now.getFullYear() - d.getFullYear();
  if (now < new Date(now.getFullYear(), d.getMonth(), d.getDate())) a--;
  return a;
}

export function fmtMs(ms: number | undefined) {
  if (ms == null) return "–";
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;
}

export function fmtUsd(n: number | null | undefined) {
  if (n == null) return "–";
  return n < 0.01 ? `$${n.toFixed(4)}` : `$${n.toFixed(3)}`;
}

export function fmtNum(n: number | undefined) {
  return n == null ? "–" : n.toLocaleString();
}

export function Modal({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: ReactNode; children: ReactNode }) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/30 p-4 backdrop-blur-[2px]" onClick={onClose}>
      <div data-testid="modal" className="animate-fade-in max-h-[85vh] w-full max-w-2xl overflow-hidden rounded-2xl bg-white shadow-2xl ring-1 ring-slate-200" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3">
          <div className="text-sm font-semibold text-slate-900">{title}</div>
          <button data-testid="modal-close" onClick={onClose} className="rounded-md px-2 py-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600">✕</button>
        </div>
        <div className="scroll-thin max-h-[calc(85vh-52px)] overflow-y-auto p-5">{children}</div>
      </div>
    </div>
  );
}
