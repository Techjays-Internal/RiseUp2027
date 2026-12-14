// Small display helpers, kept apart from the components so they can be tested alone.

const DAY = new Intl.DateTimeFormat("en-IN", {
  weekday: "long",
  day: "numeric",
  month: "long",
  timeZone: "UTC",
});
const SHORT = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", timeZone: "UTC" });

export const longDate = (iso) => (iso ? DAY.format(new Date(`${iso}T00:00:00Z`)) : "");
export const shortDate = (iso) => (iso ? SHORT.format(new Date(`${iso}T00:00:00Z`)) : "");
const WEEKDAY = new Intl.DateTimeFormat("en-IN", { weekday: "short", timeZone: "UTC" });
// "Sun 6 Dec": a row label in a list of days.
export const dayLabel = (iso) => (iso ? `${WEEKDAY.format(new Date(`${iso}T00:00:00Z`))} ${shortDate(iso)}` : "");

export function signed(value, unit) {
  const rounded = Math.round(value * 10) / 10;
  if (rounded === 0) return "no change";
  return `${rounded > 0 ? "+" : "\u2212"}${Math.abs(rounded).toFixed(1)} ${unit}`;
}

// Where raw and corrected sit on a short scale, as percentages from the left edge.
// Temperatures use raw +/- 4 C (the guardrail allows at most 3 C); rain starts at 0 mm.
export function scalePositions(raw, corrected, kind) {
  const [lo, hi] =
    kind === "rain" ? [0, Math.max(10, raw, corrected) * 1.15] : [raw - 4, raw + 4];
  const at = (v) => Math.min(100, Math.max(0, ((v - lo) / (hi - lo)) * 100));
  return { raw: at(raw), corrected: at(corrected) };
}

export function seconds(ms) {
  if (ms < 1000) return `${ms < 10 ? ms.toFixed(1) : Math.round(ms)} ms`;
  return `${(ms / 1000).toFixed(ms < 10000 ? 1 : 0)} s`;
}

export function todayIso() {
  const now = new Date();
  const local = new Date(now.getTime() - now.getTimezoneOffset() * 60000);
  return local.toISOString().slice(0, 10);
}
