"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { coverageApi, SoAssignment } from "../../../../lib/api";
import { useAuth } from "../../../../lib/auth";

export default function MyTrainingPage() {
  const { soId } = useParams<{ soId: string }>();
  const router = useRouter();
  const { identity } = useAuth();
  const [assignments, setAssignments] = useState<SoAssignment[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!identity) {
      router.replace("/");
      return;
    }
    coverageApi
      .soTrainingAssignments(soId, identity.userId)
      .then(setAssignments)
      .catch((err) => setError(String(err)));
  }, [identity, soId, router]);

  if (!identity) return null;

  return (
    <>
      <Link href={`/so/${soId}`} className="back-link">
        ← Profile
      </Link>
      <header className="page-header">
        <span className="eyebrow">Sales Officer</span>
        <h1>My Training</h1>
        <p className="subtitle">Courses your manager has assigned you.</p>
      </header>

      {error && <p className="error">{error}</p>}
      {!assignments && !error && (
        <div className="loading-state">
          <span className="spinner" />
          Loading…
        </div>
      )}

      {assignments && assignments.length === 0 && (
        <div className="empty-state">
          <p>No training assigned yet.</p>
        </div>
      )}

      {assignments && assignments.length > 0 && (
        <div className="eval-list">
          {assignments.map((a) => (
            <div className="eval-item" key={a.assignment_id}>
              <div className="eval-item-head">
                <span className="badge badge-neutral">
                  {a.target_sku ?? "general"} · {a.delivery_mode}
                </span>
                <span className={`eval-item-score ${a.status === "completed" ? "score-good" : ""}`}>
                  {a.status === "completed" ? `${a.score?.toFixed(1)}/100` : "In progress"}
                </span>
              </div>
              <p className="eval-item-notes">{a.title}</p>
              <span className="eval-item-date">Assigned {a.assigned_at.slice(0, 10)}</span>
            </div>
          ))}
        </div>
      )}
    </>
  );
}
