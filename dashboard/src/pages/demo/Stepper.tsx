import type { DemoStep } from "../../api/types";
import { humanize } from "../../format";

const ICON: Record<DemoStep["status"], string> = {
  pending: "○",
  running: "◐",
  done: "✓",
  failed: "✕",
  skipped: "–",
};

const TONE: Record<DemoStep["status"], string> = {
  pending: "text-slate-400",
  running: "text-indigo-700 font-semibold",
  done: "text-emerald-700",
  failed: "text-red-700 font-semibold",
  skipped: "text-slate-400",
};

/** A job's steps in order, streamed from `demo.step` events. */
export function Stepper({ steps, label }: { steps: DemoStep[]; label: string }) {
  if (steps.length === 0) return null;
  return (
    <ol aria-label={label} className="space-y-0.5 text-[0.8em]">
      {steps.map((s) => (
        <li
          key={s.step}
          data-step={s.step}
          data-status={s.status}
          aria-current={s.status === "running" ? "step" : undefined}
          className={`flex gap-2 ${TONE[s.status]}`}
        >
          <span aria-hidden="true" className="w-3 text-center">
            {ICON[s.status]}
          </span>
          <span className="shrink-0">{humanize(s.step)}</span>
          <span className="sr-only">: {s.status}</span>
          {s.detail && <span className="truncate font-normal text-slate-500">{s.detail}</span>}
        </li>
      ))}
    </ol>
  );
}
