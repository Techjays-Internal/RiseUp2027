import { useMemo, useState, type FormEvent, type KeyboardEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ApiError } from "../api/client";
import { useApi } from "../api/context";
import { ENDPOINT_STATUSES, type Endpoint, type EndpointStatus } from "../api/types";
import { useApiQuery } from "../api/useApiQuery";
import { Pill, type Tone } from "../components/Badges";
import { cell, DataTable, numCell, PageTitle } from "../components/DataTable";
import { EmptyState, ErrorState, Loading } from "../components/States";
import { formatInt, humanize } from "../format";
import { NAME_MAX, validateName } from "../names";

const STATUS_TONE: Record<EndpointStatus, Tone> = {
  active: "green",
  provisional: "blue",
  unfitted: "amber",
  removed: "slate",
};

const SOURCE_LABEL: Record<string, string> = {
  llm: "model",
  rule: "rule",
  human: "you",
  runtime: "runtime",
};

const REPO_PATH_KEY = (repo: string) => `telltale.repoPath.${repo}`;

function storedRepoPath(repo: string): string {
  try {
    return localStorage.getItem(REPO_PATH_KEY(repo)) ?? "";
  } catch {
    return "";
  }
}

const selectClass =
  "rounded-md border border-slate-300 bg-white px-2 py-1.5 text-sm text-slate-900 focus-visible:outline-2 focus-visible:outline-indigo-600";
const buttonClass =
  "rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-800 hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-indigo-600 disabled:opacity-50";
const primaryClass =
  "rounded-md bg-indigo-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-indigo-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600 disabled:opacity-50";

export function LockIcon() {
  return (
    <svg
      role="img"
      aria-label="Name locked"
      viewBox="0 0 16 16"
      className="inline h-3.5 w-3.5 fill-slate-600"
    >
      <title>Name locked: rescans keep this name</title>
      <path d="M4 7V5a4 4 0 1 1 8 0v2h.5A1.5 1.5 0 0 1 14 8.5v5a1.5 1.5 0 0 1-1.5 1.5h-9A1.5 1.5 0 0 1 2 13.5v-5A1.5 1.5 0 0 1 3.5 7H4Zm1.5 0h5V5a2.5 2.5 0 0 0-5 0v2Z" />
    </svg>
  );
}

