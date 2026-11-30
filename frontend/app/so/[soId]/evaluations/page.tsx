"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { coverageApi, SoProfile } from "../../../../lib/api";
import { useAuth } from "../../../../lib/auth";

const IMPROVE_THRESHOLD = 75;

export default function EvaluationsListPage() {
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

  const summary = useMemo(() => {
    if (!profile || profile.assessments.length === 0) return null;
    const a = profile.assessments;
    const avg = a.reduce((s, x) => s + x.score, 0) / a.length;
    const passed = a.filter((x) => x.score >= IMPROVE_THRESHOLD).length;
    const sorted = [...a].sort((x, y) => y.score - x.score);
    const byType: Record<string, { count: number; total: number }> = {};
    for (const x of a) {
      byType[x.assessment_type] = byType[x.assessment_type] ?? { count: 0, total: 0 };
      byType[x.assessment_type].count += 1;
      byType[x.assessment_type].total += x.score;
    }
    return {
      count: a.length,
      avg,
      passRate: (passed / a.length) * 100,
      best: sorted[0],
      worst: sorted[sorted.length - 1],
      byType: Object.entries(byType).map(([type, v]) => ({
        type,
        count: v.count,
        avg: v.total / v.count,
      })),
    };
  }, [profile]);

  if (!identity) return null;

  return (
    <>
      <Link href={`/so/${soId}`} className="back-link">
        ← {profile ? profile.name : "Profile"}
      </Link>

      <header className="page-header">
        <span className="eyebrow">Sales Officer</span>
        <h1>Evaluations</h1>
        <p className="subtitle">Every formal assessment on record, most recent first.</p>
      </header>

      {error && <p className="error">{error}</p>}
      {!profile && !error && (
        <div className="loading-state">
          <span className="spinner" />
          Loading evaluations…
        </div>
      )}

      {profile && profile.assessments.length === 0 && (
        <div className="empty-state">
          <p>No evaluations on record for this Sales Officer.</p>
        </div>
      )}

      {summary && (
        <>
          <div className="stat-strip" style={{ marginBottom: "var(--space-5)" }}>
            <div className="stat">
              <span className="stat-value">{summary.count}</span>
              <span className="stat-label">Evaluations</span>
            </div>
            <div className="stat">
              <span className="stat-value">{summary.avg.toFixed(1)}</span>
              <span className="stat-label">Average score</span>
            </div>
            <div className="stat">
              <span className="stat-value">{summary.passRate.toFixed(0)}%</span>
              <span className="stat-label">At or above {IMPROVE_THRESHOLD}</span>
            </div>
          </div>

          <div className="card" style={{ marginBottom: "var(--space-6)" }}>
            <div className="perf-stat-grid" style={{ maxWidth: 640 }}>
              <div className="perf-stat">
                <span className="perf-stat-value score-good">{summary.best.score.toFixed(1)}</span>
                <span className="perf-stat-label">
                  Strongest — {summary.best.assessment_type}
                  {summary.best.sku ? ` (${summary.best.sku})` : ""}
                </span>
              </div>
              <div className="perf-stat">
                <span className={`perf-stat-value ${summary.worst.score < IMPROVE_THRESHOLD ? "score-low" : ""}`}>
                  {summary.worst.score.toFixed(1)}
                </span>
                <span className="perf-stat-label">
                  Weakest — {summary.worst.assessment_type}
                  {summary.worst.sku ? ` (${summary.worst.sku})` : ""}
                </span>
              </div>
              {summary.byType.map((t) => (
                <div className="perf-stat" key={t.type}>
                  <span className="perf-stat-value">{t.avg.toFixed(1)}</span>
                  <span className="perf-stat-label">
                    {t.type} avg ({t.count})
                  </span>
                </div>
              ))}
            </div>
          </div>

          <div className="section-header">
            <h2 style={{ margin: 0 }}>All evaluations</h2>
            <span className="small muted">most recent first</span>
          </div>
        </>
      )}

      {profile && profile.assessments.length > 0 && (
        <div className="eval-list">
          {[...profile.assessments]
            .sort((a, b) => (a.taken_on < b.taken_on ? 1 : -1))
            .map((a) => (
              <Link
                key={a.assessment_id}
                href={`/so/${soId}/evaluations/${a.assessment_id}`}
                className="eval-card"
              >
                <div className="eval-item-head">
                  <span className="badge badge-neutral">
                    {a.assessment_type}
                    {a.sku ? ` — ${a.sku}` : ""}
                  </span>
                  <span
                    className={`eval-item-score ${
                      a.score < IMPROVE_THRESHOLD ? "score-low" : "score-good"
                    }`}
                  >
                    {a.score.toFixed(1)}/100
                  </span>
                </div>
                <p className="eval-item-notes">{a.evaluator_notes}</p>
                <span className="eval-item-date">{a.taken_on}</span>
              </Link>
            ))}
        </div>
      )}
    </>
  );
}
