"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { coverageApi, RosterResult } from "../../../lib/api";
import { useAuth } from "../../../lib/auth";

export default function RosterPage() {
  const router = useRouter();
  const { identity } = useAuth();
  const [result, setResult] = useState<RosterResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!identity) router.replace("/");
  }, [identity, router]);

  if (!identity) return null;

  async function generate() {
    if (!identity) return;
    setBusy(true);
    setError(null);
    try {
      setResult(await coverageApi.generateRoster(identity.userId));
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <header className="page-header">
        <span className="eyebrow">Manager workspace</span>
        <h1>Roster</h1>
        <p className="subtitle">
          One click rosters every active Sales Officer onto the product they&apos;re strongest on,
          balancing workload and using their best-selling day.
        </p>
      </header>

      {error && <p className="error">{error}</p>}

      <div className="actions" style={{ marginBottom: "var(--space-6)" }}>
        <button className="primary-button" disabled={busy} onClick={generate}>
          {busy ? "Generating roster…" : result ? "Re-generate roster" : "Generate roster"}
        </button>
      </div>

      {result && result.used_fallback && (
        <p className="muted small">
          Deterministic roster (LLM balancer unavailable) — each SO on their strongest product.
        </p>
      )}

      {result && (
        <div className="fit-list">
          {result.roster.map((r) => (
            <div className="fit-row" key={r.so_id}>
              <div className="fit-row-main">
                <Link href={`/so/${r.so_id}`} className="fit-row-name candidate-name-link">
                  {r.name}
                </Link>
                <span className="fit-row-product">
                  Focus: <strong>{r.sku}</strong>
                  {r.sell_through != null ? ` · ${(r.sell_through * 100).toFixed(0)}% sell-through` : ""}
                  {r.best_day ? ` · best on ${r.best_day}` : ""} · load {r.load}
                </span>
              </div>
            </div>
          ))}
        </div>
      )}

      {!result && !busy && (
        <div className="empty-state">
          <p>No roster generated yet. Click “Generate roster” to assign every active SO.</p>
        </div>
      )}
    </>
  );
}