export function Endpoints() {
  const api = useApi();
  const [params, setParams] = useSearchParams();
  const status = params.get("status") ?? "";
  const repo = params.get("repo") ?? "";
  const q = useApiQuery(() => api.listEndpoints(), [api]);

  const all = useMemo(() => q.data ?? [], [q.data]);
  const repos = useMemo(() => [...new Set(all.map((e) => e.repo_id))].sort(), [all]);
  const shown = all.filter(
    (e) => (!status || e.status === status) && (!repo || e.repo_id === repo),
  );
  const unfitted = all.filter((e) => e.status === "unfitted").length;

  const setParam = (key: string, value: string) =>
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        if (value) next.set(key, value);
        else next.delete(key);
        return next;
      },
      { replace: true },
    );

  const replace = (ep: Endpoint) =>
    q.setData((prev) => prev?.map((e) => (e.endpoint_id === ep.endpoint_id ? ep : e)));

  return (
    <section aria-labelledby="page-title">
      <PageTitle>Endpoints</PageTitle>
      <p className="-mt-4 mb-4 max-w-3xl text-sm text-slate-600">
        Named inlets and outlets of your agents: where data enters (inlets), leaves (outlets) or
        passes between agents and tools (junctions). Rename one to lock its name; rescans keep it.
      </p>

      {unfitted > 0 && (
        <div
          role="note"
          className="mb-4 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950"
        >
          <strong>
            {unfitted} {unfitted === 1 ? "endpoint was" : "endpoints were"} seen at runtime without
            instrumentation.
          </strong>{" "}
          Run a targeted scan to fit {unfitted === 1 ? "it" : "them"} with a name and sensors.{" "}
          {status !== "unfitted" && (
            <button
              type="button"
              className="font-medium underline"
              onClick={() => setParam("status", "unfitted")}
            >
              Show unfitted only
            </button>
          )}
        </div>
      )}

      <form
        className="mb-4 flex flex-wrap items-end gap-3"
        role="search"
        aria-label="Filter endpoints"
        onSubmit={(e) => e.preventDefault()}
      >
        <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">
          Status
          <select
            className={selectClass}
            value={status}
            onChange={(e) => setParam("status", e.target.value)}
          >
            <option value="">All</option>
            {ENDPOINT_STATUSES.map((s) => (
              <option key={s} value={s}>
                {humanize(s)}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">
          Repo
          <select
            className={selectClass}
            value={repo}
            onChange={(e) => setParam("repo", e.target.value)}
          >
            <option value="">All</option>
            {repos.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </select>
        </label>
      </form>

      {q.error && !q.data ? (
        <ErrorState error={q.error} onRetry={q.reload} />
      ) : !q.data ? (
        <Loading label="Loading endpoints" />
      ) : all.length === 0 ? (
        <EmptyState title="No endpoints yet">
          Run <code>telltale scan</code> on an agent repo (or the <Link to="/demo">Demo</Link>) to
          find and name its endpoints.
        </EmptyState>
      ) : shown.length === 0 ? (
        <EmptyState title="No endpoints match these filters" />
      ) : (
        <DataTable
          label="Endpoints"
          columns={[
            { label: "Name" },
            { label: "Kind" },
            { label: "Position" },
            { label: "Layer" },
            { label: "Sensors" },
            { label: "Calls", align: "right" },
            { label: "Status" },
            { label: "Named by" },
          ]}
        >
          {shown.map((ep) => (
            <EndpointRow key={ep.endpoint_id} ep={ep} onRenamed={replace} />
          ))}
        </DataTable>
      )}
    </section>
  );
}

function EndpointRow({ ep, onRenamed }: { ep: Endpoint; onRenamed: (ep: Endpoint) => void }) {
  const isUnfitted = ep.status === "unfitted";
  return (
    <>
      <tr
        data-endpoint-id={ep.endpoint_id}
        data-status={ep.status}
        className={isUnfitted ? "bg-amber-50/70" : "hover:bg-slate-50"}
      >
        <td className={`${cell} min-w-72`}>
          <NameCell ep={ep} onRenamed={onRenamed} />
        </td>
        <td className={`${cell} text-slate-700`}>{humanize(ep.kind)}</td>
        <td className={`${cell} text-slate-700`}>{humanize(ep.position)}</td>
        <td className={`${cell} text-slate-700`}>{ep.layer ?? "—"}</td>
        <td className={cell}>
          {ep.sensor_profile && ep.sensor_profile.length > 0 ? (
            <ul className="flex flex-wrap gap-1" aria-label="Sensors">
              {ep.sensor_profile.map((s) => (
                <li
                  key={s}
                  className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] text-slate-700"
                >
                  {humanize(s)}
                </li>
              ))}
            </ul>
          ) : (
            <span
              className="text-xs text-slate-500"
              title="Sensors chosen by the call's event type"
            >
              default
            </span>
          )}
        </td>
        <td className={numCell}>{formatInt(ep.calls ?? 0)}</td>
        <td className={cell}>
          <Pill tone={STATUS_TONE[ep.status ?? "active"]}>{humanize(ep.status ?? "active")}</Pill>
        </td>
        <td className={`${cell} whitespace-nowrap text-slate-700`}>
          {SOURCE_LABEL[ep.name_source ?? "rule"] ?? ep.name_source}
          {ep.name_locked && (
            <span className="ml-1.5 align-middle">
              <LockIcon />
            </span>
          )}
        </td>
      </tr>
      {isUnfitted && (
        <tr className="bg-amber-50/70" data-scan-row={ep.endpoint_id}>
          <td colSpan={8} className="px-3 pb-3 pt-0">
            <TargetedScan ep={ep} />
          </td>
        </tr>
      )}
    </>
  );
}

function NameCell({ ep, onRenamed }: { ep: Endpoint; onRenamed: (ep: Endpoint) => void }) {
  const api = useApi();
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState(ep.name);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const inputId = `name-${ep.endpoint_id}`;
  const errorId = `name-error-${ep.endpoint_id}`;

  const start = () => {
    setValue(ep.name);
    setError(null);
    setSaved(false);
    setEditing(true);
  };

  const submit = async (e?: FormEvent) => {
    e?.preventDefault();
    const problem = validateName(value);
    if (problem) {
      setError(problem);
      return; // no request for an invalid name
    }
    setSaving(true);
    try {
      const updated = await api.renameEndpoint(ep.endpoint_id, { name: value.trim() });
      onRenamed(updated);
      setEditing(false);
      setSaved(true);
    } catch (err) {
      setError(
        err instanceof ApiError && err.status === 422
          ? (err.body?.detail ?? "The server rejected this name.")
          : `Could not rename: ${err instanceof Error ? err.message : String(err)}`,
      );
    } finally {
      setSaving(false);
    }
  };

  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Escape") {
      e.preventDefault();
      setEditing(false);
      setError(null);
    }
  };

  if (editing) {
    return (
      <form onSubmit={submit} className="flex flex-col gap-1" aria-label={`Rename ${ep.name}`}>
        <div className="flex items-center gap-2">
          <label htmlFor={inputId} className="sr-only">
            New name for {ep.name}
          </label>
          <input
            id={inputId}
            autoFocus
            value={value}
            onChange={(e) => {
              setValue(e.target.value);
              if (error) setError(validateName(e.target.value));
            }}
            onKeyDown={onKeyDown}
            aria-invalid={error ? true : undefined}
            aria-describedby={error ? errorId : undefined}
            className={`w-64 rounded-md border px-2 py-1 text-sm focus-visible:outline-2 focus-visible:outline-indigo-600 ${
              error ? "border-red-500" : "border-slate-300"
            }`}
          />
          <button type="submit" className={primaryClass} disabled={saving}>
            {saving ? "Saving…" : "Save"}
          </button>
          <button
            type="button"
            className={buttonClass}
            onClick={() => {
              setEditing(false);
              setError(null);
            }}
          >
            Cancel
          </button>
        </div>
        <span className="text-[11px] text-slate-500">
          {value.trim().length}/{NAME_MAX} · saving locks the name
        </span>
        {error && (
          <p id={errorId} role="alert" className="text-xs text-red-700">
            {error}
          </p>
        )}
      </form>
    );
  }

  return (
    <div>
      <div className="flex items-center gap-2">
        <span className="font-medium text-slate-900" data-testid="endpoint-name">
          {ep.name}
        </span>
        {isRuntimeUnfitted(ep) ? (
          <span className="text-[11px] text-slate-500" title="Name it by fitting it: scan first">
            seen at runtime
          </span>
        ) : (
          <button
            type="button"
            onClick={start}
            className="text-xs font-medium text-indigo-700 underline"
            aria-label={`Rename ${ep.name}`}
          >
            Rename
          </button>
        )}
        {saved && (
          <span role="status" className="text-xs text-emerald-700">
            Saved, name locked
          </span>
        )}
      </div>
      {ep.description && <div className="text-xs text-slate-500">{ep.description}</div>}
      <div className="font-mono text-[11px] text-slate-400">
        {ep.repo_id} · {ep.endpoint_id}
        {ep.file ? ` · ${ep.file}${ep.symbol ? `:${ep.symbol}` : ""}` : ""}
      </div>
    </div>
  );
}

