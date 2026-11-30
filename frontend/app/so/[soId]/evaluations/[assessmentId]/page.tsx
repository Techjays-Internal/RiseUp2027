"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { coverageApi, SoProfile } from "../../../../../lib/api";
import { useAuth } from "../../../../../lib/auth";

const IMPROVE_THRESHOLD = 75;

export default function EvaluationDetailPage() {
  const { soId, assessmentId } = useParams<{ soId: string; assessmentId: string }>();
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

  if (!identity) return null;

  const assessment = profile?.assessments.find((a) => a.assessment_id === assessmentId) ?? null;

  return (
    <>
      <Link href={`/so/${soId}/evaluations`} className="back-link">
        ← All evaluations
      </Link>

      {error && <p className="error">{error}</p>}
      {!profile && !error && (
        <div className="loading-state">
          <span className="spinner" />
          Loading evaluation…
        </div>
      )}

      {profile && !assessment && (
        <div className="empty-state">
          <p>This evaluation could not be found.</p>
        </div>
      )}

      {assessment && (
        <>
          <header className="page-header">
            <span className="eyebrow">Evaluation</span>
            <h1>
              {assessment.assessment_type}
              {assessment.sku ? ` — ${assessment.sku}` : ""}
            </h1>
            <p className="subtitle">Taken on {assessment.taken_on}</p>
          </header>

          <section className="card">
            <div className="detail-score-block">
              <span
                className={`detail-score-number ${
                  assessment.score < IMPROVE_THRESHOLD ? "score-low" : "score-good"
                }`}
              >
                {assessment.score.toFixed(1)}
              </span>
              <div className="detail-score-context">
                <div className="meter">
                  <div
                    className="meter-fill"
                    style={{ width: `${Math.min(100, assessment.score)}%` }}
                  />
                </div>
                <p className="muted small" style={{ margin: 0 }}>
                  {assessment.score < IMPROVE_THRESHOLD
                    ? `Below the ${IMPROVE_THRESHOLD}/100 target for this assessment type.`
                    : `At or above the ${IMPROVE_THRESHOLD}/100 target for this assessment type.`}
                </p>
              </div>
            </div>

            <div className="detail-meta-row">
              <div className="detail-meta-item">
                <span className="detail-meta-label">Product</span>
                <span className="detail-meta-value">{assessment.sku ?? "General"}</span>
              </div>
              <div className="detail-meta-item">
                <span className="detail-meta-label">Date</span>
                <span className="detail-meta-value">{assessment.taken_on}</span>
              </div>
              <div className="detail-meta-item">
                <span className="detail-meta-label">Type</span>
                <span className="detail-meta-value">{assessment.assessment_type}</span>
              </div>
            </div>

            <div className="notes-block">
              <h2>Evaluator notes</h2>
              <p className="notes-quote">{assessment.evaluator_notes}</p>
            </div>
          </section>
        </>
      )}
    </>
  );
}
