"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import {
  coverageApi,
  DemoUsers,
  TrainingFitRecommendation,
  TrainingProgram,
} from "../../../../lib/api";
import { useAuth } from "../../../../lib/auth";

export default function TrainingProgramDetailPage() {
  const { programId } = useParams<{ programId: string }>();
  const router = useRouter();
  const { identity } = useAuth();
  const [program, setProgram] = useState<TrainingProgram | null>(null);
  const [users, setUsers] = useState<DemoUsers | null>(null);
  const [selectedSo, setSelectedSo] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [fit, setFit] = useState<Record<string, TrainingFitRecommendation>>({});

  function load() {
    if (!identity) return;
    coverageApi.getTrainingProgram(programId, identity.userId).then(setProgram).catch((err) => setError(String(err)));
  }

  useEffect(() => {
    if (!identity) {
      router.replace("/");
      return;
    }
    load();
    coverageApi.demoUsers(identity.userId).then((u) => {
      setUsers(u);
      setSelectedSo(u.sales_officers[0]?.so_id ?? "");
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [identity, programId, router]);

  if (!identity) return null;

  async function assign() {
    if (!identity || !selectedSo) return;
    setBusy(true);
    try {
      await coverageApi.assignTrainingProgram(programId, selectedSo, identity.userId);
      load();
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  }

  async function markComplete(assignmentId: string) {
    if (!identity) return;
    const scoreStr = prompt("Assessment score (0–100)?", "80");
    if (scoreStr === null) return;
    const score = Number(scoreStr);
    if (Number.isNaN(score)) return;
    setBusy(true);
    try {
      await coverageApi.completeTrainingAssignment(assignmentId, score, identity.userId);
      load();
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  }

  async function getFit(assignmentId: string) {
    if (!identity) return;
    setBusy(true);
    try {
      const rec = await coverageApi.trainingFitRecommendation(assignmentId, identity.userId);
      setFit((prev) => ({ ...prev, [assignmentId]: rec }));
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  }

  const unassignedSos = users?.sales_officers.filter(
    (so) => !program?.assignments.some((a) => a.so_id === so.so_id)
  );

  return (
    <>
      <Link href="/manager/training" className="back-link">
        ← All programs
      </Link>
      <header className="page-header">
        <span className="eyebrow">Training program</span>
        <h1>{program ? program.title : "Loading…"}</h1>
        {program && (
          <p className="subtitle">
            {program.target_sku ?? "general"} · {program.delivery_mode} delivery
          </p>
        )}
      </header>

      {error && <p className="error">{error}</p>}
      {!program && !error && (
        <div className="loading-state">
          <span className="spinner" />
          Loading…
        </div>
      )}

      {program && (
        <>
          <section className="card" style={{ marginBottom: "var(--space-6)" }}>
            <h2>Curriculum</h2>
            {program.used_fallback_curriculum && (
              <p className="muted small">
                Note: deterministic fallback curriculum was used (LLM gateway unreachable).
              </p>
            )}
            <ul className="timeline">
              {program.modules.map((m, i) => (
                <li key={i}>
                  <span className="timeline-body">
                    <strong>{m.title}</strong> — {m.description}
                  </span>
                </li>
              ))}
            </ul>
            {program.source_documents.length > 0 && (
              <p className="muted small" style={{ marginTop: "var(--space-4)" }}>
                Source documents: {program.source_documents.join(", ")}
              </p>
            )}
          </section>

          <section className="card">
            <div className="section-header">
              <h2>Assigned Sales Officers</h2>
              <span className="small muted">{program.assignments.length}</span>
            </div>

            {program.assignments.length === 0 ? (
              <div className="empty-state">
                <p>No one assigned yet.</p>
              </div>
            ) : (
              <div className="eval-list">
                {program.assignments.map((a) => (
                  <div className="eval-item" key={a.assignment_id}>
                    <div className="eval-item-head">
                      <span className="badge badge-neutral">{a.so_name ?? a.so_id}</span>
                      <span className={`eval-item-score ${a.status === "completed" ? "score-good" : ""}`}>
                        {a.status === "completed" ? `${a.score?.toFixed(1)}/100` : "In progress"}
                      </span>
                    </div>
                    <span className="eval-item-date">Assigned {a.assigned_at.slice(0, 10)}</span>
                    <div className="actions" style={{ marginTop: "var(--space-3)" }}>
                      {a.status !== "completed" ? (
                        <button className="secondary-button" disabled={busy} onClick={() => markComplete(a.assignment_id)}>
                          Mark assessment complete
                        </button>
                      ) : (
                        !fit[a.assignment_id] && (
                          <button className="primary-button" disabled={busy} onClick={() => getFit(a.assignment_id)}>
                            Recommend best-fit product →
                          </button>
                        )
                      )}
                    </div>
                    {fit[a.assignment_id] && (
                      <div className="card" style={{ marginTop: "var(--space-3)", background: "var(--accent-soft-bg)" }}>
                        <p className="decision-main" style={{ fontSize: "1rem" }}>
                          Best fit: <strong>{fit[a.assignment_id].best_sku}</strong>{" "}
                          <span className="confidence">
                            — {(fit[a.assignment_id].confidence * 100).toFixed(0)}% confidence
                          </span>
                        </p>
                        <p className="rationale" style={{ margin: 0 }}>{fit[a.assignment_id].rationale}</p>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}

            {unassignedSos && unassignedSos.length > 0 && (
              <div className="actions" style={{ marginTop: "var(--space-5)" }}>
                <select value={selectedSo} onChange={(e) => setSelectedSo(e.target.value)}>
                  {unassignedSos.map((so) => (
                    <option key={so.so_id} value={so.so_id}>
                      {so.name}
                    </option>
                  ))}
                </select>
                <button className="primary-button" disabled={busy} onClick={assign}>
                  Assign
                </button>
              </div>
            )}
          </section>
        </>
      )}
    </>
  );
}
