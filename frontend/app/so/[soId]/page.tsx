"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { coverageApi, SoProfile } from "../../../lib/api";
import { useAuth } from "../../../lib/auth";

const IMPROVE_THRESHOLD = 75;

export default function SoProfilePage() {
  const { soId } = useParams<{ soId: string }>();
  const router = useRouter();
  const { identity } = useAuth();
  const [profile, setProfile] = useState<SoProfile | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!identity) {
      router.replace("/");
      return;
    }
    coverageApi
      .soProfile(soId, identity.userId)
      .then(setProfile)
      .catch((err) => setError(String(err)));
  }, [identity, soId, router]);

  const improveCount = useMemo(() => {
    if (!profile) return 0;
    const a = profile.assessments.filter((x) => x.score < IMPROVE_THRESHOLD).length;
    const t = profile.training_sessions.filter((x) => x.score < IMPROVE_THRESHOLD).length;
    return a + t;
  }, [profile]);

  const avgEvalScore = useMemo(() => {
    if (!profile || profile.assessments.length === 0) return null;
    const sum = profile.assessments.reduce((acc, a) => acc + a.score, 0);
    return sum / profile.assessments.length;
  }, [profile]);

  if (!identity) return null;

  return (
    <>
      <header className="page-header">
        <span className="eyebrow">Sales Officer</span>
        <h1>{profile ? profile.name : "Sales Officer profile"}</h1>
        {profile && (
          <p className="subtitle">
            {profile.home_region_code} region ·{" "}
            <span className={`badge badge-${profile.status}`}>{profile.status}</span> · current
            load {profile.current_load}
          </p>
        )}
      </header>

      {error && <p className="error">{error}</p>}
      {!profile && !error && (
        <div className="loading-state">
          <span className="spinner" />
          Loading profile…
        </div>
      )}

      {profile && (
        <>
          <section>
            <div className="section-header">
              <h2>6-month performance</h2>
              <span className="small muted">{profile.performance.length} products</span>
            </div>
            {profile.performance.length === 0 ? (
              <div className="empty-state">
                <p>No performance records for this Sales Officer yet.</p>
              </div>
            ) : (
              <div className="perf-grid">
                {profile.performance.map((p) => (
                  <div className="perf-card" key={p.sku}>
                    <p className="perf-card-title">{p.product_name}</p>
                    <div className="perf-stat-grid">
                      <div className="perf-stat">
                        <span className="perf-stat-value">{p.visits_6mo}</span>
                        <span className="perf-stat-label">Visits</span>
                      </div>
                      <div className="perf-stat">
                        <span className="perf-stat-value">{p.orders_6mo}</span>
                        <span className="perf-stat-label">Orders</span>
                      </div>
                      <div className="perf-stat" style={{ gridColumn: "1 / -1" }}>
                        <span className="perf-stat-value">
                          ₹{p.revenue_6mo.toLocaleString()}
                        </span>
                        <span className="perf-stat-label">Revenue (6mo)</span>
                      </div>
                    </div>
                    <div className="perf-rating-row">
                      <div className="score-meter">
                        <div
                          className="score-meter-fill"
                          style={{ width: `${(p.avg_rating / 5) * 100}%` }}
                        />
                      </div>
                      <span>{p.avg_rating.toFixed(2)} / 5 avg rating</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          {profile.daytime && profile.daytime.by_day.length > 0 && (
            <section style={{ marginTop: "var(--space-8)" }}>
              <div className="section-header">
                <h2>When they perform best</h2>
                <span className="small muted">
                  {profile.daytime.best_day ?? "—"}
                  {profile.daytime.best_slot ? ` · ${profile.daytime.best_slot}` : ""}
                </span>
              </div>
              <div className="card">
                <div className="daybar-grid">
                  {profile.daytime.by_day.map((d) => (
                    <div className="daybar" key={d.day}>
                      <div className="daybar-track">
                        <div
                          className={`daybar-fill ${d.day === profile.daytime!.best_day ? "daybar-best" : ""}`}
                          style={{ height: `${Math.max(6, d.sell_through * 100)}%` }}
                        />
                      </div>
                      <span className="daybar-label">{d.day}</span>
                      <span className="daybar-value">{(d.sell_through * 100).toFixed(0)}%</span>
                    </div>
                  ))}
                </div>
                <p className="muted small" style={{ marginTop: "var(--space-4)" }}>
                  Sell-through by day of week (last 90 days). The AI recommender uses this —
                  a strong day/slot pattern means a dip may be scheduling, not ability.
                </p>
              </div>
            </section>
          )}

          <section style={{ marginTop: "var(--space-8)" }}>
            <div className="section-header">
              <h2>Training history</h2>
              <span className="small muted">{profile.training_sessions.length} sessions</span>
            </div>
            {profile.training_sessions.length === 0 ? (
              <div className="empty-state">
                <p>No training sessions on record.</p>
              </div>
            ) : (
              <div className="card">
                <ul className="timeline">
                  {profile.training_sessions.map((t) => (
                    <li key={t.session_id}>
                      <Link
                        href={`/so/${soId}/training/${t.session_id}`}
                        className="timeline-link"
                      >
                        <span className="timeline-date">{t.completed_on}</span>
                        <span className="timeline-body">
                          {t.course}
                          {t.sku ? ` — ${t.sku}` : ""} —{" "}
                          <strong>{t.score.toFixed(1)}</strong>/100
                        </span>
                        <span className="timeline-chevron" aria-hidden="true">
                          →
                        </span>
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </section>

          <section style={{ marginTop: "var(--space-8)" }}>
            <div className="section-header">
              <h2>Evaluations</h2>
            </div>
            <Link href={`/so/${soId}/evaluations`} className="summary-link-card">
              <div>
                <p className="summary-link-card-title">
                  {profile.assessments.length} evaluation
                  {profile.assessments.length === 1 ? "" : "s"} on record
                </p>
                <p className="summary-link-card-meta">
                  {avgEvalScore != null
                    ? `Average score ${avgEvalScore.toFixed(1)}/100`
                    : "No assessments yet"}
                </p>
              </div>
              <span className="summary-link-card-arrow" aria-hidden="true">
                →
              </span>
            </Link>
          </section>

          <section style={{ marginTop: "var(--space-6)" }}>
            <div className="section-header">
              <h2>Areas to improve</h2>
            </div>
            <Link href={`/so/${soId}/improve`} className="summary-link-card">
              <div>
                <p className="summary-link-card-title">
                  {improveCount === 0
                    ? "All clear"
                    : `${improveCount} item${improveCount === 1 ? "" : "s"} below target`}
                </p>
                <p className="summary-link-card-meta">
                  {improveCount === 0
                    ? `Every training and assessment score is at or above ${IMPROVE_THRESHOLD}`
                    : `Scores below ${IMPROVE_THRESHOLD}/100 — open for detail and next steps`}
                </p>
              </div>
              <span className="summary-link-card-arrow" aria-hidden="true">
                →
              </span>
            </Link>
          </section>

          <section style={{ marginTop: "var(--space-6)" }}>
            <div className="section-header">
              <h2>My Training</h2>
            </div>
            <Link href={`/so/${soId}/my-training`} className="summary-link-card">
              <div>
                <p className="summary-link-card-title">Assigned courses</p>
                <p className="summary-link-card-meta">
                  Programs your manager has assigned you, and your progress on each
                </p>
              </div>
              <span className="summary-link-card-arrow" aria-hidden="true">
                →
              </span>
            </Link>
          </section>
        </>
      )}
    </>
  );
}
