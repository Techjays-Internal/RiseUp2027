import type { Category } from "./types";

const inrFmt = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 });
const numFmt = new Intl.NumberFormat("en-IN");

export const inr = (n: number) => inrFmt.format(Math.round(n));
export const num = (n: number) => numFmt.format(n);
export const secs = (ms: number) => `${(ms / 1000).toFixed(1)}s`;

export const CATEGORY: Record<Category, { label: string; action: string; tone: string }> = {
  MATCHED: { label: "Matched", action: "Claim", tone: "green" },
  TYPO_MATCH: { label: "Typo match", action: "Claim · fix the books entry", tone: "teal" },
  VALUE_MISMATCH: { label: "Value mismatch", action: "Claim the lower amount · chase supplier", tone: "amber" },
  FILED_LATE: { label: "Filed late", action: "Claim next month", tone: "blue" },
  NOT_FILED: { label: "Not filed", action: "Hold · chase supplier", tone: "red" },
  DUPLICATE_IN_BOOKS: { label: "Duplicate", action: "Delete the extra entry", tone: "gray" },
  MISSING_IN_BOOKS: { label: "Missing in books", action: "Collect the bill from client", tone: "purple" },
};

export function tryParse(s: unknown): any {
  if (typeof s !== "string") return s;
  try {
    return JSON.parse(s);
  } catch {
    return s;
  }
}
