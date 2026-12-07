import { Link, useSearchParams } from "react-router-dom";
import { EstimatedTokens } from "../components/EstimatedTokens";
import { useApi } from "../api/context";
import { useApiQuery } from "../api/useApiQuery";
import { ReplayBadge } from "../components/Badges";
import { cell, DataTable, numCell, PageTitle } from "../components/DataTable";
import { EmptyState, ErrorState, Loading } from "../components/States";
import { config } from "../config";
import { formatInt, formatTime, formatUsd } from "../format";

export function SessionsList() {
  const api = useApi();
  const [params, setParams] = useSearchParams();
  const offset = Number(params.get("offset") ?? 0) || 0;
  const q = useApiQuery(() => api.listSessions({ limit: config.pageSize, offset }), [api, offset]);
  const page = q.data;

  return (
    <section aria-labelledby="page-title">
      <PageTitle>Sessions</PageTitle>
      {q.error && !page ? (
        <ErrorState error={q.error} onRetry={q.reload} />
      ) : !page ? (
        <Loading label="Loading sessions" />
      ) : page.items.length === 0 ? (
        <EmptyState title="No sessions yet">
          Sessions appear here once an instrumented agent sends its first call.
        </EmptyState>
      ) : (
        <>
          <p className="mb-2 text-xs text-slate-500">
            {formatInt(page.total)} {page.total === 1 ? "session" : "sessions"}, newest first
          </p>
          <DataTable
            label="Sessions"
            columns={[
              { label: "Session" },
              { label: "Agent" },
              { label: "Started" },
              { label: "Calls", align: "right" },
              { label: "Tokens", align: "right" },
              { label: "Cost", align: "right" },
              { label: "Findings", align: "right" },
            ]}
          >
            {page.items.map((s) => {
              const tokens = s.input_tokens + s.output_tokens + s.cache_tokens;
              return (
                <tr key={s.session_id} data-session-id={s.session_id} className="hover:bg-slate-50">
                  <td className={cell}>
                    <Link
                      to={`/sessions/${encodeURIComponent(s.session_id)}`}
                      className="font-mono text-xs font-medium text-indigo-700 underline"
                    >
                      {s.session_id}
                    </Link>
                    {s.replay && (
                      <span className="ml-2 align-middle">
                        <ReplayBadge />
                      </span>
                    )}
                  </td>
                  <td className={`${cell} text-slate-700`}>{s.agent ?? s.repo_id ?? "—"}</td>
                  <td className={`${cell} text-slate-700`}>{formatTime(s.started_at)}</td>
                  <td className={numCell}>{formatInt(s.calls)}</td>
                  <td className={numCell}>
                    {formatInt(tokens)}
                    {s.estimated_tokens ? (
                      <div className="text-xs">
                        <EstimatedTokens n={s.estimated_tokens} prefix="+ " />
                      </div>
                    ) : null}
                  </td>
                  <td className={numCell}>{formatUsd(s.cost_usd)}</td>
                  <td className={numCell}>
                    {s.findings ? (
                      <Link
                        to={`/findings?session=${encodeURIComponent(s.session_id)}`}
                        className="font-medium text-red-700 underline"
                        aria-label={`${s.findings} findings in ${s.session_id}`}
                      >
                        {formatInt(s.findings)}
                      </Link>
                    ) : (
                      <span className="text-slate-400">0</span>
                    )}
                  </td>
                </tr>
              );
            })}
          </DataTable>
          {page.total > config.pageSize && (
            <nav aria-label="Pages" className="mt-3 flex items-center gap-3 text-sm">
              <button
                type="button"
                disabled={offset === 0}
                onClick={() => setParams({ offset: String(Math.max(0, offset - config.pageSize)) })}
                className="rounded-md border border-slate-300 bg-white px-3 py-1 disabled:opacity-50"
              >
                Previous
              </button>
              <span className="text-slate-600">
                {offset + 1}–{Math.min(page.total, offset + page.items.length)} of{" "}
                {formatInt(page.total)}
              </span>
              <button
                type="button"
                disabled={offset + config.pageSize >= page.total}
                onClick={() => setParams({ offset: String(offset + config.pageSize) })}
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
