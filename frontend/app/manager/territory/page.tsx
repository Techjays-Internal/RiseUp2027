"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { coverageApi, TerritorySummary } from "../../../lib/api";
import { useAuth } from "../../../lib/auth";

export default function TerritoriesIndexPage() {
  const router = useRouter();
  const { identity } = useAuth();
  const [territories, setTerritories] = useState<TerritorySummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!identity) {
      router.replace("/");
      return;
    }
    coverageApi
      .territories(identity.userId)
      .then(setTerritories)
      .catch((err) => setError(String(err)));
  }, [identity, router]);

  if (!identity) return null;

  // Group by region so the list reads like a real coverage footprint.
  const byRegion = (territories ?? []).reduce<Record<string, TerritorySummary[]>>((acc, t) => {
    (acc[t.region_code] ??= []).push(t);
    return acc;
  }, {});

  return (
    <>
      <header className="page-header">
        <span className="eyebrow">Coverage map</span>
        <h1>Territories</h1>
        <p className="subtitle">
          Every territory across the field. Open one to see its outlets on the interactive
          map, the Sales Officers covering it, and per-outlet detail.
        </p>
      </header>

      {error && <p className="error">{error}</p>}
      {!territories && !error && (
        <div className="loading-state">
          <span className="spinner" />
          Loading territories…
        </div>
      )}

      {territories &&
        Object.entries(byRegion).map(([region, items]) => (
          <section key={region} style={{ marginBottom: "var(--space-8)" }}>
            <div className="section-header">
              <h2>{region} region</h2>
              <span className="small muted">{items.length} territories</span>
            </div>
            <div className="fit-list">
              {items.map((t) => (
                <Link
                  key={t.territory_id}
                  href={`/manager/territory/${t.territory_id}`}
                  className="fit-row fit-row-link"
                >
                  <div className="fit-row-main">
                    <span className="fit-row-name">{t.name}</span>
                    <span className="fit-row-product">
                      {t.outlet_count} outlets · {t.so_count} SOs ·{" "}
                      {t.demand_tier} demand
                    </span>
                  </div>
                  <span className="badge badge-neutral">View map</span>
                  <span className="timeline-chevron" aria-hidden="true">
                    →
                  </span>
                </Link>
              ))}
            </div>
          </section>
        ))}
    </>
  );
}
