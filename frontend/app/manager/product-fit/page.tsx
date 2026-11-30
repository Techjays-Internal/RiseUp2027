"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { coverageApi, ProductFitRow } from "../../../lib/api";
import { useAuth } from "../../../lib/auth";

const BAND_META = {
  poor: { title: "Needs attention", hint: "Below 40% sell-through over the last 90 days — likely a swap or training case." },
  watch: { title: "Watch", hint: "40–70% sell-through — worth keeping an eye on." },
  good: { title: "Performing well", hint: "70%+ sell-through — no action needed." },
} as const;

export default function ProductFitPage() {
  const router = useRouter();
  const { identity } = useAuth();
  const [rows, setRows] = useState<ProductFitRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [activeSku, setActiveSku] = useState<string | null>(null);

  useEffect(() => {
    if (!identity) {
      router.replace("/");
      return;
    }
    coverageApi
      .productFit(identity.userId)
      .then(setRows)
      .catch((err) => setError(String(err)));
  }, [identity, router]);

  // Distinct products across all rows — backs the product filter tabs.
  const products = useMemo(() => {
    if (!rows) return [];
    const seen = new Map<string, string>();
    rows.forEach((r) => seen.set(r.sku, r.product_name));
    return [...seen.entries()]
      .map(([sku, product_name]) => ({ sku, product_name }))
      .sort((a, b) => a.product_name.localeCompare(b.product_name));
  }, [rows]);

  const grouped = useMemo(() => {
    if (!rows) return null;
    const scoped = activeSku ? rows.filter((r) => r.sku === activeSku) : rows;
    return {
      poor: scoped.filter((r) => r.band === "poor").sort((a, b) => a.sell_through_rate - b.sell_through_rate),
      watch: scoped.filter((r) => r.band === "watch").sort((a, b) => a.sell_through_rate - b.sell_through_rate),
      good: scoped.filter((r) => r.band === "good").sort((a, b) => b.sell_through_rate - a.sell_through_rate),
    };
  }, [rows, activeSku]);

  if (!identity) return null;

  return (
    <>
      <header className="page-header">
        <span className="eyebrow">Manager workspace</span>
        <h1>Product Performance</h1>
        <p className="subtitle">
          Sell-through per Sales Officer per product, trailing 90 days — sell-in (units given) vs.
          sell-out (units actually sold). Open an item below the "good" band for an AI
          swap-vs-train recommendation.
        </p>
      </header>

      {products.length > 0 && (
        <div className="filter-tabs" role="tablist" aria-label="Filter by product">
          <button
            type="button"
            role="tab"
            aria-selected={activeSku === null}
            className={`filter-tab ${activeSku === null ? "filter-tab-active" : ""}`}
            onClick={() => setActiveSku(null)}
          >
            All products
          </button>
          {products.map((p) => (
            <button
              key={p.sku}
              type="button"
              role="tab"
              aria-selected={activeSku === p.sku}
              className={`filter-tab ${activeSku === p.sku ? "filter-tab-active" : ""}`}
              onClick={() => setActiveSku(p.sku)}
            >
              {p.product_name}
            </button>
          ))}
        </div>
      )}

      {error && <p className="error">{error}</p>}
      {!rows && !error && (
        <div className="loading-state">
          <span className="spinner" />
          Loading product performance…
        </div>
      )}

      {grouped &&
        (["poor", "watch", "good"] as const).map((band) => (
          <section key={band} style={{ marginBottom: "var(--space-8)" }}>
            <div className="section-header">
              <h2>
                {BAND_META[band].title}{" "}
                <span className="small muted" style={{ fontWeight: 400 }}>
                  ({grouped[band].length})
                </span>
              </h2>
            </div>
            <p className="muted small" style={{ marginTop: "-0.4rem", marginBottom: "0.75rem" }}>
              {BAND_META[band].hint}
            </p>

            {grouped[band].length === 0 ? (
              <div className="empty-state">
                <p>Nothing in this band right now.</p>
              </div>
            ) : (
              <div className="fit-list">
                {grouped[band].map((row) => {
                  const inner = (
                    <>
                      <div className="fit-row-main">
                        <span className="fit-row-name">{row.so_name}</span>
                        <span className="fit-row-product">{row.product_name}</span>
                      </div>
                      <div className="fit-row-meter">
                        <div className="score-meter">
                          <div
                            className={`score-meter-fill fill-${band}`}
                            style={{ width: `${row.sell_through_rate * 100}%` }}
                          />
                        </div>
                        <span className="fit-row-rate">{(row.sell_through_rate * 100).toFixed(0)}%</span>
                      </div>
                    </>
                  );
                  return band === "good" ? (
                    <div className="fit-row" key={`${row.so_id}-${row.sku}`}>
                      {inner}
                    </div>
                  ) : (
                    <Link
                      className="fit-row fit-row-link"
                      href={`/manager/product-fit/${row.so_id}/${row.sku}`}
                      key={`${row.so_id}-${row.sku}`}
                    >
                      {inner}
                      <span className="timeline-chevron" aria-hidden="true">
                        →
                      </span>
                    </Link>
                  );
                })}
              </div>
            )}
          </section>
        ))}
    </>
  );
}
