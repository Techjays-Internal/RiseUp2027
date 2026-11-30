"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "../../../lib/auth";

export default function SettingsPage() {
  const router = useRouter();
  const { identity } = useAuth();

  useEffect(() => {
    if (!identity) router.replace("/");
  }, [identity, router]);

  if (!identity) return null;

  return (
    <>
      <header className="page-header">
        <span className="eyebrow">Manager workspace</span>
        <h1>Settings</h1>
        <p className="subtitle">
          How the Coverage Agent is configured for this environment. Read-only in the bootcamp
          demo.
        </p>
      </header>

      <section className="card">
        <h2>Decision threshold</h2>
        <div className="settings-grid">
          <div className="settings-item">
            <p className="settings-item-label">Minimum confidence to recommend</p>
            <p className="settings-item-value">55%</p>
            <p className="settings-item-note">
              Below this, the agent returns a &quot;hold&quot; decision for manual review instead
              of an assignment.
            </p>
          </div>
          <div className="settings-item">
            <p className="settings-item-label">Ranking retries before fallback</p>
            <p className="settings-item-value">2</p>
            <p className="settings-item-note">
              If the model output is invalid or unreachable after retries, a deterministic
              score-based ranking is used instead.
            </p>
          </div>
        </div>
      </section>

      <section className="card">
        <h2>Scoring weights</h2>
        <p className="subtitle" style={{ margin: "0 0 1rem" }}>
          Candidates in a shortlist are ranked on a weighted blend of these dimensions before the
          model reviews them.
        </p>
        <div className="weight-list">
          <WeightRow label="Product match" pct={40} />
          <WeightRow label="Proximity" pct={25} />
          <WeightRow label="Performance (6-month)" pct={20} />
          <WeightRow label="Current load" pct={15} />
          <WeightRow label="Training & assessment history" pct={0} note="tie-break only" />
        </div>
      </section>

      <section className="card">
        <h2>Model</h2>
        <div className="settings-grid">
          <div className="settings-item">
            <p className="settings-item-label">Provider</p>
            <p className="settings-item-value">OpenAI</p>
          </div>
          <div className="settings-item">
            <p className="settings-item-label">Model</p>
            <p className="settings-item-value">gpt-4o-mini</p>
          </div>
        </div>
      </section>
    </>
  );
}

function WeightRow({ label, pct, note }: { label: string; pct: number; note?: string }) {
  return (
    <div className="weight-row">
      <span className="weight-row-label">{label}</span>
      <div className="score-meter">
        <div className="score-meter-fill" style={{ width: `${pct}%` }} />
      </div>
      <span className="weight-row-value">{note ?? `${pct}%`}</span>
    </div>
  );
}
