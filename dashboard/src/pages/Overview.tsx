import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { EstimatedTokens } from "../components/EstimatedTokens";
import { useApi } from "../api/context";
import type { FindingSummary } from "../api/types";
import { useApiQuery } from "../api/useApiQuery";
import { FallbackBadge, SeverityBadge, StateBadge } from "../components/Badges";
import { SensorChart } from "../components/SensorChart";
import { EmptyState, ErrorState, Loading } from "../components/States";
import { formatInt, formatPct, formatTime, formatUsd } from "../format";
import { useStream } from "../stream/useStream";

const NEWEST_HIGH = 5;

function Tile({
  label,
  value,
  hint,
  extra,
}: {
  label: string;
  value: string;
  hint?: string;
  extra?: ReactNode;
}) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4">
      <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</dt>
      <dd className="mt-1 text-2xl font-semibold tabular-nums text-slate-900">{value}</dd>
      {hint && <dd className="mt-0.5 text-xs text-slate-500">{hint}</dd>}
      {extra && <dd className="mt-0.5 text-xs">{extra}</dd>}
    </div>
  );
}

export function Overview() {
  const api = useApi();
  const overview = useApiQuery(() => api.overview(), [api]);
  const high = useApiQuery(() => api.listFindings({ severity: "high", limit: 20 }), [api]);

  useStream(() => {
    overview.reload();
    high.reload();
  }, ["finding.new", "finding.updated"]);

  let body;
  if (overview.error && !overview.data) {
    body = <ErrorState error={overview.error} onRetry={overview.reload} />;
  } else if (!overview.data) {
    body = <Loading label="Loading overview" />;
  } else if (overview.data.events_captured === 0) {
    body = (
      <EmptyState title="No agent activity yet">
        <p>
          Telltale shows what needs your attention once an instrumented agent runs. Open the{" "}
          <Link to="/demo" className="font-medium text-indigo-700 underline">
            Demo
          </Link>{" "}
          page to run a scripted scenario, or instrument your own repo with{" "}
          <code className="rounded bg-slate-100 px-1">telltale scan</code>.
        </p>
      </EmptyState>
    );
  } else {
    const o = overview.data;
    const tokens = o.input_tokens + o.output_tokens + (o.cache_tokens ?? 0);
    const hasFindings = Object.values(o.findings_by_sensor).some((n) => n > 0);
    const newest: FindingSummary[] = [...(high.data?.items ?? [])]
      .sort((a, b) => (b.created_at ?? "").localeCompare(a.created_at ?? ""))
      .slice(0, NEWEST_HIGH);
    body = (
      <>
        <p className="mb-6 text-lg text-slate-700" data-testid="attention-line">
          <span className="font-semibold tabular-nums text-slate-900">
            {formatInt(o.events_captured)} events
          </span>{" "}
          <span aria-hidden="true">→</span> <span className="sr-only">reduced to</span>{" "}
          <span className="font-semibold tabular-nums text-slate-900">
            {o.needs_review === 0
              ? "nothing needs review"
              : `${formatInt(o.needs_review)} need review`}
          </span>
        </p>
        <dl className="mb-8 grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-5">
          <Tile
            label="Coverage"
            value={formatPct(o.coverage)}
            hint={o.coverage === null ? "no scan yet" : "of endpoints instrumented"}
          />
          <Tile label="Events captured" value={formatInt(o.events_captured)} />
          <Tile label="Needing review" value={formatInt(o.needs_review)} />
          <Tile
            label="Tokens"
            value={formatInt(tokens)}
            hint={`${formatInt(o.input_tokens)} in · ${formatInt(o.output_tokens)} out`}
            extra={<EstimatedTokens n={o.estimated_tokens} prefix="+ " />}
          />
          <Tile label="Cost" value={formatUsd(o.cost_usd)} />
        </dl>
        <div className="grid gap-6 lg:grid-cols-2">
          <section
            aria-labelledby="by-sensor"
            className="rounded-lg border border-slate-200 bg-white p-4"
          >
            <h2 id="by-sensor" className="mb-3 text-sm font-semibold text-slate-900">
              Findings by sensor
            </h2>
            {hasFindings ? (
              <SensorChart counts={o.findings_by_sensor} />
            ) : (
              <p className="py-6 text-sm text-slate-600">
                Nothing needs attention: no sensor has raised a finding.
              </p>
            )}
          </section>
          <section
            aria-labelledby="newest-high"
            className="rounded-lg border border-slate-200 bg-white p-4"
          >
            <h2 id="newest-high" className="mb-3 text-sm font-semibold text-slate-900">
              Newest high-severity findings
            </h2>
            {high.error && !high.data ? (
              <ErrorState error={high.error} onRetry={high.reload} />
            ) : newest.length === 0 ? (
              <p className="py-6 text-sm text-slate-600">No high-severity findings.</p>
            ) : (
              <ul className="divide-y divide-slate-100">
                {newest.map((f) => (
                  <li key={f.finding_id} className="py-2">
                    <Link
                      to={`/findings/${encodeURIComponent(f.finding_id)}`}
                      className="flex flex-wrap items-center gap-2 rounded text-sm hover:text-indigo-800 focus-visible:outline-2 focus-visible:outline-indigo-600"
                    >
                      <SeverityBadge severity={f.severity} />
                      <span className="font-medium">{f.title ?? f.label}</span>
                      <span className="text-slate-500">
                        {f.endpoint_name ?? f.endpoint_id ?? ""}
                      </span>
                      <StateBadge state={f.state} />
                      {f.fallback && <FallbackBadge />}
                      <span className="ml-auto text-xs text-slate-500">
                        {formatTime(f.created_at)}
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      </>
    );
  }

  return (
    <section aria-labelledby="page-title">
      <h1 id="page-title" className="mb-4 text-2xl font-semibold tracking-tight">
        Overview
      </h1>
      {body}
    </section>
  );
}
