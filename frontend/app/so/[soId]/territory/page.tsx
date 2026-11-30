"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import dynamic from "next/dynamic";
import { coverageApi, TerritoryReport } from "../../../../lib/api";
import { useAuth } from "../../../../lib/auth";

const TerritoryMap = dynamic(() => import("../../../../components/TerritoryMap"), {
  ssr: false,
  loading: () => (
    <div className="loading-state" style={{ height: 420, justifyContent: "center" }}>
      <span className="spinner" />
      Loading map…
    </div>
  ),
});

export default function SoTerritoryPage() {
  const { soId } = useParams<{ soId: string }>();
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
      .soTerritory(soId, identity.userId)
      .then(setReport)
      .catch((err) => setError(String(err)));
  }, [identity, soId, router]);

  if (!identity) return null;

  const myOutlets = report?.outlets.filter((o) => o.assigned_so_id === soId) ?? [];
  const center: [number, number] | null =
    report && report.outlets.length > 0
      ? [
          report.outlets.reduce((s, o) => s + o.lat, 0) / report.outlets.length,
          report.outlets.reduce((s, o) => s + o.lng, 0) / report.outlets.length,
        ]
      : null;

  return (
    <>
      <header className="page-header">
        <span className="eyebrow">My territory</span>
        <h1>{report ? report.name : "Loading…"}</h1>
        {report && (
          <p className="subtitle">
            {report.region_code} region · {report.outlets.length} outlets · {myOutlets.length}{" "}
            assigned to you
          </p>
        )}
      </header>

      {error && <p className="error">{error}</p>}
      {!report && !error && (
        <div className="loading-state">
          <span className="spinner" />
          Loading territory…
        </div>
      )}

      {report && (
        <>
          <section className="card" style={{ marginBottom: "var(--space-6)", padding: 0, overflow: "hidden" }}>
            {center ? (
              <TerritoryMap outlets={report.outlets} center={center} />
            ) : (
              <div className="empty-state">
                <p>No outlets mapped for your territory.</p>
              </div>
            )}
          </section>

          <section>
            <div className="section-header">
              <h2>Outlets assigned to you</h2>
              <span className="small muted">{myOutlets.length}</span>
            </div>
            {myOutlets.length === 0 ? (
              <div className="empty-state">
                <p>No outlets are currently assigned to you in this territory.</p>
              </div>
            ) : (
              <div className="fit-list">
                {myOutlets.map((o) => (
                  <div className="fit-row" key={o.outlet_id}>
                    <div className="fit-row-main">
                      <span className="fit-row-name">{o.name}</span>
                      <span className="fit-row-product">
                        {o.outlet_type} · {o.monthly_footfall} monthly footfall
                      </span>
                    </div>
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
