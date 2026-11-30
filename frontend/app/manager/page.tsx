"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { coverageApi, AbsenceEventSummary, DemoUsers } from "../../lib/api";
import { useAuth } from "../../lib/auth";

export default function ManagerDashboard() {
  const router = useRouter();
  const { identity } = useAuth();
  const [events, setEvents] = useState<AbsenceEventSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [users, setUsers] = useState<DemoUsers | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [newSo, setNewSo] = useState("");
  const [reason, setReason] = useState("unplanned_absence");
  const [busy, setBusy] = useState(false);

  function loadEvents() {
    if (!identity) return;
    coverageApi.managerEvents(identity.userId).then(setEvents).catch((err) => setError(String(err)));
  }

  useEffect(() => {
    if (!identity) {
      router.replace("/");
      return;
    }
    loadEvents();
    coverageApi.demoUsers(identity.userId).then((u) => {
      setUsers(u);
      const firstActive = u.sales_officers.find((s) => s.status === "active");
      setNewSo(firstActive?.so_id ?? u.sales_officers[0]?.so_id ?? "");
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [identity, router]);

  if (!identity) return null;

  async function raiseEvent() {
    if (!identity || !newSo) return;
    setBusy(true);
    setError(null);
    try {
      await coverageApi.createEvent({ so_id: newSo, reason }, identity.userId);
      setShowForm(false);
      loadEvents();
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  }

  const openCount = events?.filter((e) => e.status === "open").length ?? 0;
  const resolvedCount = events?.filter((e) => e.status !== "open").length ?? 0;

  return (
    <>
      <header className="page-header">
        <span className="eyebrow">Manager workspace</span>
        <h1>Events</h1>
        <p className="subtitle">
          Absence events across your territories, with AI coverage recommendations ready for
          review.
        </p>
      </header>

      {error && <p className="error">{error}</p>}

      <div className="actions" style={{ marginBottom: "var(--space-5)" }}>
        <button className="primary-button" onClick={() => setShowForm((v) => !v)}>
          {showForm ? "Cancel" : "+ Raise coverage event"}
        </button>
      </div>

      {showForm && users && (
        <section className="card" style={{ marginBottom: "var(--space-6)" }}>
          <h2>New coverage event</h2>
          <p className="muted small" style={{ marginTop: "-0.3rem", marginBottom: "var(--space-4)" }}>
            Raise a sudden absence for any SO — the Coverage Agent will recommend a replacement.
          </p>
          <div className="form-field">
            <label htmlFor="so">Sales Officer</label>
            <select id="so" value={newSo} onChange={(e) => setNewSo(e.target.value)}>
              {users.sales_officers.map((s) => (
                <option key={s.so_id} value={s.so_id}>
                  {s.name} ({s.status})
                </option>
              ))}
            </select>
          </div>
          <div className="form-field">
            <label htmlFor="reason">Reason</label>
            <select id="reason" value={reason} onChange={(e) => setReason(e.target.value)}>
              <option value="unplanned_absence">Unplanned absence</option>
              <option value="sudden_illness">Sudden illness</option>
              <option value="emergency_leave">Emergency leave</option>
              <option value="resignation">Resignation</option>
            </select>
          </div>
          <button className="primary-button" disabled={busy || !newSo} onClick={raiseEvent}>
            {busy ? "Raising…" : "Raise event"}
          </button>
        </section>
      )}

      {!events && !error && (
        <div className="loading-state">
          <span className="spinner" />
          Loading events…
        </div>
      )}

      {events && (
        <div className="stat-strip">
          <div className="stat">
            <span className="stat-value">{events.length}</span>
            <span className="stat-label">Total events</span>
          </div>
          <div className="stat">
            <span className="stat-value">{openCount}</span>
            <span className="stat-label">Needs review</span>
          </div>
          <div className="stat">
            <span className="stat-value">{resolvedCount}</span>
            <span className="stat-label">Resolved</span>
          </div>
        </div>
      )}

      {events && events.length === 0 && (
        <div className="empty-state">
          <p>No absence events right now. New events will appear here as they come in.</p>
        </div>
      )}

      {events && events.length > 0 && (
        <div className="report-list">
          {events.map((e) => (
            <Link key={e.event_id} href={`/manager/${e.event_id}`} className="report-row">
              <div className="report-row-top">
                <span className="report-row-title">
                  {e.territory_name} — {e.so_name}
                </span>
                <span className={`badge badge-${e.status === "open" ? "alert" : "active"}`}>
                  {e.status}
                </span>
              </div>
              <p className="report-row-meta">
                {e.event_id} · {e.reason} since {e.start_date}
              </p>
            </Link>
          ))}
        </div>
      )}
    </>
  );
}
