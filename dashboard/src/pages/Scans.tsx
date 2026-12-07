import { useCallback, useMemo, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ApiError } from "../api/client";
import { useApi } from "../api/context";
import type { ScanSummary, StreamEvent } from "../api/types";
import { useApiQuery } from "../api/useApiQuery";
import { Pill, type Tone } from "../components/Badges";
import { PageTitle } from "../components/DataTable";
import { EmptyState, ErrorState, Loading } from "../components/States";
import { formatInt, formatPct, formatTime, humanize, shortSha } from "../format";
import { liveFinished, useAllScanProgress } from "../stream/scanProgress";
import { useStream } from "../stream/useStream";

const SCAN_STATUS_TONE: Record<ScanSummary["status"], Tone> = {
  succeeded: "green",
  running: "blue",
  failed: "red",
  needs_human: "amber",
  no_change: "slate",
};

const SCAN_TYPE_TONE: Record<ScanSummary["type"], Tone> = {
  full: "blue",
  diff: "slate",
  targeted: "amber",
};

export function ScanStatus({ status }: { status: ScanSummary["status"] }) {
  return (
    <Pill tone={SCAN_STATUS_TONE[status]}>
      {status === "needs_human" ? "Needs a human" : humanize(status)}
    </Pill>
  );
}

export function ScanType({ type }: { type: ScanSummary["type"] }) {
  return <Pill tone={SCAN_TYPE_TONE[type]}>{type}</Pill>;
}

export function Coverage({ before, after }: { before?: number | null; after?: number | null }) {
  const up = (after ?? 0) > (before ?? 0);
  const down = (after ?? 0) < (before ?? 0);
  return (
    <span className="tabular-nums" data-testid="coverage">
      <span className="sr-only">Coverage </span>
      {formatPct(before)} <span aria-hidden="true">→</span>
      <span className="sr-only"> to </span>{" "}
      <span
        className={up ? "font-semibold text-emerald-700" : down ? "font-semibold text-red-700" : ""}
      >
        {formatPct(after)}
      </span>
    </span>
  );
}

const STREAM_TYPES = ["scan.progress"] as const;

