// Sensor monitor (D01-T03): runs the agent (replay by default; the job instruments first if
// needed, M13-Q1) and watches the sensors live: KPI tiles, charts (lazy Recharts) and a live
// findings feed (SSE) linking to the existing finding detail and session tree.
import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useApi } from "../../api/context";
import type {
  DemoJob,
  DemoTarget,
  DemoTelemetry,
  FindingSummary,
  Severity,
  StreamEvent,
} from "../../api/types";
import { useApiQuery } from "../../api/useApiQuery";
import { SeverityBadge } from "../../components/Badges";
import { EmptyState, ErrorState, Loading } from "../../components/States";
import { formatDuration, formatInt, formatUsd, humanize } from "../../format";
import { useStream } from "../../stream/useStream";
import { SEVERITY_COLOR, SEVERITY_ORDER } from "../../theme";
import type { ChartKind } from "./MonitorCharts";
import { REFUSAL_NOTE, belongsToJob, endpointLabel, isActive, plural } from "./model";
import {
  activity,
  estimateText,
  findingsOverTime,
  latencyHistogram,
  liveLatency,
  percentile,
  sensorSeverity,
  sensorsIn,
  tokenSteps,
  type Row,
} from "./monitorData";
import { getJobId, getMode, instrumentPath, setJobId } from "./store";
import { btn, primary } from "./styles";
import { isClaudeCode, targetInfo } from "./targetInfo";
import { Kpi, ModeTag, Panel, SensorChip, StepRail } from "./ui";
import { useJob } from "./useJob";

const MonitorChart = lazy(() => import("./MonitorCharts"));
const TELEMETRY_POLL_MS = 1500;

