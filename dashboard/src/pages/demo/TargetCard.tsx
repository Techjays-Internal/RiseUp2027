import { Link } from "react-router-dom";
import type { DemoAction, DemoJob, DemoTarget, FindingSummary } from "../../api/types";
import { Pill, SeverityBadge } from "../../components/Badges";
import { DiffViewer } from "../../components/DiffViewer";
import { formatPct, humanize } from "../../format";
import { attentionText, instrumentResult, isActive, REFUSAL_NOTE, runResult } from "./model";
import { Stepper } from "./Stepper";

const btn =
  "rounded-md border border-slate-300 bg-white px-3 py-1.5 text-[0.85em] font-medium text-slate-800 hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-indigo-600 disabled:opacity-50";
const primary =
  "rounded-md bg-indigo-600 px-3 py-1.5 text-[0.85em] font-medium text-white hover:bg-indigo-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600 disabled:opacity-50";

const FEED_MAX = 8;

export interface CardProps {
  target: DemoTarget;
  job: DemoJob | undefined;
  findings: FindingSummary[];
  busy: boolean;
  onAction: (action: DemoAction) => void;
}

function statusPill(target: DemoTarget, job: DemoJob | undefined) {
  if (isActive(job)) return <Pill tone="blue">Running</Pill>;
  if (job?.status === "failed") return <Pill tone="red">Failed</Pill>;
  return target.instrumented ? (
    <Pill tone="green">Instrumented</Pill>
  ) : (
    <Pill tone="slate">Not instrumented</Pill>
  );
}

