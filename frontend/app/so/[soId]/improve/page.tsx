"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { coverageApi, SoProfile } from "../../../../lib/api";
import { useAuth } from "../../../../lib/auth";

const IMPROVE_THRESHOLD = 75;

type ImproveItem = {
  key: string;
  title: string;
  score: number;
  notes: string;
  date: string;
  href: string;
};

export default function ImprovePage() {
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

  const improveItems: ImproveItem[] = useMemo(() => {
    if (!profile) return [];
    const fromAssessments: ImproveItem[] = profile.assessments
      .filter((a) => a.score < IMPROVE_THRESHOLD)
      .map((a) => ({
        key: `a-${a.assessment_id}`,
        title: `${a.assessment_type}${a.sku ? ` — ${a.sku}` : ""}`,
        score: a.score,
        notes: a.evaluator_notes,
        date: a.taken_on,
        href: `/so/${soId}/evaluations/${a.assessment_id}`,
      }));
    const fromTraining: ImproveItem[] = profile.training_sessions
      .filter((t) => t.score < IMPROVE_THRESHOLD)
      .map((t) => ({
        key: `t-${t.session_id}`,
        title: `${t.course}${t.sku ? ` — ${t.sku}` : ""}`,
        score: t.score,
        notes: "Score below target — consider a refresher session.",
        date: t.completed_on,
        href: `/so/${soId}/training/${t.session_id}`,
      }));
    return [...fromAssessments, ...fromTraining].sort((a, b) => a.score - b.score);
  }, [profile, soId]);

  if (!identity) return null;

  return (
    <>
      <Link href={`/so/${soId}`} className="back-link">
        ← {profile ? profile.name : "Profile"}
      </Link>

      <header className="page-header">
        <span className="eyebrow">Sales Officer</span>
        <h1>Areas to improve</h1>
        <p className="subtitle">
          Any training or assessment score below {IMPROVE_THRESHOLD}/100, lowest first.
        </p>
      </header>

      {error && <p className="error">{error}</p>}
      {!profile && !error && (
        <div className="loading-state">
          <span className="spinner" />
          Loading…
        </div>
      )}

      {profile && improveItems.length === 0 && (
        <div className="improve-summary">
          <p className="all-clear-note">
            No areas below target — every training and assessment score is at or above{" "}
            {IMPROVE_THRESHOLD}.
          </p>
        </div>
      )}

      {profile && improveItems.length > 0 && (
        <div className="improve-list">
          {improveItems.map((item) => (
            <Link key={item.key} href={item.href} className="improve-card">
              <div className="improve-item-main">
                <p className="improve-item-title">{item.title}</p>
                <p className="improve-item-notes">{item.notes}</p>
                <span className="eval-item-date">{item.date}</span>
              </div>
              <span className="improve-item-score">{item.score.toFixed(1)}</span>
            </Link>
          ))}
        </div>
      )}
    </>
  );
}
