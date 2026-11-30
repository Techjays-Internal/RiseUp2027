"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { coverageApi, OutletDetail } from "../../../../lib/api";
import { useAuth } from "../../../../lib/auth";

export default function OutletDetailPage() {
  const { outletId } = useParams<{ outletId: string }>();
  const router = useRouter();
  const { identity } = useAuth();
  const [outlet, setOutlet] = useState<OutletDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!identity) {
      router.replace("/");
      return;
    }
    coverageApi
      .outletDetail(outletId, identity.userId)
      .then(setOutlet)
      .catch((err) => setError(String(err)));
  }, [identity, outletId, router]);

  if (!identity) return null;

  const totalUnits = outlet?.products.reduce((s, p) => s + p.units_per_month, 0) ?? 0;

  return (
    <>
      {outlet && (
        <Link href={`/manager/territory/${outlet.territory_id}`} className="back-link">
          ← {outlet.territory_name}
        </Link>
      )}
      <header className="page-header">
        <span className="eyebrow">Outlet</span>
        <h1>{outlet ? outlet.name : "Loading…"}</h1>
        {outlet && (
          <p className="subtitle">
            {outlet.outlet_type} · {outlet.territory_name} ({outlet.region_code}) ·{" "}
            {outlet.monthly_footfall} monthly footfall
          </p>
        )}
      </header>

      {error && <p className="error">{error}</p>}
      {!outlet && !error && (
        <div className="loading-state">
          <span className="spinner" />
          Loading outlet…
        </div>
      )}

      {outlet && (
        <>
          <section className="card" style={{ marginBottom: "var(--space-6)" }}>
            <h2>At a glance</h2>
            <div className="perf-stat-grid" style={{ maxWidth: 520 }}>
              <div className="perf-stat">
                <span className="perf-stat-value">
                  {outlet.assigned_so_name ? (
                    <Link href={`/so/${outlet.assigned_so_id}`} className="candidate-name-link">
                      {outlet.assigned_so_name}
                    </Link>
                  ) : (
                    "—"
                  )}
                </span>
                <span className="perf-stat-label">Assigned SO</span>
              </div>
              <div className="perf-stat">
                <span className="perf-stat-value">{outlet.products.length}</span>
                <span className="perf-stat-label">Products taken</span>
              </div>
              <div className="perf-stat">
                <span className="perf-stat-value">{totalUnits.toLocaleString()}</span>
                <span className="perf-stat-label">Units / month</span>
              </div>
            </div>
          </section>

          <section>
            <div className="section-header">
              <h2>Products they take from us</h2>
              <span className="small muted">{outlet.products.length}</span>
            </div>
            {outlet.products.length === 0 ? (
              <div className="empty-state">
                <p>This outlet doesn&apos;t take any of our products yet.</p>
              </div>
            ) : (
              <div className="fit-list">
                {outlet.products.map((p) => (
                  <div className="fit-row" key={p.sku}>
                    <div className="fit-row-main">
                      <span className="fit-row-name">{p.product_name}</span>
                      <span className="fit-row-product">
                        {p.category} · {p.sku}
                      </span>
                    </div>
                    <span className="fit-row-rate">{p.units_per_month}/mo</span>
                  </div>
                ))}
              </div>
            )}
          </section>
        </>
      )}
    </>
  );
}