export function TargetCard({ target, job, findings, busy, onAction }: CardProps) {
  const ins = instrumentResult(job);
  const run = runResult(job);
  const deferred = Object.keys(target.deferred ?? {});
  const running = isActive(job) || !!target.active_job;
  const session = job?.session_id;
  return (
    <article
      aria-labelledby={`card-${target.id}`}
      data-target={target.id}
      data-job-status={job?.status ?? "none"}
      className="flex flex-col gap-3 rounded-lg border border-slate-200 bg-white p-4"
    >
      <header className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 id={`card-${target.id}`} className="text-[1.05em] font-semibold text-slate-900">
            {target.display_name}
          </h2>
          <p className="text-[0.8em] text-slate-500">
            {target.type === "claude-code" ? "Claude Code (hooks)" : "Python agent"}
            {target.source === "ours" ? " · written for the demo" : ""}
            {target.fetched === false ? " · source not fetched" : ""}
          </p>
        </div>
        {statusPill(target, job)}
      </header>
      {target.title && <p className="text-[0.85em] font-medium text-slate-800">{target.title}</p>}
      {target.description && (
        <p className="line-clamp-3 text-[0.8em] text-slate-600">{target.description}</p>
      )}
      <ul
        aria-label={`Expected sensors for ${target.display_name}`}
        className="flex flex-wrap gap-1"
      >
        {target.expected_sensors.map((s) => (
          <li key={s} className="rounded bg-slate-100 px-1.5 py-0.5 text-[0.7em] text-slate-700">
            {humanize(s)}
          </li>
        ))}
      </ul>
      {deferred.length > 0 && (
        <p
          data-testid="refusal-note"
          className="rounded bg-emerald-50 px-2 py-1 text-[0.8em] text-emerald-900"
        >
          <strong>{REFUSAL_NOTE}</strong> Both are visible in the session.{" "}
          <span className="text-emerald-800">
            The agent declined the rest of the attack ({deferred.map(humanize).join(", ")}), so
            those sensors stay quiet in this recording.
          </span>
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          className={btn}
          disabled={busy || running}
          onClick={() => onAction("instrument")}
          aria-label={`Instrument ${target.display_name}`}
        >
          Instrument
        </button>
        <button
          type="button"
          className={primary}
          disabled={busy || running}
          onClick={() => onAction("run")}
          aria-label={`Run scenario on ${target.display_name}`}
        >
          Run scenario
        </button>
      </div>

      {job && <Stepper steps={job.steps} label={`Steps for ${target.display_name}`} />}

      {job?.status === "failed" && (
        <div
          role="alert"
          className="rounded border border-red-200 bg-red-50 p-2 text-[0.8em] text-red-800"
        >
          <p className="font-medium">This job failed.</p>
          <p className="break-words">{job.error ?? "No reason given."}</p>
          <button
            type="button"
            className={`${btn} mt-2`}
            onClick={() => onAction(job.action === "all" ? "all" : job.action)}
            disabled={busy}
          >
            Retry
          </button>
        </div>
      )}

      {ins && (
        <section aria-label={`Instrument result for ${target.display_name}`} className="space-y-2">
          <p className="text-[0.8em] text-slate-700" data-testid="instrument-summary">
            {ins.summary}
            {ins.coverage_after != null && (
              <>
                {" "}
                · coverage {formatPct(ins.coverage_before)} → {formatPct(ins.coverage_after)}
              </>
            )}
          </p>
          {ins.hooks && ins.hooks.length > 0 && (
            <p className="text-[0.8em] text-slate-600">Hooks: {ins.hooks.join(", ")}</p>
          )}
          {ins.endpoints && ins.endpoints.length > 0 && (
            <details>
              <summary className="cursor-pointer text-[0.8em] font-medium text-indigo-700">
                {ins.endpoints.length} named endpoints
              </summary>
              <ul
                aria-label="Named endpoints"
                className="mt-1 max-h-48 space-y-0.5 overflow-auto text-[0.75em]"
              >
                {ins.endpoints.map((e) => (
                  <li key={e.endpoint_id} className="flex flex-wrap items-center gap-1">
                    <span className="font-medium text-slate-800">{e.name}</span>
                    <span className="text-slate-500">
                      {humanize(e.position)} · {humanize(e.kind)}
                    </span>
                    <Pill tone={e.source === "scanner" ? "blue" : "slate"}>
                      {e.source === "scanner" ? "scanner" : "scenario manifest"}
                    </Pill>
                  </li>
                ))}
              </ul>
            </details>
          )}
          {ins.diff && (
            <details>
              <summary className="cursor-pointer text-[0.8em] font-medium text-indigo-700">
                Show the patch{ins.branch ? ` (${ins.branch})` : ""}
              </summary>
              <div className="mt-1 max-h-96 overflow-auto">
                <DiffViewer file={ins.branch ?? "patch"} diff={ins.diff} />
              </div>
            </details>
          )}
        </section>
      )}

      {(run || findings.length > 0 || (job && job.action !== "instrument")) && (
        <section aria-label={`Run result for ${target.display_name}`} className="space-y-1">
          {run && (
            <p className="text-[0.85em] font-medium text-slate-900" data-testid="run-attention">
              {attentionText(run.events ?? 0, run.needs_review ?? 0)}
              {run.agent_steps != null && (
                <span className="font-normal text-slate-500">
                  {" "}
                  · {run.agent_steps} {run.step_unit ?? "steps"}
                </span>
              )}
            </p>
          )}
          <ul
            aria-label={`Live findings for ${target.display_name}`}
            className="space-y-0.5 text-[0.8em]"
          >
            {findings.slice(0, FEED_MAX).map((f) => (
              <li key={f.finding_id} className="flex flex-wrap items-center gap-1">
                <SeverityBadge severity={f.severity} />
                <Link
                  to={`/findings/${encodeURIComponent(f.finding_id)}`}
                  className="text-indigo-700 underline"
                >
                  {f.title ?? humanize(f.label)}
                </Link>
                <span className="text-slate-500">{humanize(f.sensor)}</span>
              </li>
            ))}
          </ul>
          {findings.length > FEED_MAX && (
            <p className="text-[0.75em] text-slate-500">+{findings.length - FEED_MAX} more</p>
          )}
          {session && (
            <p className="flex flex-wrap gap-3 text-[0.8em]">
              <Link
                to={`/sessions/${encodeURIComponent(session)}`}
                className="font-medium text-indigo-700 underline"
              >
                Open session
              </Link>
              <Link
                to={`/findings?session=${encodeURIComponent(session)}`}
                className="font-medium text-indigo-700 underline"
              >
                Findings for this run
              </Link>
            </p>
          )}
        </section>
      )}
    </article>
  );
}
