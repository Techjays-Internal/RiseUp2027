"use client";

import dynamic from "next/dynamic";

const DistributionFlow = dynamic(() => import("../../../components/DistributionFlow"), {
  ssr: false,
  loading: () => (
    <div className="loading-state" style={{ height: 480, justifyContent: "center" }}>
      <span className="spinner" />
      Loading diagram…
    </div>
  ),
});

const GAPS = [
  { id: 1, name: "Ghost / fictitious outlets", tier: 1, note: "Fake outlets claim schemes with no real sales. KPMG India; 100k+ cases surfaced." },
  { id: 2, name: "GPS / geo-spoofed visits", tier: 1, note: "Mock-location apps fake field coverage and TA/DA claims." },
  { id: 3, name: "BTL trade-scheme leakage", tier: 1, note: "Trade spend 7–15% of sales; executor = reporter. Threshold-hugging, end-date surges." },
  { id: 4, name: "Secondary-sales black box", tier: 1, note: "Brands see primary 95–99%, secondary sell-through is invisible — the root cause." },
  { id: 5, name: "Demand / overstock–stockout", tier: 2, note: "20–35% excess inventory alongside stockouts. Most proven AI ROI (C3 AI/GSK ~20%)." },
  { id: 6, name: "Field-force productivity / SO-fit", tier: 2, note: "Only ~55% of planned visits covered. Our W1 wedge — now built." },
  { id: 7, name: "Order & pickup consolidation", tier: 3, note: "Under-filled trips; DSD logistics 8–15% of net sales." },
  { id: 8, name: "FEFO / near-expiry (pharma)", tier: 3, note: "Manual batch selection → write-offs; no domestic track-and-trace." },
  { id: 9, name: "Grey-market diversion", tier: 3, note: "~30% discount grey channels; counterfeits enter via distributors." },
];

const MODULES = [
  {
    key: "A", name: "Field-Force Intelligence",
    features: [
      { n: 1, name: "Territory Coverage Agent", status: "built" },
      { n: 2, name: "SO performance & product-fit", status: "built" },
      { n: 3, name: "SO field co-pilot (next-best-SKU)", status: "future" },
      { n: 4, name: "Beat / route optimization", status: "partial" },
    ],
  },
  {
    key: "B", name: "Training & Assessment",
    features: [
      { n: 5, name: "AI-native training generation (RAG)", status: "built" },
      { n: 6, name: "Personalized training", status: "built" },
      { n: 7, name: "AI assessment (quiz / voice interview)", status: "future" },
      { n: 8, name: "AI classroom (Konva whiteboard)", status: "future" },
    ],
  },
  {
    key: "C", name: "Logistics & Fulfilment",
    features: [
      { n: 9, name: "Order & pickup consolidation", status: "future" },
      { n: 10, name: "Route-merge & fuel optimization", status: "future" },
      { n: 11, name: "Minimum-order / drop-size economics", status: "future" },
    ],
  },
  {
    key: "D", name: "Fraud & Leakage Engine",
    features: [
      { n: 12, name: "Ghost / fictitious outlet detection", status: "future" },
      { n: 13, name: "Geo-spoof / fake-visit detection", status: "future" },
      { n: 14, name: "BTL scheme-claim leakage", status: "future" },
      { n: 15, name: "Benami distributor detection", status: "future" },
      { n: 16, name: "Grey-market / diversion detection", status: "future" },
    ],
  },
  {
    key: "E", name: "Demand & Inventory",
    features: [
      { n: 17, name: "Demand forecasting", status: "future" },
      { n: 18, name: "Replenishment optimization", status: "future" },
      { n: 19, name: "FEFO / near-expiry management", status: "future" },
    ],
  },
  {
    key: "F", name: "Visibility & Platform",
    features: [
      { n: 20, name: "Secondary-sales reconstruction", status: "future" },
      { n: 21, name: "Standard reports", status: "built" },
      { n: 22, name: "Notifications & manager console", status: "built" },
      { n: 23, name: "Pharma traceability", status: "future" },
    ],
  },
];

