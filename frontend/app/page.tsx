"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { coverageApi, DemoUsers } from "../lib/api";
import { useAuth } from "../lib/auth";

type Step = "role" | "pick-so";

export default function Home() {
  const router = useRouter();
  const { identity, login } = useAuth();
  const [users, setUsers] = useState<DemoUsers | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [step, setStep] = useState<Step>("role");
  const [selectedSoId, setSelectedSoId] = useState<string | null>(null);

  useEffect(() => {
    if (identity) {
      router.replace(identity.role === "manager" ? "/manager" : `/so/${identity.userId}`);
      return;
    }
    coverageApi
      .demoUsers()
      .then((data) => {
        setUsers(data);
        const firstActive = data.sales_officers.find((so) => so.status === "active");
        setSelectedSoId(firstActive?.so_id ?? data.sales_officers[0]?.so_id ?? null);
      })
      .catch((err) => setError(String(err)));
  }, [identity, router]);

  if (identity) return null;

  function continueAsSo() {
    if (!users || !selectedSoId) return;
    const so = users.sales_officers.find((s) => s.so_id === selectedSoId);
    if (!so) return;
    login({ userId: so.so_id, role: "so", name: so.name });
  }

  return (
    <div className="login-screen">
      <div className="login-panel">
        <div className="login-brand">
          <span className="eyebrow">Rise Up field force</span>
          <h1>Territory Coverage Agent</h1>
          <p>Sign in to continue to the coverage workspace.</p>
        </div>

        {error && <p className="error">Could not reach the backend: {error}</p>}

        {!users && !error && (
          <div className="loading-state" style={{ justifyContent: "center" }}>
            <span className="spinner" />
            Connecting…
          </div>
        )}

        {users && step === "role" && (
          <>
            <div className="role-choices">
              <button
                className="role-choice role-choice-primary"
                onClick={() => login({ userId: users.manager.user_id, role: "manager", name: users.manager.name })}
              >
                <span className="role-choice-title">Login as Territory Manager</span>
                <span className="role-choice-desc">
                  Review absence alerts, AI coverage recommendations, and approvals.
                </span>
              </button>

              <button className="role-choice role-choice-secondary" onClick={() => setStep("pick-so")}>
                <span className="role-choice-title">Login as Sales Officer</span>
                <span className="role-choice-desc">
                  View your own performance, training, and assessment history.
                </span>
              </button>
            </div>
            <p className="login-footnote">Demo environment — no password required.</p>
          </>
        )}

        {users && step === "pick-so" && (
          <>
            <button className="login-step-back" onClick={() => setStep("role")}>
              ← Back
            </button>
            <div className="so-picker" role="radiogroup" aria-label="Choose a Sales Officer">
              {users.sales_officers.map((so) => (
                <button
                  key={so.so_id}
                  className="so-picker-row"
                  role="radio"
                  aria-checked={selectedSoId === so.so_id}
                  onClick={() => setSelectedSoId(so.so_id)}
                >
                  <span className="so-picker-row-name">
                    <span className="so-picker-radio" />
                    {so.name}
                  </span>
                  <span className={`badge badge-${so.status}`}>{so.status}</span>
                </button>
              ))}
            </div>
            <button className="primary-button" style={{ width: "100%" }} disabled={!selectedSoId} onClick={continueAsSo}>
              Continue
            </button>
          </>
        )}
      </div>
    </div>
  );
}
