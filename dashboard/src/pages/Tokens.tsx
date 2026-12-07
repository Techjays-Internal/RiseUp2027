import { lazy, Suspense, useMemo } from "react";
import { EstimatedTokens } from "../components/EstimatedTokens";
import { Link, useSearchParams } from "react-router-dom";
import { useApi } from "../api/context";
import type { TokenGroup, TokenRollup, TokensQuery } from "../api/types";
import { useApiQuery } from "../api/useApiQuery";
import { cell, DataTable, numCell, PageTitle } from "../components/DataTable";
import { EmptyState, ErrorState, Loading } from "../components/States";
import { formatInt, formatUsd } from "../format";
import { DATE, rangeQuery } from "../range";

// Recharts is loaded on demand so it stays out of the main bundle (M10-Q5).
const TokenBars = lazy(() => import("../components/TokenBars"));

const GROUPS: { id: TokenGroup; label: string }[] = [
  { id: "session", label: "Session" },
  { id: "endpoint", label: "Endpoint" },
  { id: "model", label: "Model" },
];
const CHART_ROWS = 10;

const total = (r: TokenRollup) => r.input_tokens + r.output_tokens + r.cache_tokens;

export function Tokens() {
  const api = useApi();
  const [params, setParams] = useSearchParams();
  const by = (GROUPS.find((g) => g.id === params.get("by"))?.id ?? "session") as TokenGroup;
  const from = params.get("from") ?? "";
  const to = params.get("to") ?? "";
  const badRange = DATE.test(from) && DATE.test(to) && from > to;
  const query: TokensQuery = useMemo(
    () => ({ group_by: by, ...(badRange ? {} : rangeQuery(from, to)) }),
    [by, from, to, badRange],
  );
  const q = useApiQuery(() => api.getTokens(query), [api, JSON.stringify(query)]);

  const set = (key: string, value: string) =>
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        if (value) next.set(key, value);
        else next.delete(key);
        return next;
      },
      { replace: true },
    );

  const rows = q.data ?? [];
  const sums = rows.reduce(
    (acc, r) => ({
      calls: acc.calls + r.calls,
      input: acc.input + r.input_tokens,
      output: acc.output + r.output_tokens,
      cache: acc.cache + r.cache_tokens,
      cost: r.cost_usd == null ? acc.cost : (acc.cost ?? 0) + r.cost_usd,
    }),
    { calls: 0, input: 0, output: 0, cache: 0, cost: null as number | null },
  );
  const chart = rows
    .filter((r) => total(r) > 0)
    .slice(0, CHART_ROWS)
    .map((r) => ({
      name: r.label ?? r.key,
      input: r.input_tokens,
      output: r.output_tokens,
      cache: r.cache_tokens,
    }));
  const groupLabel = GROUPS.find((g) => g.id === by)!.label;

  return (
    <section aria-labelledby="page-title">
      <PageTitle>Tokens</PageTitle>
      <div className="mb-4 flex flex-wrap items-end gap-4">
        <div
          role="group"
          aria-label="Group by"
          className="inline-flex rounded-md border border-slate-300 bg-white p-0.5"
        >
          {GROUPS.map((g) => (
            <button
              key={g.id}
              type="button"
              aria-pressed={by === g.id}
              onClick={() => set("by", g.id === "session" ? "" : g.id)}
              className={`rounded px-3 py-1 text-sm font-medium focus-visible:outline-2 focus-visible:outline-indigo-600 ${
                by === g.id ? "bg-indigo-600 text-white" : "text-slate-700 hover:bg-slate-100"
              }`}
            >
              By {g.label.toLowerCase()}
            </button>
          ))}
        </div>
        <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">
          From
          <input
            type="date"
            value={from}
            onChange={(e) => set("from", e.target.value)}
            className="rounded-md border border-slate-300 bg-white px-2 py-1 text-sm"
          />
        </label>
        <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">
          To
          <input
            type="date"
            value={to}
            onChange={(e) => set("to", e.target.value)}
            className="rounded-md border border-slate-300 bg-white px-2 py-1 text-sm"
          />
        </label>
        {(from || to) && (
          <button
            type="button"
            className="text-sm font-medium text-indigo-700 underline"
            onClick={() =>
              setParams(
                (prev) => {
                  const next = new URLSearchParams(prev);
                  next.delete("from");
                  next.delete("to");
                  return next;
                },
                { replace: true },
              )
            }
          >
            All dates
          </button>
        )}
      </div>
      {badRange && (
        <p role="alert" className="mb-3 text-sm text-red-700">
          “From” is after “To”; showing all dates.
        </p>
      )}

      {q.error && !q.data ? (
        <ErrorState error={q.error} onRetry={q.reload} />
      ) : !q.data ? (
        <Loading label="Loading tokens" />
      ) : rows.length === 0 ? (
        <EmptyState title="No token usage in this range">
          Model calls with token counts appear here once agents run.
        </EmptyState>
      ) : (
        <div className="space-y-6">
          {chart.length > 0 && (
            <figure className="rounded-lg border border-slate-200 bg-white p-4">
              <figcaption className="mb-2 text-sm font-semibold text-slate-900">
                Top {Math.min(CHART_ROWS, chart.length)} by tokens ({groupLabel.toLowerCase()})
              </figcaption>
              <div aria-hidden="true" style={{ height: chart.length * 32 + 60 }}>
                <Suspense fallback={null}>
                  <TokenBars data={chart} height={chart.length * 32 + 60} />
                </Suspense>
              </div>
            </figure>
          )}
          <DataTable
            label={`Tokens and cost by ${groupLabel.toLowerCase()}`}
            columns={[
              { label: groupLabel },
              { label: "Calls", align: "right" },
              { label: "Input", align: "right" },
              { label: "Output", align: "right" },
              { label: "Cache", align: "right" },
              { label: "Total", align: "right" },
              { label: "Cost", align: "right" },
            ]}
            footer={
              <tr className="font-semibold text-slate-900" data-testid="token-totals">
                <th scope="row" className={`${cell} text-left`}>
                  Total
                </th>
                <td className={numCell}>{formatInt(sums.calls)}</td>
                <td className={numCell}>{formatInt(sums.input)}</td>
                <td className={numCell}>{formatInt(sums.output)}</td>
                <td className={numCell}>{formatInt(sums.cache)}</td>
                <td className={numCell}>{formatInt(sums.input + sums.output + sums.cache)}</td>
                <td className={numCell}>{formatUsd(sums.cost)}</td>
              </tr>
            }
          >
            {rows.map((r) => (
              <tr key={r.key} data-key={r.key} className="hover:bg-slate-50">
                <td className={cell}>
                  <GroupKey row={r} />
                </td>
                <td className={numCell}>{formatInt(r.calls)}</td>
                <td className={numCell}>{formatInt(r.input_tokens)}</td>
                <td className={numCell}>{formatInt(r.output_tokens)}</td>
                <td className={numCell}>{formatInt(r.cache_tokens)}</td>
                <td className={numCell}>
                  {formatInt(total(r))}
                  {r.estimated_tokens ? (
                    <div className="text-xs">
                      <EstimatedTokens n={r.estimated_tokens} prefix="+ " />
                    </div>
                  ) : null}
                </td>
                <td className={numCell} title={r.cost_usd == null ? "Not priced" : undefined}>
                  {formatUsd(r.cost_usd)}
                </td>
              </tr>
            ))}
          </DataTable>
          <p className="text-xs text-slate-500">
            Exact counts reported by the model provider. Cost uses the bundled price table; calls
            without token counts are not priced. “≥ ≈ N” is an estimate for calls with no reported
            usage: a lower bound, never priced.
          </p>
        </div>
      )}
    </section>
  );
}

function GroupKey({ row }: { row: TokenRollup }) {
  if (row.group_by === "session") {
    return (
      <Link
        to={`/sessions/${encodeURIComponent(row.key)}`}
        className="font-mono text-xs font-medium text-indigo-700 underline"
      >
        {row.key}
      </Link>
    );
  }
  if (row.group_by === "endpoint") {
    return (
      <div>
        <div className="font-medium text-slate-900">{row.label ?? row.key}</div>
        <div className="font-mono text-[11px] text-slate-400">{row.key}</div>
      </div>
    );
  }
  return <span className="font-medium text-slate-900">{row.key}</span>;
}
