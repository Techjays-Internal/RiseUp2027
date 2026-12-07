import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useApi } from "../api/context";
import {
  FINDING_STATES,
  SEVERITIES,
  type FindingEvent,
  type FindingsQuery,
  type FindingState,
  type Severity,
  type StreamEvent,
} from "../api/types";
import { useApiQuery } from "../api/useApiQuery";
import { FallbackBadge, NewBadge, SeverityBadge, StateBadge } from "../components/Badges";
import { EmptyState, ErrorState, Loading } from "../components/States";
import { config } from "../config";
import { formatInt, humanize } from "../format";
import { insertRanked, matchesQuery } from "../ranking";
import { useStream } from "../stream/useStream";

const selectClass =
  "rounded-md border border-slate-300 bg-white px-2 py-1.5 text-sm text-slate-900 focus-visible:outline-2 focus-visible:outline-indigo-600";

function useDebounced<T>(value: T, ms: number): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

export function FindingsList() {
  const api = useApi();
  const [params, setParams] = useSearchParams();
  const [search, setSearch] = useState(params.get("q") ?? "");
  const debounced = useDebounced(search, config.searchDebounceMs);
  const offset = Number(params.get("offset") ?? 0) || 0;

  const setParam = useCallback(
    (key: string, value: string) => {
      setParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          if (value) next.set(key, value);
          else next.delete(key);
          if (key !== "offset") next.delete("offset");
          return next;
        },
        { replace: true },
      );
    },
    [setParams],
  );

  useEffect(() => {
    if ((params.get("q") ?? "") !== debounced) setParam("q", debounced);
  }, [debounced, params, setParam]);

  const query: FindingsQuery = useMemo(() => {
    const q: FindingsQuery = { limit: config.pageSize, offset };
    const state = params.get("state");
    const severity = params.get("severity");
    if (state) q.state = state as FindingState;
    if (severity) q.severity = severity as Severity;
    for (const key of ["sensor", "session", "q"] as const) {
      const v = params.get(key);
      if (v) q[key] = v;
    }
    return q;
  }, [params, offset]);
  const queryKey = JSON.stringify(query);

  const page = useApiQuery(() => api.listFindings(query), [api, queryKey]);
  const health = useApiQuery(() => api.health(), [api]);

  // Live updates: insert new findings in rank order with a short highlight; update in place.
  const [fresh, setFresh] = useState<Set<string>>(new Set());
  const timers = useRef<ReturnType<typeof setTimeout>[]>([]);
  useEffect(() => () => timers.current.forEach(clearTimeout), []);
  const { setData } = page;
  const itemsRef = useRef(page.data?.items);
  useEffect(() => {
    itemsRef.current = page.data?.items;
  }, [page.data]);
  const onEvent = useCallback(
    (event: StreamEvent) => {
      const f = (event as FindingEvent).finding;
      if (!f) return;
      if (event.type === "finding.updated") {
        setData(
          (prev) =>
            prev && {
              ...prev,
              items: prev.items.map((it) =>
                it.finding_id === f.finding_id ? { ...it, ...f } : it,
              ),
            },
        );
        return;
      }
      if (offset !== 0 || !matchesQuery(f, query)) return;
      const current = itemsRef.current;
      if (!current || current.some((it) => it.finding_id === f.finding_id)) return;
      setData((prev) => {
        if (!prev || prev.items.some((it) => it.finding_id === f.finding_id)) return prev;
        return { ...prev, items: insertRanked(prev.items, f), total: prev.total + 1 };
      });
      setFresh((s) => new Set(s).add(f.finding_id));
      timers.current.push(
        setTimeout(() => {
          setFresh((s) => {
            const next = new Set(s);
            next.delete(f.finding_id);
            return next;
          });
        }, config.liveHighlightMs),
      );
    },
    [setData, offset, query],
  );
  useStream(onEvent, ["finding.new", "finding.updated"]);

  const sensors = useMemo(() => {
    const set = new Set<string>(health.data?.sensors ?? []);
    for (const f of page.data?.items ?? []) set.add(f.sensor);
    const current = params.get("sensor");
    if (current) set.add(current);
    return [...set].sort();
  }, [health.data, page.data, params]);

  const filtersActive = ["state", "severity", "sensor", "session", "q"].some((k) => params.get(k));
  const items = page.data?.items ?? [];
  const total = page.data?.total ?? 0;

  return (
    <section aria-labelledby="page-title">
      <h1 id="page-title" className="mb-4 text-2xl font-semibold tracking-tight">
        Findings
      </h1>
      <form
        role="search"
        aria-label="Filter findings"
        className="mb-4 flex flex-wrap items-end gap-3"
        onSubmit={(e) => e.preventDefault()}
      >
        <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">
          Search
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Title, label, endpoint, session"
            className={`${selectClass} w-64`}
          />
        </label>
        <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">
          Severity
          <select
            value={params.get("severity") ?? ""}
            onChange={(e) => setParam("severity", e.target.value)}
            className={selectClass}
          >
            <option value="">All</option>
            {SEVERITIES.map((s) => (
              <option key={s} value={s}>
                {humanize(s)}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">
          State
          <select
            value={params.get("state") ?? ""}
            onChange={(e) => setParam("state", e.target.value)}
            className={selectClass}
          >
            <option value="">All</option>
            {FINDING_STATES.map((s) => (
              <option key={s} value={s}>
                {humanize(s)}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">
          Sensor
          <select
            value={params.get("sensor") ?? ""}
            onChange={(e) => setParam("sensor", e.target.value)}
            className={selectClass}
          >
            <option value="">All</option>
            {sensors.map((s) => (
              <option key={s} value={s}>
                {humanize(s)}
              </option>
            ))}
          </select>
        </label>
        {params.get("session") && (
          <span className="flex items-center gap-2 rounded-md bg-slate-100 px-2 py-1.5 text-sm">
            Session {params.get("session")}
            <button
              type="button"
              onClick={() => setParam("session", "")}
              aria-label="Clear session filter"
              className="text-slate-600 hover:text-slate-900"
            >
              ×
            </button>
          </span>
        )}
        {filtersActive && (
          <button
            type="button"
            onClick={() => {
              setSearch("");
              setParams(new URLSearchParams(), { replace: true });
            }}
            className="text-sm font-medium text-indigo-700 underline"
          >
            Clear filters
          </button>
        )}
      </form>

      {page.error && !page.data ? (
        <ErrorState error={page.error} onRetry={page.reload} />
      ) : !page.data ? (
        <Loading label="Loading findings" />
      ) : items.length === 0 ? (
        <EmptyState
          title={filtersActive ? "No findings match these filters" : "Nothing needs attention"}
        >
          {filtersActive
            ? "Try a different filter or clear them."
            : "No sensor has raised a finding. New findings appear here as they arrive."}
        </EmptyState>
      ) : (
        <>
          <p className="mb-2 text-xs text-slate-500" aria-live="polite">
            {formatInt(total)} {total === 1 ? "finding" : "findings"}, most important first
          </p>
          <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
            <table className="min-w-full text-sm" aria-label="Findings, ranked">
              <thead className="bg-slate-50 text-left text-xs font-medium uppercase tracking-wide text-slate-500">
                <tr>
                  <th scope="col" className="px-3 py-2">
                    Severity
                  </th>
                  <th scope="col" className="px-3 py-2">
                    Finding
                  </th>
                  <th scope="col" className="px-3 py-2">
                    Sensor
                  </th>
                  <th scope="col" className="px-3 py-2">
                    Endpoint
                  </th>
                  <th scope="col" className="px-3 py-2">
                    Session
                  </th>
                  <th scope="col" className="px-3 py-2 text-right">
                    Step
                  </th>
                  <th scope="col" className="px-3 py-2">
                    State
                  </th>
                  <th scope="col" className="px-3 py-2 text-right">
                    Seen
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((f) => {
                  const isFresh = fresh.has(f.finding_id);
                  return (
                    <tr
                      key={f.finding_id}
                      data-finding-id={f.finding_id}
                      data-fresh={isFresh || undefined}
                      className={`transition-colors duration-1000 ${isFresh ? "bg-emerald-50" : "hover:bg-slate-50"}`}
                    >
                      <td className="px-3 py-2">
                        <SeverityBadge severity={f.severity} />
                      </td>
                      <td className="px-3 py-2">
                        <Link
                          to={`/findings/${encodeURIComponent(f.finding_id)}`}
                          className="font-medium text-slate-900 hover:text-indigo-800 focus-visible:outline-2 focus-visible:outline-indigo-600"
                        >
                          {f.title ?? humanize(f.label)}
                        </Link>
                        <span className="ml-2 inline-flex gap-1 align-middle">
                          {isFresh && <NewBadge />}
                          {f.fallback && <FallbackBadge />}
                        </span>
                        <div className="text-xs text-slate-500">{f.label}</div>
                      </td>
                      <td className="px-3 py-2 text-slate-700">{humanize(f.sensor)}</td>
                      <td className="px-3 py-2 text-slate-700">
                        {f.endpoint_name ?? f.endpoint_id ?? "—"}
                      </td>
                      <td className="px-3 py-2">
                        <button
                          type="button"
                          onClick={() => setParam("session", f.session_id)}
                          className="font-mono text-xs text-slate-700 hover:text-indigo-800 hover:underline"
                          title="Show only this session's findings"
                        >
                          {f.session_id}
                        </button>
                      </td>
                      <td className="px-3 py-2 text-right tabular-nums text-slate-700">
                        {f.step ?? "—"}
                      </td>
                      <td className="px-3 py-2">
                        <StateBadge state={f.state} />
                      </td>
                      <td className="px-3 py-2 text-right tabular-nums text-slate-700">
                        {f.occurrences}×
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {total > config.pageSize && (
            <nav aria-label="Pages" className="mt-3 flex items-center gap-3 text-sm">
              <button
                type="button"
                disabled={offset === 0}
                onClick={() => setParam("offset", String(Math.max(0, offset - config.pageSize)))}
                className="rounded-md border border-slate-300 bg-white px-3 py-1 disabled:opacity-50"
              >
                Previous
              </button>
              <span className="text-slate-600">
                {offset + 1}–{Math.min(total, offset + items.length)} of {formatInt(total)}
              </span>
              <button
                type="button"
                disabled={offset + config.pageSize >= total}
                onClick={() => setParam("offset", String(offset + config.pageSize))}
                className="rounded-md border border-slate-300 bg-white px-3 py-1 disabled:opacity-50"
              >
                Next
              </button>
            </nav>
          )}
        </>
      )}
    </section>
  );
}
