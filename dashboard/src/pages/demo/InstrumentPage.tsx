// Instrument page (D01-T02): installs Telltale into one demo repo live. On open it resumes the
// target's instrument job (a running one, or the last one this browser started) or starts one,
// streams its steps, then shows the endpoints captured, the code changes (per-file diff tabs),
// the sensor map and coverage. The Claude Code target is instrumented via hooks instead.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useApi } from "../../api/context";
import type { DemoJob, DemoTarget, Endpoint, ScanReport } from "../../api/types";
import { useApiQuery } from "../../api/useApiQuery";
import { DiffViewer } from "../../components/DiffViewer";
import { EmptyState, ErrorState, Loading } from "../../components/States";
import { formatPct, humanize } from "../../format";
import { SENSOR_ORDER, sensorColor } from "../../theme";
import {
  HOOK_ENDPOINTS,
  instrumentResult,
  isActive,
  splitGitDiff,
  stepDetail,
  type DemoEndpoint,
  type FilePatch,
  type InstrumentResult,
} from "./model";
import { getJobId, getMode, monitorPath, setJobId } from "./store";
import { btn, primary } from "./styles";
import { isClaudeCode, targetInfo } from "./targetInfo";
import { Kpi, ModeTag, Panel, SensorChip, StepRail } from "./ui";
import { useJob } from "./useJob";

type Fit = "fitted" | "unfitted" | "removed";
const fitOf = (e: Pick<Endpoint, "status">): Fit =>
  e.status === "removed" ? "removed" : e.status === "active" || !e.status ? "fitted" : "unfitted";

interface Row {
  id: string;
  name: string;
  position: string;
  kind: string;
  location: string;
  sensors: string[];
  fit: Fit;
  source: string;
}

function rows(result: InstrumentResult, endpoints: Endpoint[] | undefined): Row[] {
  const listed: DemoEndpoint[] = result.endpoints ?? [];
  const byId = new Map((endpoints ?? []).map((e) => [e.endpoint_id, e]));
  return listed.map((d) => {
    const e = byId.get(d.endpoint_id);
    const line = (e?.unfitted as { line?: number } | null | undefined)?.line;
    const location = e?.file
      ? `${e.file}${line ? `:${line}` : ""}${e.symbol ? ` › ${e.symbol}` : ""}`
      : "—";
    return {
      id: d.endpoint_id,
      name: (e?.name ?? d.name).replace(/^.*?› /, ""),
      position: e?.position ?? d.position,
      kind: e?.kind ?? d.kind,
      location,
      sensors: e?.sensor_profile ?? [],
      fit: e ? fitOf(e) : "fitted",
      source: d.source === "scanner" ? "scanner" : "manifest",
    };
  });
}

