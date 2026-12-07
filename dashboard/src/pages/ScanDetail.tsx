import { useCallback, useEffect, useRef } from "react";
import { Link, useParams } from "react-router-dom";
import { useApi } from "../api/context";
import {
  SCAN_NODES,
  type AgentReport,
  type ScanNode,
  type ScanReport,
  type StreamEvent,
} from "../api/types";
import { useApiQuery } from "../api/useApiQuery";
import { DiffViewer } from "../components/DiffViewer";
import { EmptyState, ErrorState, Loading } from "../components/States";
import { formatInt, formatTime, formatUsd, humanize, shortSha } from "../format";
import { needsHumanReason, nodeOf, nodeStatuses } from "../scans";
import { liveFinished, useScanProgress, type NodeStatus } from "../stream/scanProgress";
import { useStream } from "../stream/useStream";
import { Coverage, ScanStatus, ScanType } from "./Scans";

const STREAM_TYPES = ["scan.progress"] as const;

const NODE_LABEL: Record<ScanNode, string> = {
  snapshot: "Snapshot",
  discover: "Discover",
  aggregate: "Aggregate",
  name: "Name",
  plan: "Plan",
  patch: "Patch",
  verify: "Verify",
  write: "Write",
};

const DOT: Record<NodeStatus, string> = {
  pending: "border-slate-300 bg-white",
  running: "border-sky-500 bg-sky-100 animate-pulse",
  done: "border-emerald-600 bg-emerald-500",
  failed: "border-red-600 bg-red-500",
};

