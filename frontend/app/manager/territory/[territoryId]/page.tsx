"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import dynamic from "next/dynamic";
import { coverageApi, TerritoryReport } from "../../../../lib/api";
import { useAuth } from "../../../../lib/auth";

// Leaflet touches window on import — load the map only on the client.
const TerritoryMap = dynamic(() => import("../../../../components/TerritoryMap"), {
  ssr: false,
  loading: () => (
    <div className="loading-state" style={{ height: 420, justifyContent: "center" }}>
      <span className="spinner" />
      Loading map…
    </div>
  ),
});

export default function TerritoryReportPage() {
  const { territoryId } = useParams<{ territoryId: string }>();
  const router = useRouter();
  const { identity } = useAuth();
  const [report, setReport] = useState<TerritoryReport | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!identity) {
      router.replace("/");
      return;
    }
    coverageApi
      .territoryReport(territoryId, identity.userId)
      .then(setReport)
      .catch((err) => setError(String(err)));
  }, [identity, territoryId, router]);

  if (!identity) return null;

  const center: [number, number] | null =
    report && report.outlets.length > 0
      ? [
          report.outlets.reduce((s, o) => s + o.lat, 0) / report.outlets.length,
          report.outlets.reduce((s, o) => s + o.lng, 0) / report.outlets.length,
        ]
      : null;

  return (
    <>
      <Link href="/manager/territory" className="back-link">
        ← All territories
      </Link>
      <header className="page-header">
        <span className="eyebrow">Territory report</span>
        <h1>{report ? report.name : "Loading…"}</h1>
        {report && (
          <p className="subtitle">
            {report.region_code} region · {report.demand_tier} demand ·{" "}
            {report.sales_officers.length} SOs · {report.outlets.length} outlets
          </p>
        )}
      </header>

      {error && <p className="error">{error}</p>}
      {!report && !error && (
        <div className="loading-state">
          <span className="spinner" />
          Loading report…
        </div>
      )}

      {report && (
        <>
          <section className="card" style={{ marginBottom: "var(--space-6)", padding: 0, overflow: "hidden" }}>
            {center ? (
              <TerritoryMap outlets={report.outlets} center={center} />
            ) : (
              <div className="empty-state">
                <p>No outlets mapped for this territory.</p>
              </div>
            )}
          </section>

          <section style={{ marginBottom: "var(--space-8)" }}>
            <div className="section-header">
              <h2>Sales Officers in this territory</h2>
              <span className="small muted">{report.sales_officers.length}</span>
            </div>
            {report.sales_officers.length === 0 ? (
              <div className="empty-state">
                <p>No Sales Officers assigned to this territory.</p>
              </div>
            ) : (
              <div className="fit-list">
                {report.sales_officers.map((so) => (
                  <Link key={so.so_id} href={`/so/${so.so_id}`} className="fit-row fit-row-link">
                    <div className="fit-row-main">
                      <span className="fit-row-name">{so.name}</span>
                      <span className="fit-row-product">
                        {so.outlets_assigned} outlets · load {so.current_load} ·{" "}
                        {so.certified_products.length} certified products
                      </span>
                    </div>
                    <span className={`badge badge-${so.status}`}>{so.status}</span>
                    <span className="timeline-chevron" aria-hidden="true">
                      →
                    </span>
                  </Link>
                ))}
              </div>
            )}
          </section>

          <section>
            <div className="section-header">
              <h2>Outlets</h2>
              <span className="small muted">{report.outlets.length}</span>
            </div>
            <div className="fit-list">
              {report.outlets.map((o) => (
                <Link key={o.outlet_id} href={`/manager/outlet/${o.outlet_id}`} className="fit-row fit-row-link">
                  <div className="fit-row-main">
                    <span className="fit-row-name">{o.name}</span>
                    <span className="fit-row-product">
                      {o.outlet_type} · {o.monthly_footfall} footfall · SO: {o.assigned_so_name ?? "—"}
                    </span>
                  </div>
                  <span className="timeline-chevron" aria-hidden="true">
                    →
                  </span>
                </Link>
              ))}
            </div>
          </section>
        </>
      )}
    </>
  );
}
