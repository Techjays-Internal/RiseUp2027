"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { coverageApi, DevelopmentRecommendation } from "../../../../../lib/api";
import { useAuth } from "../../../../../lib/auth";

const DECISION_LABEL: Record<string, string> = {
  swap_and_test: "Swap to another product & test",
  keep_and_test: "Keep a few more days & test",
  train: "Assign training first",
  both: "Swap now & flag for training",
  hold: "Hold — needs manager review",
};

export default function DevelopmentRecommendationPage() {
  const { soId, sku } = useParams<{ soId: string; sku: string }>();
  const router = useRouter();
  const { identity } = useAuth();
  const [report, setReport] = useState<DevelopmentRecommendation | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!identity) {
      router.replace("/");
      return;
    }
    coverageApi
      .developmentRecommendation(soId, sku, identity.userId)
      .then(setReport)
      .catch((err) => setError(String(err)));
  }, [identity, soId, sku, router]);

  if (!identity) return null;

  const isHold = report?.decision === "hold";

  return (
    <>
      <Link href="/manager/product-fit" className="back-link">
        ← Product performance
      </Link>
      <header className="page-header">
        <span className="eyebrow">Development recommendation</span>
        <h1>{report ? report.product_name : "Loading…"}</h1>
        {report && (
          <p className="subtitle">
            {soId} ·{" "}
            {report.sell_through_rate != null
              ? `${(report.sell_through_rate * 100).toFixed(0)}% sell-through (90 days)`
              : "no recent data"}
          </p>
        )}
      </header>

      {error && <p className="error">{error}</p>}
      {!report && !error && (
        <div className="loading-state">
          <span className="spinner" />
          Running the development advisor…
        </div>
      )}

      {report && (
        <section className={`card decision-card ${isHold ? "decision-hold" : "decision-recommend"}`}>
          <div className="decision-header">
            <span className={`badge badge-${isHold ? "alert" : "active"}`}>
              {DECISION_LABEL[report.decision]}
            </span>
          </div>

          {report.confidence != null && (
            <>
              <p className="decision-main">
                Confidence <strong>{(report.confidence * 100).toFixed(0)}%</strong>
              </p>
              <div className="meter">
                <div className="meter-fill" style={{ width: `${report.confidence * 100}%` }} />
              </div>
            </>
          )}

          {report.swap_target_sku && (
            <p className="decision-main">
              Suggested swap target: <strong>{report.swap_target_sku}</strong>
            </p>
          )}

          <p className="rationale">{report.rationale}</p>

          {report.hold_reason && isHold && (
            <p className="muted small">{report.hold_reason}</p>
          )}

          {report.used_fallback && (
            <p className="muted small">
              Note: deterministic fallback reasoning was used (LLM output invalid after retries,
              or the LLM gateway was unreachable).
            </p>
          )}

          {(report.decision === "train" || report.decision === "both") && (
            <div className="actions">
              <Link href="/manager/training" className="primary-button">
                Create a training program →
              </Link>
            </div>
          )}
        </section>
      )}
    </>
  );
}
