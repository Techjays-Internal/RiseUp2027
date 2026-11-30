"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { coverageApi, SoProfile } from "../../../../../lib/api";
import { useAuth } from "../../../../../lib/auth";

const IMPROVE_THRESHOLD = 75;

function revisitNote(course: string, score: number): string {
  if (score >= IMPROVE_THRESHOLD) {
    return `Score met the ${IMPROVE_THRESHOLD}/100 target — no refresher needed right now.`;
  }
  return `Score fell below the ${IMPROVE_THRESHOLD}/100 target. Revisit the core material for "${course}" — focus on the sections that felt rushed the first time — then retake the assessment tied to this course when ready.`;
}

export default function TrainingDetailPage() {
  const { soId, sessionId } = useParams<{ soId: string; sessionId: string }>();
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

  const session = profile?.training_sessions.find((t) => t.session_id === sessionId) ?? null;

  return (
    <>
      <Link href={`/so/${soId}`} className="back-link">
        ← {profile ? profile.name : "Profile"}
      </Link>

      {error && <p className="error">{error}</p>}
      {!profile && !error && (
        <div className="loading-state">
          <span className="spinner" />
          Loading session…
        </div>
      )}

      {profile && !session && (
        <div className="empty-state">
          <p>This training session could not be found.</p>
        </div>
      )}

      {session && (
        <>
          <header className="page-header">
            <span className="eyebrow">Training session</span>
            <h1>{session.course}</h1>
            <p className="subtitle">Completed on {session.completed_on}</p>
          </header>

          <section className="card">
            <div className="detail-score-block">
              <span
                className={`detail-score-number ${
                  session.score < IMPROVE_THRESHOLD ? "score-low" : "score-good"
                }`}
              >
                {session.score.toFixed(1)}
              </span>
              <div className="detail-score-context">
                <div className="meter">
                  <div
                    className="meter-fill"
                    style={{ width: `${Math.min(100, session.score)}%` }}
                  />
                </div>
                <p className="muted small" style={{ margin: 0 }}>
                  {session.score < IMPROVE_THRESHOLD
                    ? `Below the ${IMPROVE_THRESHOLD}/100 target for this course.`
                    : `At or above the ${IMPROVE_THRESHOLD}/100 target for this course.`}
                </p>
              </div>
            </div>

            <div className="detail-meta-row">
              <div className="detail-meta-item">
                <span className="detail-meta-label">Course</span>
                <span className="detail-meta-value">{session.course}</span>
              </div>
              <div className="detail-meta-item">
                <span className="detail-meta-label">Product</span>
                <span className="detail-meta-value">{session.sku ?? "General"}</span>
              </div>
              <div className="detail-meta-item">
                <span className="detail-meta-label">Date</span>
                <span className="detail-meta-value">{session.completed_on}</span>
              </div>
            </div>

            <div className="notes-block">
              <h2>What to revisit</h2>
              <p className="revisit-note">{revisitNote(session.course, session.score)}</p>
            </div>
          </section>
        </>
      )}
    </>
  );
}