const ROADMAP = [
  { week: "W1 — now", theme: "Field-force intelligence", items: "Territory Coverage Agent, product-fit, roster, training, standard reports, map", done: true },
  { week: "W2", theme: "Demand & secondary-sales", items: "Demand forecasting, replenishment, secondary-sales reconstruction, RAG training on self-hosted model" },
  { week: "W3", theme: "Fraud & logistics", items: "Ghost-outlet / geo-spoof / BTL-leakage detection, order consolidation, voice assessment" },
];

const STATUS_LABEL: Record<string, string> = { built: "Built", partial: "Partial", future: "Future" };

export default function FutureScopesPage() {
  return (
    <>
      <header className="page-header">
        <span className="eyebrow">Product vision</span>
        <h1>Future Scopes</h1>
        <p className="subtitle">
          What this platform is becoming — an AI layer over the whole FMCG/pharma distribution
          chain. Grounded in verified research (KPMG India, CCI, FICCI CASCADE, HUL, C3 AI/GSK).
          The Territory Coverage slice shipped is one wedge of a 23-feature map.
        </p>
      </header>

      <section className="card" style={{ marginBottom: "var(--space-6)", padding: "var(--space-4)" }}>
        <div className="section-header">
          <h2>The distribution chain & where AI plugs in</h2>
        </div>
        <p className="muted small" style={{ marginBottom: "var(--space-3)" }}>
          Product flows factory → distributor → sales officer → retailer → consumer. The chain is
          opaque past the first hop — the <strong>secondary-sales black box</strong> is the
          root-cause blind spot that hides fraud, overstock, and lost coverage.
        </p>
        <div className="flow-legend">
          <span><span className="legend-dot" style={{ background: "#2f5d4c" }} /> Built</span>
          <span><span className="legend-dot" style={{ background: "#b5491e" }} /> Future</span>
          <span><span className="legend-dot" style={{ background: "#8a6d1e" }} /> Visibility gap</span>
        </div>
        <DistributionFlow />
      </section>

      <section style={{ marginBottom: "var(--space-8)" }}>
        <div className="section-header">
          <h2>The 9 research-validated gaps</h2>
          <span className="small muted">by tier (impact × feasibility)</span>
        </div>
        <div className="gap-grid">
          {GAPS.map((g) => (
            <div className={`gap-card tier-${g.tier}`} key={g.id}>
              <div className="gap-card-head">
                <span className="gap-num">#{g.id}</span>
                <span className="badge badge-neutral">Tier {g.tier}</span>
              </div>
              <p className="gap-name">{g.name}</p>
              <p className="muted small">{g.note}</p>
            </div>
          ))}
        </div>
      </section>

      <section style={{ marginBottom: "var(--space-8)" }}>
        <div className="section-header">
          <h2>The full feature map — 23 features, 6 modules</h2>
        </div>
        <div className="module-grid">
          {MODULES.map((m) => (
            <div className="module-card" key={m.key}>
              <p className="module-title">
                <span className="module-key">{m.key}</span> {m.name}
              </p>
              <ul className="module-features">
                {m.features.map((f) => (
                  <li key={f.n} className={`feature-row feature-${f.status}`}>
                    <span className="feature-name">{f.name}</span>
                    <span className={`feature-badge feature-badge-${f.status}`}>
                      {STATUS_LABEL[f.status]}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </section>

      <section>
        <div className="section-header">
          <h2>Delivery roadmap</h2>
        </div>
        <div className="roadmap">
          {ROADMAP.map((r) => (
            <div className={`roadmap-step ${r.done ? "roadmap-done" : ""}`} key={r.week}>
              <div className="roadmap-step-head">
                <span className="roadmap-week">{r.week}</span>
                {r.done && <span className="badge badge-active">Shipped</span>}
              </div>
              <p className="roadmap-theme">{r.theme}</p>
              <p className="muted small">{r.items}</p>
            </div>
          ))}
        </div>
      </section>
    </>
  );
}
