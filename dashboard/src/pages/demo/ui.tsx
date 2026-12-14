import type { DemoStep } from "../../api/types";
import { humanize } from "../../format";
import { sensorColor as sensorColorOf } from "../../theme";

/** Mode tag shown on every demo page (replay is offline and free). */
export function ModeTag({ mode }: { mode: string }) {
  return (
    <span
      data-testid="mode-tag"
      className={`inline-flex items-center rounded-md px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${
        mode === "live"
          ? "bg-amber-50 text-amber-900 ring-amber-300"
          : "bg-indigo-50 text-indigo-800 ring-indigo-200"
      }`}
      title={
        mode === "live"
          ? "Live: real model providers and the host's Claude Code; costs money"
          : "Replay: scripted model replies and the recorded Claude Code session; offline and free"
      }
    >
      {mode === "live" ? "Live" : "Replay"}
    </span>
  );
}

export function SensorChip({ sensor, muted }: { sensor: string; muted?: boolean }) {
  return (
    <span
      data-sensor={sensor}
      className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-xs ${
        muted ? "bg-slate-50 text-slate-500 line-through" : "bg-slate-100 text-slate-800"
      }`}
    >
      <span
        aria-hidden="true"
        className="inline-block h-2 w-2 rounded-full"
        style={{ background: sensorColorOf(sensor) }}
      />
      {sensor.replace(/_/g, " ")}
    </span>
  );
}

const STEP_ICON: Record<DemoStep["status"], string> = {
  pending: "○",
  running: "◐",
  done: "✓",
  failed: "✕",
  skipped: "–",
};

const STEP_TONE: Record<DemoStep["status"], string> = {
  pending: "border-slate-200 text-slate-500",
  running: "border-indigo-600 text-indigo-800 bg-indigo-50",
  done: "border-emerald-300 text-emerald-800 bg-emerald-50",
  failed: "border-red-500 text-red-800 bg-red-50",
  skipped: "border-slate-200 text-slate-500",
};

/** A job's steps as a horizontal pipeline (projector size); details under each step. */
export function StepRail({
  steps,
  label,
  detail = (s) => s.detail ?? null,
}: {
  steps: DemoStep[];
  label: string;
  detail?: (s: DemoStep) => string | null;
}) {
  if (steps.length === 0) return null;
  return (
    <ol aria-label={label} className="grid gap-2 sm:grid-cols-3 lg:grid-cols-7">
      {steps.map((s) => (
        <li
          key={s.step}
          data-step={s.step}
          data-status={s.status}
          aria-current={s.status === "running" ? "step" : undefined}
          className={`rounded-lg border-2 px-3 py-2 ${STEP_TONE[s.status]}`}
        >
          <div className="flex items-center gap-2 text-sm font-semibold">
            <span aria-hidden="true" className={s.status === "running" ? "animate-pulse" : ""}>
              {STEP_ICON[s.status]}
            </span>
            {humanize(s.step)}
            <span className="sr-only">: {s.status}</span>
          </div>
          {detail(s) && (
            <p
              className="mt-0.5 line-clamp-2 text-xs text-slate-600"
              title={detail(s) ?? undefined}
              data-testid="step-detail"
            >
              {detail(s)}
            </p>
          )}
        </li>
      ))}
    </ol>
  );
}

/** A KPI tile: label, value, optional sub-line. */
export function Kpi({
  label,
  value,
  sub,
  testId,
}: {
  label: string;
  value: React.ReactNode;
  sub?: React.ReactNode;
  testId?: string;
}) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white px-4 py-3" data-testid={testId}>
      <p className="text-sm text-slate-500">{label}</p>
      <p className="mt-1 text-3xl font-semibold tabular-nums text-slate-900" data-kpi-value>
        {value}
      </p>
      {sub && <div className="mt-1 text-xs text-slate-600">{sub}</div>}
    </div>
  );
}

/** A titled panel. */
export function Panel({
  title,
  children,
  id,
  actions,
}: {
  title: string;
  children: React.ReactNode;
  id?: string;
  actions?: React.ReactNode;
}) {
  const hid = `${id ?? title.replace(/\W+/g, "-").toLowerCase()}-title`;
  return (
    <section aria-labelledby={hid} className="rounded-xl border border-slate-200 bg-white p-4">
      <div className="mb-3 flex items-center justify-between gap-2">
        <h2 id={hid} className="text-base font-semibold text-slate-900">
          {title}
        </h2>
        {actions}
      </div>
      {children}
    </section>
  );
}
