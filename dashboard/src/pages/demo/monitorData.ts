// Sensor monitor chart data (D01-T03): pure shaping of GET /api/demo/jobs/{id}/telemetry.
import type { DemoTelemetry } from "../../api/types";
import { humanize } from "../../format";
import { SENSOR_ORDER } from "../../theme";

export type Row = Record<string, string | number>;

export const secs = (t: number): string =>
  t < 1 ? `${Math.round(t * 1000)} ms` : t < 10 ? `${t.toFixed(1)} s` : `${Math.round(t)} s`;

/** Sensors present in the telemetry, in their fixed colour order. */
export function sensorsIn(t: DemoTelemetry): string[] {
  const seen = new Set(t.timeline.map((f) => f.sensor));
  const known = SENSOR_ORDER.filter((s) => seen.has(s));
  return [...known, ...[...seen].filter((s) => !known.includes(s as never)).sort()];
}

/** Findings per time bin, one column per sensor (stacked bars). */
export function findingsOverTime(t: DemoTelemetry, bins = 12): Row[] {
  if (t.timeline.length === 0) return [];
  const sensors = sensorsIn(t);
  const end = Math.max(...t.timeline.map((f) => f.t_s), 0.001);
  const width = end / bins;
  const rows: Row[] = Array.from({ length: bins }, (_, i) => {
    const row: Row = { t: secs((i + 1) * width) };
    for (const s of sensors) row[s] = 0;
    return row;
  });
  for (const f of t.timeline) {
    const i = Math.min(bins - 1, Math.floor(f.t_s / width));
    rows[i]![f.sensor] = Number(rows[i]![f.sensor] ?? 0) + 1;
  }
  return rows;
}

export function sensorSeverity(t: DemoTelemetry): Row[] {
  const order = sensorsIn(t);
  return [...t.by_sensor_severity]
    .sort((a, b) => order.indexOf(a.sensor) - order.indexOf(b.sensor))
    .map((r) => ({
      sensor: r.sensor,
      name: humanize(r.sensor),
      high: r.high,
      medium: r.medium,
      low: r.low,
      info: r.info,
    }));
}

export function activity(t: DemoTelemetry): Row[] {
  return t.activity.map((b) => ({ t: secs(b.t_s), inlet: b.inlet, outlet: b.outlet }));
}

export const LATENCY_BINS: [number, number, string][] = [
  [0, 50, "< 50 ms"],
  [50, 100, "50–100 ms"],
  [100, 250, "100–250 ms"],
  [250, 500, "250–500 ms"],
  [500, 1000, "0.5–1 s"],
  [1000, 2000, "1–2 s"],
  [2000, 5000, "2–5 s"],
  [5000, Infinity, "≥ 5 s"],
];

/** Call → alert latencies measured live on this page (ms), binned for the histogram. */
export function latencyHistogram(values: number[]): Row[] {
  if (values.length === 0) return [];
  const counts = LATENCY_BINS.map(([, , label]) => ({ bin: label, findings: 0 }));
  for (const v of values) {
    const i = LATENCY_BINS.findIndex(([lo, hi]) => v >= lo && v < hi);
    if (i >= 0) counts[i]!.findings++;
  }
  // trim empty bins at the high end so the bars stay readable
  let last = counts.length - 1;
  while (last > 0 && counts[last]!.findings === 0) last--;
  return counts.slice(0, last + 1);
}

export function tokenSteps(t: DemoTelemetry): Row[] {
  return t.token_steps.map((s) => ({
    step: s.step,
    input: s.input,
    output: s.output,
    estimated: s.estimated,
  }));
}

/** "≥ ≈ 1,234" for the D-16/D-18 estimate (a lower bound, never priced). */
export function estimateText(n: number): string {
  return `≥ ≈ ${new Intl.NumberFormat("en-US").format(n)}`;
}

/** Nearest-rank percentile (q in 0..1); null for no values. */
export function percentile(values: number[], q: number): number | null {
  if (values.length === 0) return null;
  const s = [...values].sort((a, b) => a - b);
  return s[Math.max(0, Math.ceil(q * s.length) - 1)]!;
}

/** Call → alert latency of a finding that just arrived on the stream: now − its event time.
 * Null when the clock comparison is not meaningful (negative or older than `maxMs`). */
export function liveLatency(createdAt: string | null | undefined, now: number, maxMs = 60_000) {
  if (!createdAt) return null;
  const at = Date.parse(createdAt);
  if (Number.isNaN(at)) return null;
  const ms = now - at;
  return ms >= 0 && ms <= maxMs ? ms : null;
}
