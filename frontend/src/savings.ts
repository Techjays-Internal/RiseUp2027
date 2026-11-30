import type { Medicine } from "./types";

/** Monthly totals over medicines that have a generic, using only numbers the tools returned. */
export function savings(medicines: Medicine[]) {
  const switchable = medicines.filter(
    (m) => m.generic_available && m.brand_monthly_inr != null && m.generic_monthly_inr != null,
  );
  const brand = switchable.reduce((sum, m) => sum + (m.brand_monthly_inr ?? 0), 0);
  const generic = switchable.reduce((sum, m) => sum + (m.generic_monthly_inr ?? 0), 0);
  return { brand, generic, saved: brand - generic, count: switchable.length };
}

export const rupees = (value?: number | null) =>
  value == null ? "–" : `₹${value.toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;