/** Runtime-seen unfitted pipes (R7) carry the unfitted event id (`uf_…`): there is no stored
 * endpoint to rename yet, and the server knows the repo path when it scanned the repo. */
function isRuntimeUnfitted(ep: Endpoint): boolean {
  return ep.endpoint_id.startsWith("uf_");
}

/** "Scan now (targeted)" for an endpoint seen at runtime without instrumentation (R6). */
function TargetedScan({ ep }: { ep: Endpoint }) {
  const api = useApi();
  const [open, setOpen] = useState(false);
  const [path, setPath] = useState(() => storedRepoPath(ep.repo_id));
  const [state, setState] = useState<
    | { kind: "idle" }
    | { kind: "sending" }
    | { kind: "started"; scanId: string }
    | { kind: "error"; message: string }
  >({ kind: "idle" });
  const inputId = `repo-path-${ep.endpoint_id}`;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const repoPath = path.trim();
    if (!repoPath && !isRuntimeUnfitted(ep)) {
      setState({ kind: "error", message: "Enter the local path of the agent's repo." });
      return;
    }
    setState({ kind: "sending" });
    try {
      const { scan_id } = await api.startScan({
        type: "targeted",
        endpoint_id: ep.endpoint_id,
        repo_id: ep.repo_id,
        ...(repoPath ? { repo_path: repoPath } : {}),
      });
      if (repoPath) {
        try {
          localStorage.setItem(REPO_PATH_KEY(ep.repo_id), repoPath);
        } catch {
          // storage unavailable: nothing to remember
        }
      }
      setState({ kind: "started", scanId: scan_id });
    } catch (err) {
      const message =
        err instanceof ApiError && err.status === 501
          ? "Scanning isn't available: install telltale-scanner in the server."
          : err instanceof ApiError && err.body?.detail
            ? err.body.detail
            : `Could not start the scan: ${err instanceof Error ? err.message : String(err)}`;
      setState({ kind: "error", message });
    }
  };

  if (state.kind === "started") {
    return (
      <p role="status" className="text-sm text-emerald-800">
        Scan <code>{state.scanId}</code> started.{" "}
        <Link to={`/scans/${encodeURIComponent(state.scanId)}`} className="font-medium underline">
          Watch its progress
        </Link>
      </p>
    );
  }
  if (!open) {
    return (
      <button type="button" className={primaryClass} onClick={() => setOpen(true)}>
        Scan now (targeted)
      </button>
    );
  }
  return (
    <form
      onSubmit={submit}
      className="flex flex-wrap items-center gap-2"
      aria-label={`Scan for ${ep.name}`}
    >
      <label htmlFor={inputId} className="text-xs font-medium text-slate-700">
        Repo path for {ep.repo_id}
      </label>
      <input
        id={inputId}
        value={path}
        onChange={(e) => setPath(e.target.value)}
        placeholder={
          isRuntimeUnfitted(ep) ? "optional: the server knows it" : "/path/to/agent-repo"
        }
        className="w-80 rounded-md border border-slate-300 px-2 py-1 font-mono text-xs focus-visible:outline-2 focus-visible:outline-indigo-600"
      />
      <button type="submit" className={primaryClass} disabled={state.kind === "sending"}>
        {state.kind === "sending" ? "Starting…" : "Start scan"}
      </button>
      <button type="button" className={buttonClass} onClick={() => setOpen(false)}>
        Cancel
      </button>
      {state.kind === "error" && (
        <p role="alert" className="w-full text-xs text-red-700">
          {state.message}
        </p>
      )}
    </form>
  );
}
