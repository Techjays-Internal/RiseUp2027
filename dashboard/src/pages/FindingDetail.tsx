import { Link, useParams } from "react-router-dom";
import { useApi } from "../api/context";
import type { FindingDetail as Detail, FindingEvent, StreamEvent } from "../api/types";
import { useApiQuery } from "../api/useApiQuery";
import { FallbackBadge, SeverityBadge, StateBadge } from "../components/Badges";
import { EvidenceView } from "../components/EvidenceView";
import { ErrorState, Loading } from "../components/States";
import { VerdictPanel } from "../components/VerdictPanel";
import { formatTime, humanize } from "../format";
import { useStream } from "../stream/useStream";

function Explain({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</dt>
      <dd className="mt-1 text-sm text-slate-800">{children}</dd>
    </div>
  );
}

function modelVersion(f: Detail): string | null {
  return f.model_version ?? f.readings.find((r) => r.model_version)?.model_version ?? null;
}

export function FindingDetail() {
  const { id = "" } = useParams();
  const api = useApi();
  const q = useApiQuery(() => api.getFinding(id), [api, id]);

  const { setData } = q;
  useStream(
    (event: StreamEvent) => {
      const f = (event as FindingEvent).finding;
      if (f && f.finding_id === id) setData((prev) => prev && { ...prev, ...f });
    },
    ["finding.updated"],
  );

  if (q.error && !q.data) {
    return (
      <section>
        <BackLink />
        {q.error.status === 404 ? (
          <p className="text-sm text-slate-700">This finding no longer exists.</p>
        ) : (
          <ErrorState error={q.error} onRetry={q.reload} />
        )}
      </section>
    );
  }
  if (!q.data) return <Loading label="Loading finding" />;

  const f = q.data;
  const fallback = f.fallback === true || f.readings.some((r) => r.fallback === true);
  const version = modelVersion(f);
  const where =
    f.text?.where ??
    [
      f.endpoint_name ?? f.endpoint_id,
      `session ${f.session_id}`,
      f.step != null ? `step ${f.step}` : null,
    ]
      .filter(Boolean)
      .join(", ");

  return (
    <article aria-labelledby="page-title" className="max-w-5xl">
      <BackLink />
      <header className="mb-5">
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <SeverityBadge severity={f.severity} />
          <StateBadge state={f.state} />
          {fallback && <FallbackBadge />}
        </div>
        <h1 id="page-title" className="text-2xl font-semibold tracking-tight">
          {f.title ?? f.text?.what ?? humanize(f.label)}
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          {humanize(f.sensor)} · <code>{f.label}</code> · confidence{" "}
          {Math.round(f.confidence * 100)}%{" · "}
          {version ? (
            <>
              model <code>{version}</code>
            </>
          ) : (
            "rule-based sensor"
          )}
          {" · "}seen {f.occurrences}× · first {formatTime(f.created_at)}
        </p>
      </header>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <section
            aria-label="Explanation"
            className="rounded-lg border border-slate-200 bg-white p-4"
          >
            <dl className="grid gap-4 sm:grid-cols-2">
              <Explain label="What happened">
                {f.text?.what ?? f.title ?? humanize(f.label)}
              </Explain>
              <Explain label="Why it's risky">
                {f.text?.why ?? "No explanation was recorded for this finding."}
              </Explain>
              <Explain label="Where">
                {where}
                <div className="mt-1 flex flex-wrap gap-3 text-xs">
                  <Link
                    to={`/sessions/${encodeURIComponent(f.session_id)}`}
                    className="text-indigo-700 underline"
                  >
                    Open session {f.session_id}
                  </Link>
                  <Link
                    to={`/findings?session=${encodeURIComponent(f.session_id)}`}
                    className="text-indigo-700 underline"
                  >
                    Other findings in this session
                  </Link>
                </div>
              </Explain>
              <Explain label="What to do">
                {f.text?.what_to_do ?? "Review the evidence below and decide."}
              </Explain>
            </dl>
          </section>

          <section
            aria-labelledby="evidence-title"
            className="rounded-lg border border-slate-200 bg-white p-4"
          >
            <h2 id="evidence-title" className="mb-3 text-sm font-semibold text-slate-900">
              Evidence
            </h2>
            <EvidenceView payload={f.evidence_payload} readings={f.readings} />
          </section>

          {f.linked_spans.length > 0 && (
            <section
              aria-labelledby="linked-title"
              className="rounded-lg border border-slate-200 bg-white p-4"
            >
              <h2 id="linked-title" className="mb-1 text-sm font-semibold text-slate-900">
                Linked spans
              </h2>
              <p className="mb-3 text-xs text-slate-500">
                Earlier or related calls this finding connects to.
              </p>
              <ul className="divide-y divide-slate-100" aria-label="Linked spans">
                {f.linked_spans.map((s) => (
                  <li key={s.span_id} className="flex flex-wrap items-center gap-2 py-2 text-sm">
                    <span className="rounded bg-slate-100 px-1.5 py-0.5 text-xs text-slate-700">
                      {humanize(s.event_type)}
                    </span>
                    <Link
                      to={`/sessions/${encodeURIComponent(s.session_id)}?span=${encodeURIComponent(s.span_id)}`}
                      className="font-medium text-indigo-700 underline"
                    >
                      {s.endpoint_name ?? s.name ?? s.tool_name ?? s.span_id}
                    </Link>
                    {s.loop_step != null && (
                      <span className="text-slate-600">step {s.loop_step}</span>
                    )}
                    <span className="ml-auto text-xs text-slate-500">
                      {formatTime(s.started_at)}
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>

        <div className="space-y-6">
          <VerdictPanel finding={f} onChange={(next) => setData(() => next)} onReload={q.reload} />
          <section
            aria-labelledby="readings-title"
            className="rounded-lg border border-slate-200 bg-white p-4"
          >
            <h2 id="readings-title" className="mb-2 text-sm font-semibold text-slate-900">
              Sensor readings
            </h2>
            <ul className="space-y-2 text-xs text-slate-700">
              {f.readings.map((r, i) => (
                <li key={r.reading_id ?? i} className="rounded-md bg-slate-50 p-2">
                  <div className="font-medium">
                    {humanize(r.sensor ?? f.sensor)}{" "}
                    {r.sensor_version ? `v${r.sensor_version}` : ""}
                  </div>
                  <div>
                    {r.label} · {Math.round(r.confidence * 100)}%
                    {r.model_version ? ` · model ${r.model_version}` : ""}
                    {r.fallback ? " · rule fallback" : ""}
                  </div>
                  {r.span_id && (
                    <Link
                      to={`/sessions/${encodeURIComponent(r.session_id ?? f.session_id)}?span=${encodeURIComponent(r.span_id)}`}
                      className="text-indigo-700 underline"
                    >
                      span {r.span_id}
                    </Link>
                  )}
                </li>
              ))}
            </ul>
          </section>
        </div>
      </div>
    </article>
  );
}

function BackLink() {
  return (
    <Link to="/findings" className="mb-3 inline-block text-sm text-indigo-700 underline">
      ← All findings
    </Link>
  );
}
