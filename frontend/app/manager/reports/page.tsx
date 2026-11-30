"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { coverageApi, AbsenceEventSummary, CoverageReport } from "../../../lib/api";
import { useAuth } from "../../../lib/auth";

type ReportRow = {
  event: AbsenceEventSummary;
  report: CoverageReport | null;
};

export default function ReportsPage() {
  const router = useRouter();
  const { identity } = useAuth();
  const [rows, setRows] = useState<ReportRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!identity) {
      router.replace("/");
      return;
    }
    let cancelled = false;

    coverageApi
      .managerEvents(identity.userId)
      .then(async (events) => {
        if (cancelled) return;
        setRows(events.map((event) => ({ event, report: null })));

        // Fetch reports one at a time rather than in parallel (see note in
        // the SO Directory page about the single-connection dev backend).
        for (const event of events) {
          if (cancelled) return;
          try {
            const report = await coverageApi.recommendation(event.event_id, identity.userId);
            if (cancelled) return;
            setRows((prev) =>
              prev ? prev.map((row) => (row.event.event_id === event.event_id ? { ...row, report } : row)) : prev
            );
          } catch {
            // leave as pending; the row still shows event metadata.
          }
        }
      })
      .catch((err) => setError(String(err)));

    return () => {
      cancelled = true;
    };
  }, [identity, router]);

  if (!identity) return null;

  return (
    <>
      <header className="page-header">
        <span className="eyebrow">Manager workspace</span>
        <h1>Reports</h1>
        <p className="subtitle">
          Standard coverage reports produced by the agent for each absence event — decision,
          confidence, and rationale in one place.
        </p>
      </header>

      {error && <p className="error">{error}</p>}

      {!rows && !error && (
        <div className="loading-state">
          <span className="spinner" />
          Loading reports…
        </div>
      )}

      {rows && rows.length === 0 && (
        <div className="empty-state">
          <p>No coverage reports yet. A report is generated as soon as an absence event opens.</p>
        </div>
      )}

      {rows && rows.length > 0 && (
        <div className="report-list">
          {rows.map(({ event, report }) => (
            <Link
              key={event.event_id}
              href={`/manager/territory/${event.territory_id}`}
              className="report-row"
            >
              <div className="report-row-top">
                <span className="report-row-title">
                  {event.territory_name} — {event.so_name}
                </span>
                {report ? (
                  <span className={`badge badge-${report.decision === "recommend" ? "active" : "alert"}`}>
                    {report.decision === "recommend" ? "Recommended" : "Hold"}
                  </span>
                ) : (
                  <span className="badge badge-neutral">Pending</span>
                )}
              </div>
              <p className="report-row-meta">
                {event.event_id} · {event.reason} since {event.start_date}
                {report?.decision === "recommend" && report.confidence != null && (
                  <> · confidence {(report.confidence * 100).toFixed(0)}%</>
                )}
                {report?.decision === "hold" && report.hold_reason && <> · {report.hold_reason}</>}
              </p>
            </Link>
          ))}
        </div>
      )}
    </>
  );
}
