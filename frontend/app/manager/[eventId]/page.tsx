"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { coverageApi, CoverageReport } from "../../../lib/api";
import { useAuth } from "../../../lib/auth";

export default function RecommendationPage() {
  const { eventId } = useParams<{ eventId: string }>();
  const router = useRouter();
  const { identity } = useAuth();
  const [report, setReport] = useState<CoverageReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  function load(refresh = false) {
    if (!identity) return;
    coverageApi
      .recommendation(eventId, identity.userId, refresh)
      .then(setReport)
      .catch((err) => setError(String(err)));
  }

  useEffect(() => {
    if (!identity) {
      router.replace("/");
      return;
    }
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [identity, eventId, router]);

  if (!identity) return null;

  async function approve() {
    if (!identity) return;
    setBusy(true);
    try {
      setReport(await coverageApi.approve(eventId, identity.userId));
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  }

  async function override(soId: string) {
    if (!identity) return;
    setBusy(true);
    try {
      setReport(await coverageApi.override(eventId, soId, identity.userId));
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Link href="/manager" className="back-link">
        ← All events
      </Link>

      {error && <p className="error">{error}</p>}

      {!report && !error && (
        <div className="loading-state">
          <span className="spinner" />
          Running the Coverage Agent…
        </div>
      )}

      {report && (
        <>
          <header className="page-header">
            <span className="eyebrow">Recommendation</span>
            <h1>{report.territory.name}</h1>
            <p className="subtitle">
              {report.absence_event.event_id} · {report.absence_event.reason} since{" "}
              {report.absence_event.start_date}
            </p>
          </header>

          <section
            className={`card decision-card ${
              report.decision === "recommend" ? "decision-recommend" : "decision-hold"
            }`}
          >
            <div className="decision-header">
              <span className={`badge badge-${report.decision === "recommend" ? "active" : "alert"}`}>
                {report.decision === "recommend" ? "Recommendation" : "Hold — needs review"}
              </span>
              {report.event_status && (
                <span className={`badge badge-${report.event_status === "resolved" ? "active" : "neutral"}`}>
                  {report.event_status}
                </span>
              )}
            </div>

            {report.decision === "recommend" ? (
              <>
                <p className="decision-main">
                  Assign{" "}
                  <strong>
                    {report.shortlist.find((c) => c.so_id === report.assigned_so_id)?.name ??
                      report.assigned_so_id}
                  </strong>
                  {report.confidence != null && (
                    <span className="confidence"> — confidence {(report.confidence * 100).toFixed(0)}%</span>
                  )}
                </p>
                {report.confidence != null && (
                  <div className="meter">
                    <div className="meter-fill" style={{ width: `${report.confidence * 100}%` }} />
                  </div>
                )}
              </>
            ) : (
              <p className="decision-main">{report.hold_reason}</p>
            )}
            <p className="rationale">{report.rationale}</p>
            {report.used_fallback_ranking && (
              <p className="muted small">
                Note: deterministic fallback ranking was used (LLM output invalid after retries,
                or the LLM gateway was unreachable).
              </p>
            )}

            {report.event_status === "resolved" ? (
              <p className="resolved-banner">
                <svg className="portal-nav-icon" viewBox="0 0 24 24" aria-hidden="true" style={{ width: 18, height: 18 }}>
                  <path d="M4 12.5 9.5 18 20 6" />
                </svg>
                Resolved — coverage assigned for this event.
              </p>
            ) : (
              <div className="actions">
                {report.decision === "recommend" && (
                  <button className="primary-button" onClick={approve} disabled={busy}>
                    Approve
                  </button>
                )}
                <button className="secondary-button" onClick={() => load(true)} disabled={busy}>
                  Re-run agent
                </button>
              </div>
            )}
          </section>

          <section>
            <div className="section-header">
              <h2>Shortlist considered</h2>
              <span className="small muted">{report.shortlist.length} candidates</span>
            </div>
            <div className="candidate-list">
              {report.shortlist.map((c) => {
                const isAssigned = c.so_id === report.assigned_so_id;
                return (
                  <div
                    key={c.so_id}
                    className={`candidate-card ${isAssigned ? "candidate-assigned" : ""}`}
                  >
                    <div className="candidate-card-head">
                      <span className="candidate-rank">{c.rank ?? "—"}</span>
                      <div>
                        <Link href={`/so/${c.so_id}`} className="candidate-name-link">
                          {c.name}
                        </Link>
                        <div className="candidate-region">
                          {c.home_region_code} region · load {c.current_load}
                        </div>
                      </div>
                      {isAssigned && <span className="badge badge-active">Assigned</span>}
                    </div>

                    <div className="stat-chip-row">
                      <ScoreChip label="Product match" value={c.scores.product_match} />
                      <ScoreChip label="Proximity" value={c.scores.proximity} />
                      <ScoreChip label="Load" value={c.scores.load} />
                      <ScoreChip label="Performance" value={c.scores.performance} />
                    </div>

                    <div className="candidate-card-footer">
                      <span className="candidate-confidence">
                        Model confidence:{" "}
                        <strong>
                          {c.llm_confidence != null ? `${(c.llm_confidence * 100).toFixed(0)}%` : "—"}
                        </strong>
                      </span>
                      {report.event_status !== "resolved" && !isAssigned && (
                        <button className="link-button" disabled={busy} onClick={() => override(c.so_id)}>
                          Override → assign
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </section>
        </>
      )}
    </>
  );
}

function ScoreChip({ label, value }: { label: string; value: number }) {
  const pct = Math.max(0, Math.min(1, value)) * 100;
  return (
    <div className="stat-chip">
      <span className="stat-chip-label">{label}</span>
      <div className="stat-chip-value-row">
        <span className="stat-chip-value">{value.toFixed(2)}</span>
        <div className="score-meter">
          <div className="score-meter-fill" style={{ width: `${pct}%` }} />
        </div>
      </div>
    </div>
  );
}
