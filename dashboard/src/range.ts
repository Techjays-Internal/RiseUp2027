import type { TokensQuery } from "./api/types";

export const DATE = /^\d{4}-\d{2}-\d{2}$/;

/** Inclusive date range → the API's [since, until) instants (UTC days). */
export function rangeQuery(from: string, to: string): Pick<TokensQuery, "since" | "until"> {
  const out: Pick<TokensQuery, "since" | "until"> = {};
  if (DATE.test(from)) out.since = `${from}T00:00:00Z`;
  if (DATE.test(to)) {
    const end = new Date(`${to}T00:00:00Z`);
    end.setUTCDate(end.getUTCDate() + 1);
    out.until = end.toISOString().replace(".000Z", "Z");
  }
  return out;
}
