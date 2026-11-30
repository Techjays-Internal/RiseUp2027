"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { coverageApi, TrainingProgram } from "../../../lib/api";
import { useAuth } from "../../../lib/auth";

const PRODUCTS = ["SKU001", "SKU002", "SKU003", "SKU004", "SKU005", "SKU006"];

export default function TrainingProgramsPage() {
  const router = useRouter();
  const { identity } = useAuth();
  const [programs, setPrograms] = useState<TrainingProgram[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [creating, setCreating] = useState(false);

  const [title, setTitle] = useState("");
  const [targetSkus, setTargetSkus] = useState<string[]>([PRODUCTS[0]]);
  const [docs, setDocs] = useState("");
  const [deliveryMode, setDeliveryMode] = useState("reading");

  function toggleSku(sku: string) {
    setTargetSkus((prev) => (prev.includes(sku) ? prev.filter((s) => s !== sku) : [...prev, sku]));
  }

  function load() {
    if (!identity) return;
    coverageApi
      .listTrainingPrograms(identity.userId)
      .then(setPrograms)
      .catch((err) => setError(String(err)));
  }

  useEffect(() => {
    if (!identity) {
      router.replace("/");
      return;
    }
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [identity, router]);

  if (!identity) return null;

  async function createProgram() {
    if (!identity || !title.trim()) return;
    setCreating(true);
    try {
      await coverageApi.createTrainingProgram(
        {
          title: title.trim(),
          target_skus: targetSkus,
          source_documents: docs
            .split("\n")
            .map((d) => d.trim())
            .filter(Boolean),
          delivery_mode: deliveryMode,
        },
        identity.userId
      );
      setTitle("");
      setDocs("");
      setTargetSkus([PRODUCTS[0]]);
      setShowForm(false);
      load();
    } catch (err) {
      setError(String(err));
    } finally {
      setCreating(false);
    }
  }

  return (
    <>
      <header className="page-header">
        <span className="eyebrow">Manager workspace</span>
        <h1>Training Programs</h1>
        <p className="subtitle">
          Design a curriculum from your own documents, pick how it's delivered, and assign it to
          Sales Officers.
        </p>
      </header>

      {error && <p className="error">{error}</p>}

      <div className="actions" style={{ marginBottom: "var(--space-6)" }}>
        <button className="primary-button" onClick={() => setShowForm((v) => !v)}>
          {showForm ? "Cancel" : "+ New training program"}
        </button>
      </div>

      {showForm && (
        <section className="card" style={{ marginBottom: "var(--space-6)" }}>
          <h2>New program</h2>
          <div className="form-field">
            <label htmlFor="title">Title</label>
            <input id="title" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. Detergent Mastery" />
          </div>
          <div className="form-field">
            <label>Target products (one or more)</label>
            <div className="chip-select">
              {PRODUCTS.map((p) => (
                <button
                  type="button"
                  key={p}
                  className={`chip-toggle ${targetSkus.includes(p) ? "chip-toggle-on" : ""}`}
                  onClick={() => toggleSku(p)}
                >
                  {p}
                </button>
              ))}
            </div>
          </div>
          <div className="form-field">
            <label htmlFor="mode">Delivery mode</label>
            <select id="mode" value={deliveryMode} onChange={(e) => setDeliveryMode(e.target.value)}>
              <option value="reading">Reading</option>
              <option value="quiz">Quiz</option>
              <option value="interactive">Interactive</option>
            </select>
          </div>
          <div className="form-field">
            <label htmlFor="docs">Source documents (one per line)</label>
            <textarea
              id="docs"
              rows={3}
              value={docs}
              onChange={(e) => setDocs(e.target.value)}
              placeholder={"Detergent FAQ v2\nScheme terms Q4"}
            />
          </div>
          <button
            className="primary-button"
            disabled={creating || !title.trim() || targetSkus.length === 0}
            onClick={createProgram}
          >
            {creating ? "Generating curriculum…" : "Create program"}
          </button>
        </section>
      )}

      {!programs && !error && (
        <div className="loading-state">
          <span className="spinner" />
          Loading programs…
        </div>
      )}

      {programs && programs.length === 0 && (
        <div className="empty-state">
          <p>No training programs yet — create one above.</p>
        </div>
      )}

      {programs && programs.length > 0 && (
        <div className="report-list">
          {programs.map((p) => (
            <Link key={p.program_id} href={`/manager/training/${p.program_id}`} className="report-row">
              <div className="report-row-top">
                <span className="report-row-title">{p.title}</span>
                <span className="badge badge-neutral">{p.delivery_mode}</span>
              </div>
              <p className="report-row-meta">
                {p.target_skus.length > 0 ? p.target_skus.join(", ") : "general"} · {p.modules.length}{" "}
                modules · {p.assignments.length} assigned
              </p>
            </Link>
          ))}
        </div>
      )}
    </>
  );
}