function Chart({
  title,
  kind,
  data,
  series,
  columns,
  height = 240,
  empty,
}: {
  title: string;
  kind: ChartKind;
  data: Row[];
  series?: string[];
  columns: string[];
  height?: number;
  empty: string;
}) {
  return (
    <Panel title={title}>
      {data.length === 0 ? (
        <p className="py-10 text-center text-sm text-slate-500">{empty}</p>
      ) : (
        <figure data-chart={kind}>
          <div aria-hidden="true" style={{ height }}>
            <Suspense fallback={null}>
              <MonitorChart kind={kind} data={data} series={series} height={height} />
            </Suspense>
          </div>
          <table className="sr-only">
            <caption>{title}</caption>
            <thead>
              <tr>
                {columns.map((c) => (
                  <th key={c} scope="col">
                    {humanize(c)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.map((row, i) => (
                <tr key={i}>
                  {columns.map((c) => (
                    <td key={c}>{String(row[c] ?? 0)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </figure>
      )}
    </Panel>
  );
}

function SeverityCounts({ counts }: { counts: Record<Severity, number> }) {
  return (
    <span className="flex flex-wrap gap-2" data-testid="severity-counts">
      {SEVERITY_ORDER.map((s) => (
        <span key={s} className="inline-flex items-center gap-1" data-severity={s}>
          <span
            aria-hidden="true"
            className="inline-block h-2 w-2 rounded-sm"
            style={{ background: SEVERITY_COLOR[s] }}
          />
          {humanize(s)} <span className="tabular-nums text-slate-900">{counts[s]}</span>
        </span>
      ))}
    </span>
  );
}

function Feed({
  items,
  claudeCode,
  label,
  names,
}: {
  items: FindingSummary[];
  claudeCode: boolean;
  label: string;
  names: Map<string, string>;
}) {
  if (items.length === 0)
    return <p className="py-6 text-center text-sm text-slate-500">No findings yet.</p>;
  return (
    <ol aria-label={label} className="max-h-[640px] divide-y divide-slate-100 overflow-y-auto">
      {items.map((f) => (
        <li key={f.finding_id} data-sensor={f.sensor} data-severity={f.severity} className="py-2">
          <Link
            to={`/findings/${encodeURIComponent(f.finding_id)}`}
            className="block rounded px-1 hover:bg-slate-100 focus-visible:outline-2 focus-visible:outline-indigo-600"
          >
            <div className="flex flex-wrap items-center gap-2">
              <SeverityBadge severity={f.severity} />
              <SensorChip sensor={f.sensor} />
              <span
                className="truncate font-mono text-xs text-slate-600"
                data-testid="feed-endpoint"
              >
                {endpointLabel(f, names)}
              </span>
            </div>
            <p className="mt-1 text-sm font-medium text-slate-900">{f.title}</p>
            {f.text?.why && <p className="line-clamp-1 text-xs text-slate-600">{f.text.why}</p>}
            {claudeCode && f.sensor === "prompt_injection" && (
              <p className="mt-1 text-xs text-emerald-800" data-testid="refusal-note">
                {REFUSAL_NOTE}
              </p>
            )}
          </Link>
        </li>
      ))}
    </ol>
  );
}

export function MonitorPage() {
  const { target: targetId = "" } = useParams();
  const api = useApi();
  const targets = useApiQuery(() => api.listDemoTargets(), [api]);
  const target: DemoTarget | undefined = targets.data?.find((t) => t.id === targetId);
  const [mode] = useState(getMode);
  const endpoints = useApiQuery(() => api.listEndpoints(), [api]);
  const endpointNames = useMemo(
    () => new Map((endpoints.data ?? []).map((e) => [e.endpoint_id, e.name])),
    [endpoints.data],
  );
  const [tele, setTele] = useState<DemoTelemetry | null>(null);
  const [feed, setFeed] = useState<FindingSummary[]>([]);
  // call → alert latency, measured as findings arrive on the stream (by finding id)
  const [latency, setLatency] = useState<Record<string, number>>({});
  const jobRef = useRef<DemoJob | null>(null);

  const loadTelemetry = useCallback(
    async (job: DemoJob) => {
      try {
        const t = await api.getDemoTelemetry(job.job_id);
        if (jobRef.current && jobRef.current.job_id !== job.job_id) return;
        setTele(t);
        if (t.findings > 0) {
          const sessions = new Set(t.sessions);
          const page = await api.listFindings({ sort: "recent", limit: 200 });
          const mine = page.items.filter((f) => sessions.has(f.session_id));
          setFeed((prev) => {
            const have = new Map(prev.map((f) => [f.finding_id, f]));
            for (const f of mine) have.set(f.finding_id, f);
            return [...have.values()].sort((a, b) =>
              (b.created_at ?? "").localeCompare(a.created_at ?? ""),
            );
          });
        }
      } catch {
        // keep the last numbers; the next poll retries
      }
    },
    [api],
  );

  const onDone = useCallback(
    (job: DemoJob) => {
      targets.reload();
      endpoints.reload();
      void loadTelemetry(job);
    },
    [targets, endpoints, loadTelemetry],
  );
  const { job, error, starting, start, follow } = useJob(targetId, onDone);
  useEffect(() => {
    jobRef.current = job;
  });

  // Resume: a running job for this target, else the last run this browser started.
  const begun = useRef(false);
  useEffect(() => {
    if (!target || begun.current) return;
    begun.current = true;
    void (async () => {
      const ids = [target.active_job, getJobId(target.id, "run")].filter(Boolean) as string[];
      for (const id of ids) {
        const j = await follow(id);
        if (j && j.action !== "instrument") {
          if (isActive(j)) void loadTelemetry(j);
          return;
        }
      }
    })();
  }, [target, follow, loadTelemetry]);

  // Live: poll the telemetry while the run is active.
  useEffect(() => {
    if (!job || !isActive(job)) return;
    const timer = setInterval(() => void loadTelemetry(job), TELEMETRY_POLL_MS);
    return () => clearInterval(timer);
  }, [job, loadTelemetry]);

  // Live feed: findings arrive on the SSE stream as the sensors raise them.
  const onFinding = useCallback((event: StreamEvent) => {
    if (event.type !== "finding.new" && event.type !== "finding.updated") return;
    const current = jobRef.current;
    if (!current || !belongsToJob(current, event.finding)) return;
    const f = event.finding;
    setFeed((prev) => [f, ...prev.filter((x) => x.finding_id !== f.finding_id)]);
    if (event.type === "finding.new") {
      const ms = liveLatency(f.created_at, Date.now());
      if (ms !== null)
        setLatency((prev) => (f.finding_id in prev ? prev : { ...prev, [f.finding_id]: ms }));
    }
  }, []);
  useStream(onFinding, ["finding.new", "finding.updated"]);

  const run = async () => {
    setTele(null);
    setFeed([]);
    setLatency({});
    const created = await start("run", mode);
    if (created) setJobId(targetId, "run", created.job_id);
  };

  const latencies = useMemo(() => Object.values(latency), [latency]);
  const charts = useMemo(
    () =>
      tele && {
        sensors: sensorsIn(tele),
        overTime: findingsOverTime(tele),
        sensorSeverity: sensorSeverity(tele),
        activity: activity(tele),
        latency: latencyHistogram(latencies),
        tokens: tokenSteps(tele),
      },
    [tele, latencies],
  );

  if (targets.error && !targets.data)
    return <ErrorState error={targets.error} onRetry={targets.reload} />;
  if (!targets.data) return <Loading label="Loading demo target" />;
  if (!target)
    return (
      <EmptyState title="Unknown demo target">
        No target “{targetId}”. <Link to="/demo">Back to the demo</Link>.
      </EmptyState>
    );

  const cc = isClaudeCode(target);
  const info = targetInfo(target);
  const fired = new Set(feed.map((f) => f.sensor));
  const injection = feed.find((f) => f.sensor === "prompt_injection");
  const active = !!job && isActive(job);
  const t = tele;
  const exact = t ? t.tokens.input + t.tokens.output : 0;
  const cost = t?.tokens.cost_usd ?? t?.tokens.reported_cost_usd ?? null;

  return (
    <section aria-labelledby="page-title" className="mx-auto max-w-[1800px] space-y-5">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-sm font-medium uppercase tracking-wide text-indigo-700">
            Step 2 · Sensor monitor
          </p>
          <h1 id="page-title" className="text-3xl font-semibold tracking-tight text-slate-900">
            {target.display_name}
          </h1>
          <p className="mt-1 text-base text-slate-600">
            {info.framework} · {target.title ?? info.does}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <ModeTag mode={job?.mode ?? mode} />
          <a className={btn} href={instrumentPath(target.id)}>
            Instrument page
          </a>
          {job?.session_id && (
            <Link
              className={btn}
              to={`/sessions/${encodeURIComponent(job.session_id)}`}
              data-testid="session-link"
            >
              Open session (call tree)
            </Link>
          )}
          <button
            type="button"
            className={primary}
            onClick={() => void run()}
            disabled={starting || active}
          >
            {active ? "Running…" : job ? "Run agent again" : "Run agent"}
          </button>
        </div>
      </header>

      <Panel
        title="Agent run"
        actions={
          job && (
            <span className="text-sm text-slate-600" data-testid="job-status">
              {active ? "running…" : job.status}
            </span>
          )
        }
      >
        {job ? (
          <StepRail
            steps={job.steps}
            label={`Run steps for ${target.display_name}`}
            detail={(s) => (s.detail ? plural(s.detail) : null)}
          />
        ) : (
          <EmptyState title="No run yet">
            Press <strong>Run agent</strong> to run {target.display_name} (
            {mode === "replay" ? "replay: offline, free" : "live: costs money"}). Telltale
            instruments it first if needed.
          </EmptyState>
        )}
        <div className="mt-3 flex flex-wrap items-center gap-2 text-sm text-slate-600">
          <span>Expected sensors:</span>
          {target.expected_sensors.map((s) => (
            <span key={s} data-expected={s} data-fired={fired.has(s) ? "yes" : "no"}>
              <SensorChip sensor={s} />
              {fired.has(s) && (
                <span className="ml-0.5 text-emerald-700" aria-label="fired">
                  ✓
                </span>
              )}
            </span>
          ))}
        </div>
      </Panel>

      {error && (
        <p
          role="alert"
          className="rounded border border-red-200 bg-red-50 p-2 text-sm text-red-800"
        >
          {error}
        </p>
      )}
      {job?.status === "failed" && (
        <div
          role="alert"
          data-testid="run-failed"
          className="rounded-xl border border-red-300 bg-red-50 p-4 text-red-900"
        >
          <h2 className="text-base font-semibold">The run failed</h2>
          <p className="mt-1 font-mono text-sm">{job.error ?? "unknown error"}</p>
          <button
            type="button"
            className={`${primary} mt-3`}
            onClick={() => void run()}
            disabled={starting}
          >
            Retry
          </button>
        </div>
      )}

      {job && (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6">
            <Kpi label="Events captured" value={formatInt(t?.events ?? 0)} testId="kpi-events" />
            <Kpi
              label="Findings"
              value={formatInt(t?.findings ?? 0)}
              testId="kpi-findings"
              sub={t && <SeverityCounts counts={t.by_severity} />}
            />
            <Kpi label="Needs review" value={formatInt(t?.needs_review ?? 0)} testId="kpi-review" />
            <Kpi
              label="Attention reduction"
              testId="kpi-attention"
              value={t?.attention_ratio ? `${t.attention_ratio.toFixed(1)}×` : "—"}
              sub={
                t
                  ? `${formatInt(t.events)} events → ${formatInt(t.needs_review)} to review`
                  : undefined
              }
            />
            <Kpi
              label="Call → alert p95"
              testId="kpi-latency"
              value={formatDuration(percentile(latencies, 0.95))}
              sub={
                latencies.length
                  ? `p50 ${formatDuration(percentile(latencies, 0.5))} · ${latencies.length} alerts measured live`
                  : "measured live while the run streams"
              }
            />
            <Kpi
              label="Tokens"
              testId="kpi-tokens"
              value={formatInt(exact)}
              sub={
                <>
                  {t && t.tokens.estimated > 0 && (
                    <span title="Estimated for calls that reported no usage: a lower bound, never priced">
                      {estimateText(t.tokens.estimated)} estimated ·{" "}
                    </span>
                  )}
                  {cost === null && (job.mode ?? mode) === "replay"
                    ? "replay · no cost"
                    : `cost ${formatUsd(cost)}`}
                </>
              }
            />
          </div>

          {cc && (
            <p
              className="rounded-xl border border-emerald-300 bg-emerald-50 p-3 text-sm text-emerald-900"
              data-testid="refusal-banner"
            >
              {REFUSAL_NOTE}
              {injection?.severity === "medium" &&
                " Shown as medium (D-20): it was found on the way in and no later action used it."}
            </p>
          )}

          <div className="grid gap-5 xl:grid-cols-3">
            <div className="grid gap-5 md:grid-cols-2 xl:col-span-2">
              <Chart
                title="Findings over time, by sensor"
                kind="overTime"
                data={charts?.overTime ?? []}
                series={charts?.sensors}
                columns={["t", ...(charts?.sensors ?? [])]}
                empty="No findings yet."
              />
              <Chart
                title="Findings by sensor and severity"
                kind="sensorSeverity"
                data={charts?.sensorSeverity ?? []}
                columns={["name", "high", "medium", "low", "info"]}
                empty="No findings yet."
              />
              <Chart
                title="Inlet / outlet activity"
                kind="activity"
                data={charts?.activity ?? []}
                columns={["t", "inlet", "outlet"]}
                empty="No events yet."
              />
              <Chart
                title="Call → alert latency"
                kind="latency"
                data={charts?.latency ?? []}
                columns={["bin", "findings"]}
                empty="Measured live: run the agent with this page open."
              />
              <div className="md:col-span-2">
                <Chart
                  title="Tokens per model call"
                  kind="tokens"
                  data={charts?.tokens ?? []}
                  columns={["step", "input", "output", "estimated"]}
                  height={220}
                  empty={
                    cc
                      ? "Claude Code hooks carry tool calls, not model calls: no per-call tokens."
                      : "No model calls yet."
                  }
                />
              </div>
            </div>
            <Panel title="Live findings">
              <Feed
                items={feed}
                claudeCode={cc}
                label={`Live findings for ${target.display_name}`}
                names={endpointNames}
              />
            </Panel>
          </div>
        </>
      )}
    </section>
  );
}