export function Scans() {
  const api = useApi();
  const q = useApiQuery(() => api.listScans(), [api]);
  const live = useAllScanProgress();

  // Refresh the history when a scan finishes.
  const { reload } = q;
  const onEvent = useCallback(
    (e: StreamEvent) => {
      if (e.type === "scan.progress" && (e.node === "write" || e.status === "failed")) reload();
    },
    [reload],
  );
  useStream(onEvent, STREAM_TYPES);

  const scans = useMemo(() => q.data ?? [], [q.data]);
  const running = Object.entries(live)
    .filter(([id, p]) => !liveFinished(p) && !scans.some((s) => s.scan_id === id))
    .map(([id]) => id);

  // Timeline by commit: consecutive scans of the same repo + commit share a group.
  const groups = useMemo(() => {
    const out: { key: string; repo: string; sha: string; scans: ScanSummary[] }[] = [];
    for (const s of scans) {
      const last = out[out.length - 1];
      if (last && last.repo === s.repo_id && last.sha === s.commit_sha) last.scans.push(s);
      else
        out.push({
          key: `${s.repo_id}@${s.commit_sha}`,
          repo: s.repo_id,
          sha: s.commit_sha,
          scans: [s],
        });
    }
    return out;
  }, [scans]);

  return (
    <section aria-labelledby="page-title">
      <PageTitle>Scans</PageTitle>
      <ScanNow />
      {running.length > 0 && (
        <ul aria-label="Scans in progress" className="mb-4 space-y-1">
          {running.map((id) => (
            <li key={id} className="flex items-center gap-2 text-sm">
              <Pill tone="blue">Running</Pill>
              <Link
                to={`/scans/${encodeURIComponent(id)}`}
                className="font-mono text-indigo-700 underline"
              >
                {id}
              </Link>
            </li>
          ))}
        </ul>
      )}
      {q.error && !q.data ? (
        <ErrorState error={q.error} onRetry={q.reload} />
      ) : !q.data ? (
        <Loading label="Loading scans" />
      ) : scans.length === 0 ? (
        <EmptyState title="No scans yet">
          Scan an agent repo to find its endpoints, name them and add instrumentation.
        </EmptyState>
      ) : (
        <ol
          aria-label="Scan history by commit"
          className="relative space-y-4 border-l-2 border-slate-200 pl-6"
        >
          {groups.map((g) => (
            <li key={g.key} className="relative">
              <span
                aria-hidden="true"
                className="absolute -left-[31px] top-1.5 h-3 w-3 rounded-full border-2 border-white bg-indigo-500 ring-1 ring-slate-300"
              />
              <h2 className="text-sm font-semibold text-slate-900">
                <span className="font-mono">{shortSha(g.sha)}</span>{" "}
                <span className="font-normal text-slate-500">· {g.repo}</span>
              </h2>
              <ul className="mt-2 space-y-2">
                {g.scans.map((s) => (
                  <li
                    key={s.scan_id}
                    data-scan-id={s.scan_id}
                    className="rounded-lg border border-slate-200 bg-white p-3 text-sm"
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <Link
                        to={`/scans/${encodeURIComponent(s.scan_id)}`}
                        className="font-medium text-indigo-700 underline"
                      >
                        {humanize(s.type)} scan {s.scan_id}
                      </Link>
                      <ScanType type={s.type} />
                      <ScanStatus status={s.status} />
                      {(s.regression_alerts ?? 0) > 0 && (
                        <Pill tone="red">
                          {s.regression_alerts} regression{" "}
                          {s.regression_alerts === 1 ? "alert" : "alerts"}
                        </Pill>
                      )}
                      <span className="ml-auto text-xs text-slate-500">
                        {formatTime(s.started_at)}
                      </span>
                    </div>
                    <div className="mt-1 flex flex-wrap gap-4 text-xs text-slate-600">
                      <Coverage before={s.coverage_before} after={s.coverage_after} />
                      <span>{formatInt(s.endpoints ?? 0)} endpoints</span>
                    </div>
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

const inputClass =
  "rounded-md border border-slate-300 bg-white px-2 py-1.5 text-sm text-slate-900 focus-visible:outline-2 focus-visible:outline-indigo-600";

/** "Scan now": full or diff scan of a local repo; progress arrives over SSE. */
function ScanNow() {
  const api = useApi();
  const navigate = useNavigate();
  const [path, setPath] = useState(() => {
    try {
      return localStorage.getItem("telltale.repoPath.last") ?? "";
    } catch {
      return "";
    }
  });
  const [type, setType] = useState<"full" | "diff">("full");
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!path.trim()) {
      setError("Enter the local path of the repo to scan.");
      return;
    }
    setSending(true);
    setError(null);
    try {
      const { scan_id } = await api.startScan({ repo_path: path.trim(), type });
      try {
        localStorage.setItem("telltale.repoPath.last", path.trim());
      } catch {
        // storage unavailable
      }
      navigate(`/scans/${encodeURIComponent(scan_id)}`);
    } catch (err) {
      setError(
        err instanceof ApiError && err.status === 501
          ? "Scanning isn't available: install telltale-scanner in the server."
          : err instanceof ApiError && err.body?.detail
            ? err.body.detail
            : `Could not start the scan: ${err instanceof Error ? err.message : String(err)}`,
      );
    } finally {
      setSending(false);
    }
  };

  return (
    <form
      onSubmit={submit}
      aria-label="Scan now"
      className="mb-6 flex flex-wrap items-end gap-3 rounded-lg border border-slate-200 bg-white p-3"
    >
      <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">
        Repo path
        <input
          value={path}
          onChange={(e) => setPath(e.target.value)}
          placeholder="/path/to/agent-repo"
          className={`${inputClass} w-80 font-mono text-xs`}
        />
      </label>
      <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">
        Type
        <select
          value={type}
          onChange={(e) => setType(e.target.value as "full" | "diff")}
          className={inputClass}
        >
          <option value="full">Full</option>
          <option value="diff">Diff (since last scan)</option>
        </select>
      </label>
      <button
        type="submit"
        disabled={sending}
        className="rounded-md bg-indigo-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
      >
        {sending ? "Starting…" : "Scan now"}
      </button>
      {error && (
        <p role="alert" className="w-full text-xs text-red-700">
          {error}
        </p>
      )}
    </form>
  );
}