export function ScanDetail() {
  const { id = "" } = useParams();
  const api = useApi();
  const q = useApiQuery(() => api.getScan(id), [api, id]);
  const live = useScanProgress(id);
  const finished = liveFinished(live);

  // Refetch when this scan's live events say it has finished (the report is stored then).
  const { reload } = q;
  const onEvent = useCallback(
    (e: StreamEvent) => {
      if (e.type !== "scan.progress" || e.scan_id !== id) return;
      if (e.node === "write" || e.status === "failed") reload();
    },
    [id, reload],
  );
  useStream(onEvent, STREAM_TYPES);
  // Events that arrived before this page opened: fetch once more if the scan already ended.
  const refetched = useRef(false);
  useEffect(() => {
    if (finished && q.error?.status === 404 && !refetched.current) {
      refetched.current = true;
      reload();
    }
  }, [finished, q.error, reload]);

  const hasLive = Object.keys(live).length > 0;
  const report = q.data;
  const notFound = q.error?.status === 404;

  if (q.error && !report && !(notFound && hasLive)) {
    return (
      <section aria-labelledby="page-title">
        <BackLink />
        <h1 id="page-title" className="mb-4 text-2xl font-semibold tracking-tight">
          Scan {id}
        </h1>
        {notFound ? (
          <EmptyState title="Scan not found">
            No scan with id <code>{id}</code>. A scan started a moment ago appears once it reports
            progress.
          </EmptyState>
        ) : (
          <ErrorState error={q.error} onRetry={q.reload} />
        )}
      </section>
    );
  }
  if (!report && !hasLive) return <Loading label="Loading scan" />;

  const statuses = nodeStatuses(report, live);
  return (
    <section aria-labelledby="page-title" className="space-y-6">
      <div>
        <BackLink />
        <h1
          id="page-title"
          className="flex flex-wrap items-center gap-2 text-2xl font-semibold tracking-tight"
        >
          Scan <span className="font-mono text-xl">{id}</span>
          {report ? (
            <>
              <ScanType type={report.type} />
              <ScanStatus status={report.status} />
            </>
          ) : (
            <ScanStatus status="running" />
          )}
        </h1>
        {report && (
          <p className="mt-1 text-sm text-slate-600">
            {report.repo_id} · commit{" "}
            <span className="font-mono">{shortSha(report.commit_sha)}</span>
            {report.branch && (
              <>
                {" "}
                · branch <span className="font-mono">{report.branch}</span>
              </>
            )}{" "}
            · {formatTime(report.started_at)} ·{" "}
            {formatInt((report.tokens_in ?? 0) + (report.tokens_out ?? 0))} scanner tokens ·{" "}
            {formatUsd(report.cost_usd)}
          </p>
        )}
      </div>

      {report?.status === "needs_human" && <NeedsHuman report={report} />}
      {report?.status === "failed" && (
        <div
          role="alert"
          className="rounded-lg border border-red-300 bg-red-50 p-4 text-sm text-red-950"
        >
          <strong>Scan failed.</strong> {needsHumanReason(report).reason}
        </div>
      )}

      <Stepper statuses={statuses} live={live} />

      {report && (
        <>
          <div className="grid gap-4 md:grid-cols-3">
            <Stat label="Coverage before → after">
              <Coverage before={report.coverage_before} after={report.coverage_after} />
            </Stat>
            <Stat label="Endpoints">{formatInt(report.endpoints?.length ?? 0)}</Stat>
            <Stat label="Files patched">{formatInt(report.patches?.length ?? 0)}</Stat>
          </div>

          {(report.regression_alerts?.length ?? 0) > 0 && (
            <section
              aria-label="Regression alerts"
              className="rounded-lg border border-red-300 bg-red-50 p-4 text-sm text-red-950"
            >
              <h2 className="mb-1 font-semibold">Regression alerts</h2>
              <ul className="list-disc space-y-0.5 pl-5">
                {report.regression_alerts!.map((a) => (
                  <li key={a}>{a}</li>
                ))}
              </ul>
            </section>
          )}

          {(report.gaps?.length ?? 0) > 0 && (
            <section
              aria-label="Coverage gaps"
              className="rounded-lg border border-slate-200 bg-white p-4 text-sm"
            >
              <h2 className="mb-1 font-semibold text-slate-900">Not instrumented</h2>
              <ul className="list-disc space-y-0.5 pl-5 text-slate-700">
                {report.gaps!.map((g) => (
                  <li key={g}>{g}</li>
                ))}
              </ul>
            </section>
          )}

          <section aria-labelledby="patch-title" className="space-y-3">
            <h2 id="patch-title" className="text-base font-semibold text-slate-900">
              Patch
            </h2>
            {(report.patches?.length ?? 0) === 0 ? (
              <p className="text-sm text-slate-500">This scan changed no files.</p>
            ) : (
              report.patches!.map((p) => (
                <DiffViewer
                  key={p.file}
                  file={p.file}
                  diff={p.diff ?? ""}
                  added={p.added_lines}
                  removed={p.removed_lines}
                />
              ))
            )}
          </section>

          <section aria-labelledby="nodes-title" className="space-y-2">
            <h2 id="nodes-title" className="text-base font-semibold text-slate-900">
              Node reports
            </h2>
            {(report.agent_reports?.length ?? 0) === 0 ? (
              <p className="text-sm text-slate-500">No node reports were recorded.</p>
            ) : (
              report.agent_reports!.map((a, i) => (
                <AgentReportView key={`${a.agent}-${i}`} report={a} />
              ))
            )}
          </section>

          {(report.endpoints?.length ?? 0) > 0 && (
            <section aria-labelledby="eps-title">
              <h2 id="eps-title" className="mb-2 text-base font-semibold text-slate-900">
                Endpoints in this scan
              </h2>
              <ul className="flex flex-wrap gap-2 text-xs">
                {report.endpoints!.map((e) => (
                  <li key={e.endpoint_id} className="rounded bg-slate-100 px-2 py-1 text-slate-800">
                    {e.name}
                  </li>
                ))}
              </ul>
              <Link to="/endpoints" className="mt-2 inline-block text-sm text-indigo-700 underline">
                Rename or review on the Endpoints page
              </Link>
            </section>
          )}
        </>
      )}
    </section>
  );
}

function BackLink() {
  return (
    <Link to="/scans" className="mb-3 inline-block text-sm text-indigo-700 underline">
      ← All scans
    </Link>
  );
}

function Stat({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4">
      <div className="text-xs font-medium text-slate-500">{label}</div>
      <div className="mt-1 text-xl font-semibold text-slate-900">{children}</div>
    </div>
  );
}

