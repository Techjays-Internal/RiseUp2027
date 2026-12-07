// D01 dark observability theme: chart and severity colours (dataviz method). The categorical
// slots are the dataviz reference palette's dark steps, validated on the card surface
// (scripts/validate_palette.js, --mode dark --surface #0f1830: all adjacent checks pass).
// Severity colours are a status set (red / amber / blue + neutral info) that always ships
// with a text label, never colour alone. Text in charts uses the text tokens, not series colours.
import type { Severity } from "./api/types";

export const SURFACE = "#0f1830";
export const PAGE = "#070d1a";
export const TEXT = "#eef2f8";
export const TEXT_2 = "#a0adc6";
export const GRID = "#26355a";
export const ACCENT = "#818cf8";

/** Categorical slots in fixed order (never cycled). */
export const SERIES = [
  "#338ced",
  "#e76624",
  "#00a888",
  "#d28e05",
  "#e24d8b",
  "#0aac23",
  "#9887ef",
] as const;

/** Each sensor keeps its own slot, whatever is on screen (colour follows the entity). */
export const SENSOR_ORDER = [
  "prompt_injection",
  "secret_leak",
  "destructive_command",
  "test_tampering",
  "self_admitted_error",
  "loop_detector",
  "token_counter",
] as const;

export function sensorColor(sensor: string): string {
  const i = SENSOR_ORDER.indexOf(sensor as (typeof SENSOR_ORDER)[number]);
  return i >= 0 ? SERIES[i]! : TEXT_2;
}

export const SEVERITY_ORDER: Severity[] = ["high", "medium", "low", "info"];

export const SEVERITY_COLOR: Record<Severity, string> = {
  high: "#eb4d4f",
  medium: "#d28e05",
  low: "#338ced",
  info: "#8a98b4",
};

/** Inlet (data in) vs outlet (action out): slots 1 and 2. */
export const POSITION_COLOR = { inlet: SERIES[0], outlet: SERIES[1] } as const;

export const AXIS_TICK = { fill: TEXT_2, fontSize: 12 } as const;
export const TOOLTIP_STYLE = {
  contentStyle: {
    background: "#17223d",
    border: `1px solid ${GRID}`,
    borderRadius: 8,
    color: TEXT,
    fontSize: 12,
  },
  labelStyle: { color: TEXT },
  itemStyle: { color: TEXT },
} as const;

/** WCAG relative luminance contrast ratio between two #rrggbb colours. */
export function contrastRatio(a: string, b: string): number {
  const lum = (hex: string) => {
    const [r, g, bl] = [1, 3, 5].map((i) => {
      const c = parseInt(hex.slice(i, i + 2), 16) / 255;
      return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r! + 0.7152 * g! + 0.0722 * bl!;
  };
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x);
  return (hi! + 0.05) / (lo! + 0.05);
}