function EndpointTable({ data }: { data: Row[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm" aria-label="Endpoints captured">
        <thead className="text-left text-xs uppercase tracking-wide text-slate-500">
          <tr>
            <th scope="col" className="py-2 pr-3">
              Endpoint
            </th>
            <th scope="col" className="py-2 pr-3">
              Inlet / outlet
            </th>
            <th scope="col" className="py-2 pr-3">
              Kind
            </th>
            <th scope="col" className="py-2 pr-3">
              File
            </th>
            <th scope="col" className="py-2 pr-3">
              Sensors applied
            </th>
            <th scope="col" className="py-2 pr-3">
              Status
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {data.map((r) => (
            <tr key={r.id} data-endpoint={r.id}>
              <th scope="row" className="py-2 pr-3 text-left font-mono font-medium text-slate-900">
                {r.name}
              </th>
              <td className="py-2 pr-3">
                <span
                  className={`rounded px-1.5 py-0.5 text-xs font-medium ${
                    r.position === "inlet"
                      ? "bg-sky-50 text-sky-800"
                      : r.position === "outlet"
                        ? "bg-orange-50 text-orange-900"
                        : "bg-slate-100 text-slate-700"
                  }`}
                >
                  {r.position === "inlet"
                    ? "↘ inlet"
                    : r.position === "outlet"
                      ? "↗ outlet"
                      : r.position}
                </span>
              </td>
              <td className="py-2 pr-3 text-slate-700">{humanize(r.kind)}</td>
              <td className="py-2 pr-3 font-mono text-xs text-slate-600">{r.location}</td>
              <td className="py-2 pr-3">
                <span className="flex flex-wrap gap-1">
                  {r.sensors.length === 0 ? (
                    <span className="text-xs text-slate-500">—</span>
                  ) : (
                    r.sensors.map((s) => <SensorChip key={s} sensor={s} />)
                  )}
                </span>
              </td>
              <td className="py-2 pr-3">
                <span
                  data-testid="fit"
                  className={`text-xs font-medium ${
                    r.fit === "fitted" ? "text-emerald-700" : "text-amber-700"
                  }`}
                >
                  {r.fit === "fitted" ? "✓ fitted" : `! ${r.fit}`}
                </span>
                <span className="ml-1 text-xs text-slate-500">({r.source})</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Which sensor watches which inlet/outlet: endpoints × sensors matrix. */
function SensorMap({ data }: { data: { name: string; position: string; sensors: string[] }[] }) {
  const used = SENSOR_ORDER.filter((s) => data.some((r) => r.sensors.includes(s)));
  const extra = [
    ...new Set(data.flatMap((r) => r.sensors).filter((s) => !used.includes(s as never))),
  ];
  const sensors: string[] = [...used, ...extra];
  if (sensors.length === 0) return <p className="text-sm text-slate-500">No sensors assigned.</p>;
  return (
    <div className="overflow-x-auto">
      <table className="text-sm" aria-label="Sensor map" data-testid="sensor-map">
        <thead>
          <tr>
            <th scope="col" className="py-1 pr-3 text-left text-xs text-slate-500">
              Inlet / outlet
            </th>
            {sensors.map((s) => (
              <th key={s} scope="col" className="px-2 py-1 text-xs font-medium text-slate-700">
                <SensorChip sensor={s} />
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.map((r) => (
            <tr key={r.name} className="border-t border-slate-100">
              <th scope="row" className="py-1.5 pr-3 text-left font-mono text-xs text-slate-800">
                <span aria-hidden="true" className="mr-1 text-slate-500">
                  {r.position === "inlet" ? "↘" : r.position === "outlet" ? "↗" : "•"}
                </span>
                {r.name}
              </th>
              {sensors.map((s) => (
                <td key={s} className="px-2 py-1.5 text-center">
                  {r.sensors.includes(s) ? (
                    <span
                      className="font-semibold"
                      style={{ color: sensorColor(s) }}
                      title={`${humanize(s)} watches ${r.name}`}
                    >
                      ●<span className="sr-only">watched</span>
                    </span>
                  ) : (
                    <span className="text-slate-300" aria-hidden="true">
                      ·
                    </span>
                  )}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function DiffTabs({ patches }: { patches: FilePatch[] }) {
  const [active, setActive] = useState(0);
  if (patches.length === 0) return <p className="text-sm text-slate-500">No code changes.</p>;
  const current = patches[Math.min(active, patches.length - 1)]!;
  return (
    <div>
      <div role="tablist" aria-label="Changed files" className="mb-3 flex flex-wrap gap-1">
        {patches.map((p, i) => (
          <button
            key={p.file}
            type="button"
            role="tab"
            aria-selected={i === active}
            onClick={() => setActive(i)}
            className={`rounded-md px-2.5 py-1 font-mono text-xs ${
              i === active
                ? "bg-indigo-600 text-white"
                : "bg-slate-100 text-slate-700 hover:bg-slate-200"
            }`}
          >
            {p.file} <span className="text-emerald-700">{i === active ? "" : `+${p.added}`}</span>
          </button>
        ))}
      </div>
      <div role="tabpanel" aria-label={current.file}>
        <DiffViewer
          file={current.file}
          diff={current.diff}
          added={current.added}
          removed={current.removed}
        />
      </div>
    </div>
  );
}

function HooksView({ hooks, settingsPath }: { hooks: string[]; settingsPath?: string }) {
  return (
    <Panel title="Instrumented via hooks">
      <p className="mb-3 text-sm text-slate-700">
        Claude Code is a closed binary, so Telltale does not patch code. It installs{" "}
        <strong>Claude Code hooks</strong> in the project&apos;s{" "}
        <code className="font-mono text-xs">{settingsPath ?? ".claude/settings.json"}</code>: every
        hook event is sent to Telltale, where it becomes an inlet or outlet that the sensors read.
      </p>
      <table className="w-full text-sm" aria-label="Hook endpoints">
        <thead className="text-left text-xs uppercase tracking-wide text-slate-500">
          <tr>
            <th scope="col" className="py-2 pr-3">
              Hook event
            </th>
            <th scope="col" className="py-2 pr-3">
              Inlet / outlet
            </th>
            <th scope="col" className="py-2 pr-3">
              What it captures
            </th>
            <th scope="col" className="py-2 pr-3">
              Sensors applied
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {hooks.map((h) => {
            const info = HOOK_ENDPOINTS[h];
            return (
              <tr key={h} data-hook={h}>
                <th scope="row" className="py-2 pr-3 text-left font-mono text-slate-900">
                  {h}
                </th>
                <td className="py-2 pr-3 text-slate-700">{info?.position ?? "—"}</td>
                <td className="py-2 pr-3 text-slate-700">{info?.captures ?? "Hook event"}</td>
                <td className="py-2 pr-3">
                  <span className="flex flex-wrap gap-1">
                    {(info?.sensors ?? []).map((s) => (
                      <SensorChip key={s} sensor={s} />
                    ))}
                  </span>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </Panel>
  );
}

function Failure({ job, onRetry, busy }: { job: DemoJob; onRetry: () => void; busy: boolean }) {
  const failed = job.steps.find((s) => s.status === "failed");
  const needsHuman = /needs a human/i.test(job.error ?? "");
  return (
    <div
      role="alert"
      data-testid="instrument-failed"
      className="rounded-xl border border-red-300 bg-red-50 p-4 text-red-900"
    >
      <h2 className="text-base font-semibold">
        {needsHuman ? "The scanner needs a human" : "Instrumentation failed"}
        {failed ? ` at “${humanize(failed.step)}”` : ""}
      </h2>
      <p className="mt-1 font-mono text-sm" data-testid="failing-check">
        {job.error ?? failed?.detail ?? "unknown error"}
      </p>
      <button type="button" className={`${primary} mt-3`} onClick={onRetry} disabled={busy}>
        Retry
      </button>
    </div>
  );
}

export function InstrumentPage() {
  const { target: targetId = "" } = useParams();
  const api = useApi();
  const targets = useApiQuery(() => api.listDemoTargets(), [api]);
  const target: DemoTarget | undefined = targets.data?.find((t) => t.id === targetId);
  const [mode] = useState(getMode);
  const [epTick, setEpTick] = useState(0);
  const endpoints = useApiQuery(() => api.listEndpoints(), [api, epTick]);
  const [scan, setScan] = useState<ScanReport | null>(null);
  const onDone = useCallback(
    (job: DemoJob) => {
      setEpTick((n) => n + 1);
      targets.reload();
      const r = instrumentResult(job);
      const scanId = (r as { scan_id?: string } | null)?.scan_id;
      if (r && !r.diff && scanId) {
        api
          .getScan(scanId)
          .then(setScan)
          .catch(() => undefined);
      }
    },
    [api, targets],
  );
  const { job, error, starting, start, follow } = useJob(targetId, onDone);
  const begun = useRef(false);

  // Resume or start once the target is known.
  useEffect(() => {
    if (!target || begun.current) return;
    begun.current = true;
    void (async () => {
      if (target.active_job) {
        const j = await follow(target.active_job);
        if (j) return;
      }
      const saved = getJobId(target.id, "instrument");
      if (saved && target.instrumented) {
        const j = await follow(saved);
        if (j && j.action === "instrument") return;
      }
      const created = await start("instrument", mode);
      if (created) setJobId(target.id, "instrument", created.job_id);
    })();
  }, [target, follow, start, mode]);

  const retry = async () => {
    setScan(null);
    const created = await start("instrument", mode);
    if (created) setJobId(targetId, "instrument", created.job_id);
  };

  const result = instrumentResult(job ?? undefined);
  const done = job?.status === "done" && result;
  const diffText = result?.diff;
  const patches = useMemo(() => {
    if (diffText) return splitGitDiff(diffText);
    return (scan?.patches ?? []).map((p) => ({
      file: p.file,
      diff: p.diff ?? "",
      added: p.added_lines ?? 0,
      removed: p.removed_lines ?? 0,
    }));
  }, [diffText, scan]);
  const table = useMemo(
    () => (result ? rows(result, endpoints.data) : []),
    [result, endpoints.data],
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
  return (
    <section aria-labelledby="page-title" className="mx-auto max-w-[1800px] space-y-5">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-sm font-medium uppercase tracking-wide text-indigo-700">
            Step 1 · Instrument
          </p>
          <h1 id="page-title" className="text-3xl font-semibold tracking-tight text-slate-900">
            {target.display_name}
          </h1>
          <p className="mt-1 text-base text-slate-600">
            {info.framework} · {info.does}
          </p>
        </div>
        <div className="flex items-center gap-3">
          <ModeTag mode={job?.mode ?? mode} />
          <a className={primary} href={monitorPath(target.id)} target="_blank" rel="noopener">
            Sensor monitor <span aria-hidden="true">↗</span>
          </a>
        </div>
      </header>

      <Panel
        title={cc ? "Installing Telltale hooks" : "Installing Telltale"}
        actions={
          job && (
            <span className="text-sm text-slate-600" data-testid="job-status">
              {isActive(job) ? "running…" : job.status}
            </span>
          )
        }
      >
        {job ? (
          <StepRail
            steps={job.steps}
            label={`Instrument steps for ${target.display_name}`}
            detail={(s) => stepDetail(s.step, s.detail, result)}
          />
        ) : (
          <p className="text-sm text-slate-500">
            {starting ? "Starting…" : "Waiting for the job…"}
          </p>
        )}
        {result?.summary && (
          <p className="mt-3 text-sm text-slate-700" data-testid="instrument-summary">
            {result.summary}
          </p>
        )}
      </Panel>

      {error && (
        <p
          role="alert"
          className="rounded border border-red-200 bg-red-50 p-2 text-sm text-red-800"
        >
          {error}{" "}
          <button type="button" className={btn} onClick={() => void retry()}>
            Retry
          </button>
        </p>
      )}
      {job?.status === "failed" && (
        <Failure job={job} onRetry={() => void retry()} busy={starting} />
      )}

      {done && cc && (
        <HooksView
          hooks={result.hooks ?? []}
          settingsPath={(result as { settings_path?: string }).settings_path}
        />
      )}

      {done && !cc && (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <Kpi
              label="Endpoints captured"
              value={result.endpoint_count ?? table.length}
              testId="kpi-endpoints"
              sub={`${table.filter((r) => r.position === "inlet").length} inlets · ${
                table.filter((r) => r.position === "outlet").length
              } outlets`}
            />
            <Kpi
              label="Coverage"
              testId="kpi-coverage"
              value={
                <>
                  {formatPct(result.coverage_before)}{" "}
                  <span aria-hidden="true" className="text-slate-500">
                    →
                  </span>
                  <span className="sr-only">to</span> {formatPct(result.coverage_after)}
                </>
              }
              sub="before → after instrumentation"
            />
            <Kpi
              label="Files changed"
              value={patches.length}
              sub={
                result.branch ? (
                  <span className="font-mono">{result.branch}</span>
                ) : (
                  "already instrumented"
                )
              }
            />
            <Kpi
              label="Sensors applied"
              value={new Set(table.flatMap((r) => r.sensors)).size}
              sub="of 7"
            />
          </div>
          <Panel title="Endpoints captured">
            <EndpointTable data={table} />
          </Panel>
          <div className="grid gap-5 2xl:grid-cols-2">
            <Panel title="How the code was modified">
              <DiffTabs patches={patches} />
            </Panel>
            <Panel title="Sensor map">
              <p className="mb-2 text-sm text-slate-600">
                Which sensor watches which inlet (data coming in) and outlet (action going out).
              </p>
              <SensorMap data={table} />
            </Panel>
          </div>
        </>
      )}
    </section>
  );
}
