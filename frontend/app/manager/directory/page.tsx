"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { coverageApi, SoProfile } from "../../../lib/api";
import { useAuth } from "../../../lib/auth";

function initials(name: string): string {
  const parts = name.trim().split(/\s+/);
  const first = parts[0]?.[0] ?? "";
  const last = parts.length > 1 ? parts[parts.length - 1][0] : "";
  return (first + last).toUpperCase();
}

type DirectoryRow = {
  so_id: string;
  name: string;
  status: string;
  home_region_code: string | null;
  certified_products: string[] | null;
  current_load: number | null;
};

export default function SoDirectoryPage() {
  const router = useRouter();
  const { identity } = useAuth();
  const [rows, setRows] = useState<DirectoryRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!identity) {
      router.replace("/");
      return;
    }
    let cancelled = false;

    coverageApi
      .demoUsers(identity.userId)
      .then(async (users) => {
        const base: DirectoryRow[] = users.sales_officers.map((so) => ({
          so_id: so.so_id,
          name: so.name,
          status: so.status,
          home_region_code: null,
          certified_products: null,
          current_load: null,
        }));
        if (cancelled) return;
        setRows(base);

        // Fetch profiles one at a time (rather than in parallel) so each row
        // fills in progressively and the single-connection dev backend isn't
        // hit with concurrent requests.
        for (let i = 0; i < users.sales_officers.length; i++) {
          if (cancelled) return;
          const so = users.sales_officers[i];
          try {
            const p: SoProfile = await coverageApi.soProfile(so.so_id, identity.userId);
            if (cancelled) return;
            setRows((prev) =>
              prev
                ? prev.map((row) =>
                    row.so_id === so.so_id
                      ? {
                          ...row,
                          home_region_code: p.home_region_code,
                          certified_products: p.certified_products,
                          current_load: p.current_load,
                        }
                      : row
                  )
                : prev
            );
          } catch {
            // leave this row as-is; the table still shows name/status.
          }
        }
      })
      .catch((err) => setError(String(err)));

    return () => {
      cancelled = true;
    };
  }, [identity, router]);

  if (!identity) return null;

  return (
    <>
      <header className="page-header">
        <span className="eyebrow">Manager workspace</span>
        <h1>SO Directory</h1>
        <p className="subtitle">
          Every Sales Officer across your territories. Open a profile to see their full
          performance, evaluations, and areas to improve.
        </p>
      </header>

      {error && <p className="error">{error}</p>}

      {!rows && !error && (
        <div className="loading-state">
          <span className="spinner" />
          Loading directory…
        </div>
      )}

      {rows && rows.length === 0 && (
        <div className="empty-state">
          <p>No Sales Officers found.</p>
        </div>
      )}

      {rows && rows.length > 0 && (
        <div className="so-rows">
          {rows.map((row) => (
            <Link key={row.so_id} href={`/so/${row.so_id}`} className="so-row-card">
              <span className="avatar avatar-lg" aria-hidden="true">
                {initials(row.name)}
              </span>

              <div className="so-row-identity">
                <span className="so-row-name">{row.name}</span>
                <div className="so-row-meta">
                  <span className={`badge badge-${row.status}`}>{row.status}</span>
                  <span className="muted small">{row.home_region_code ?? "—"} region</span>
                </div>
              </div>

              <div className="so-row-products">
                <span className="so-row-label">Certified products</span>
                <div className="chip-row">
                  {row.certified_products === null ? (
                    <span className="muted small">loading…</span>
                  ) : row.certified_products.length > 0 ? (
                    row.certified_products.map((p) => (
                      <span className="chip" key={p}>
                        {p}
                      </span>
                    ))
                  ) : (
                    <span className="muted small">none</span>
                  )}
                </div>
              </div>

              <div className="so-row-stat">
                <span className="so-row-stat-value">{row.current_load ?? "—"}</span>
                <span className="so-row-label">Load</span>
              </div>

              <span className="timeline-chevron" aria-hidden="true">
                →
              </span>
            </Link>
          ))}
        </div>
      )}
    </>
  );
}
