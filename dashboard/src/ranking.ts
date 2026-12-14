import type { FindingSummary, FindingsQuery } from "./api/types";
import { SEVERITY_WEIGHT } from "./format";

/**
 * Client-side approximation of the server ranking (severity × confidence, then newest), used
 * only to place a live `finding.new` event in the list until the next fetch.
 */
export function rankScore(f: FindingSummary): number {
  return SEVERITY_WEIGHT[f.severity] * f.confidence;
}

export function insertRanked(items: FindingSummary[], f: FindingSummary): FindingSummary[] {
  const score = rankScore(f);
  const created = f.created_at ?? "";
  const idx = items.findIndex((other) => {
    const s = rankScore(other);
    return s < score || (s === score && (other.created_at ?? "") < created);
  });
  const next = [...items];
  next.splice(idx === -1 ? items.length : idx, 0, f);
  return next;
}

/** Whether a finding passes the list's current filters (for live inserts). */
export function matchesQuery(f: FindingSummary, q: FindingsQuery): boolean {
  if (q.state && f.state !== q.state) return false;
  if (q.sensor && f.sensor !== q.sensor) return false;
  if (q.severity && f.severity !== q.severity) return false;
  if (q.session && f.session_id !== q.session) return false;
  if (q.q) {
    const hay = [f.title, f.label, f.sensor, f.endpoint_name, f.session_id, f.text?.what]
      .filter(Boolean)
      .join(" ")
      .toLowerCase();
    if (!hay.includes(q.q.toLowerCase())) return false;
  }
  return true;
}
