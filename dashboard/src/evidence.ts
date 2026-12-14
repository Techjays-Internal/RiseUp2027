// Evidence offsets come from the Python server, so they index Unicode code points
// (Python str indices), not UTF-16 code units. Slice by code point to stay exact.
import type { Evidence, Payload, Reading } from "./api/types";

export interface Segment {
  text: string;
  highlight: boolean;
  /** Code-point offsets of this segment in the original text. */
  start: number;
  end: number;
}

export interface Range {
  start: number;
  end: number;
}

/** Split `text` into plain and highlighted segments. Ranges are clamped and merged. */
export function highlightSegments(text: string, ranges: readonly Range[]): Segment[] {
  const chars = Array.from(text);
  const n = chars.length;
  const clean = ranges
    .map((r) => ({
      start: Math.max(0, Math.min(n, r.start)),
      end: Math.max(0, Math.min(n, r.end)),
    }))
    .filter((r) => r.end > r.start)
    .sort((a, b) => a.start - b.start);
  const merged: Range[] = [];
  for (const r of clean) {
    const last = merged[merged.length - 1];
    if (last && r.start <= last.end) last.end = Math.max(last.end, r.end);
    else merged.push({ ...r });
  }
  const out: Segment[] = [];
  let pos = 0;
  for (const r of merged) {
    if (r.start > pos)
      out.push({
        text: chars.slice(pos, r.start).join(""),
        highlight: false,
        start: pos,
        end: r.start,
      });
    out.push({
      text: chars.slice(r.start, r.end).join(""),
      highlight: true,
      start: r.start,
      end: r.end,
    });
    pos = r.end;
  }
  if (pos < n || out.length === 0)
    out.push({ text: chars.slice(pos).join(""), highlight: false, start: pos, end: n });
  return out;
}

export type PayloadField = "input" | "output";

/** Evidence `field` names map to payload `<field>_redacted`. Unknown fields map to null. */
export function payloadField(evidence: Evidence): PayloadField | null {
  const f = evidence.field.replace(/_redacted$/, "");
  return f === "input" || f === "output" ? f : null;
}

export function evidenceRanges(readings: readonly Reading[], field: PayloadField): Range[] {
  const out: Range[] = [];
  for (const r of readings) {
    if (r.evidence && payloadField(r.evidence) === field)
      out.push({ start: r.evidence.start, end: r.evidence.end });
  }
  return out;
}

export function payloadText(payload: Payload, field: PayloadField): string | null {
  return (field === "input" ? payload.input_redacted : payload.output_redacted) ?? null;
}