function NeedsHuman({ report }: { report: ScanReport }) {
  const { reason, check, attempts } = needsHumanReason(report);
  return (
    <div
      role="alert"
      aria-label="Needs a human"
      className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950"
    >
      <p className="font-semibold">
        Needs a human: the patch didn't pass verification
        {attempts ? ` after ${attempts} attempts` : ""}, so nothing was committed.
      </p>
      <dl className="mt-2 grid gap-x-4 gap-y-1 sm:grid-cols-[auto_1fr]">
        <dt className="font-medium">Failing check</dt>
        <dd data-testid="failing-check">{check}</dd>
        <dt className="font-medium">Reason</dt>
        <dd data-testid="needs-human-reason">{reason}</dd>
      </dl>
    </div>
  );
}

function Stepper({
  statuses,
  live,
}: {
  statuses: Record<ScanNode, NodeStatus>;
  live: ReturnType<typeof useScanProgress>;
}) {
  return (
    <nav aria-label="Scan progress">
      <ol className="flex flex-wrap items-start gap-y-3">
        {SCAN_NODES.map((node, i) => {
          const st = statuses[node];
          const detail = live[node]?.detail;
          return (
            <li
              key={node}
              data-node={node}
              data-status={st}
              aria-current={st === "running" ? "step" : undefined}
              className="flex items-center"
            >
              <div className="flex w-24 flex-col items-center text-center">
                <span aria-hidden="true" className={`h-4 w-4 rounded-full border-2 ${DOT[st]}`} />
                <span className="mt-1 text-xs font-medium text-slate-800">{NODE_LABEL[node]}</span>
                <span className="text-[11px] text-slate-500">{humanize(st)}</span>
                {detail && (
                  <span className="mt-0.5 line-clamp-2 text-[11px] text-slate-500" title={detail}>
                    {detail}
                  </span>
                )}
              </div>
              {i < SCAN_NODES.length - 1 && (
                <span aria-hidden="true" className="-mx-6 mb-8 h-0.5 w-8 bg-slate-200" />
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

function AgentReportView({ report: a }: { report: AgentReport }) {
  const findings = a.findings ?? [];
  const actions = a.actions ?? [];
  const errors = a.errors ?? [];
  return (
    <details
      className="rounded-lg border border-slate-200 bg-white text-sm open:shadow-sm"
      data-agent={a.agent}
    >
      <summary className="flex cursor-pointer flex-wrap items-center gap-3 px-3 py-2">
        <span className="font-medium text-slate-900">{NODE_LABEL[nodeOf(a.agent)]}</span>
        <span className="font-mono text-xs text-slate-500">{a.agent}</span>
        <span className="text-xs text-slate-600">
          {findings.length} found · {actions.length} actions
        </span>
        {errors.length > 0 && (
          <span className="text-xs font-medium text-red-700">
            {errors.length} {errors.length === 1 ? "error" : "errors"}
          </span>
        )}
        <span className="ml-auto text-xs tabular-nums text-slate-500">
          {formatInt((a.tokens_in ?? 0) + (a.tokens_out ?? 0))} tokens ·{" "}
          {formatUsd(a.cost_usd ?? 0)}
        </span>
      </summary>
      <div className="space-y-2 border-t border-slate-100 px-3 py-2 text-xs text-slate-700">
        {errors.length > 0 && (
          <ul className="space-y-0.5 text-red-800" aria-label="Errors">
            {errors.map((e, i) => (
              <li key={i}>{e}</li>
            ))}
          </ul>
        )}
        {actions.length > 0 && (
          <ul className="space-y-0.5" aria-label="Actions">
            {actions.map((act, i) => (
              <li key={i}>
                <span className="font-medium">{String(act.action ?? "")}</span> —{" "}
                {String(act.reason ?? "")}
                {act.file ? (
                  <span className="font-mono text-slate-500"> ({String(act.file)})</span>
                ) : null}
              </li>
            ))}
          </ul>
        )}
        {findings.length > 0 && (
          <ul className="space-y-0.5" aria-label="Found">
            {findings.map((f, i) => (
              <li key={i}>
                {String(f.kind ?? "item")}
                {f.file ? (
                  <span className="font-mono text-slate-500">
                    {" "}
                    {String(f.file)}
                    {f.line ? `:${String(f.line)}` : ""}
                  </span>
                ) : null}
                {f.source ? ` · ${String(f.source)}` : ""}
              </li>
            ))}
          </ul>
        )}
        {errors.length + actions.length + findings.length === 0 && (
          <p className="text-slate-500">Nothing to report.</p>
        )}
      </div>
    </details>
  );
}
