import { formatInt } from "../format";

export const ESTIMATE_HINT = "estimated: calls with no reported usage; lower bound, not priced";

/** D-16/D-18 estimated tokens (contract R8), shown as "≥ ≈ N"; nothing when there are none. */
export function EstimatedTokens({
  n,
  prefix = "",
}: {
  n: number | null | undefined;
  prefix?: string;
}) {
  if (!n || n <= 0) return null;
  return (
    <span
      data-testid="estimated-tokens"
      title={ESTIMATE_HINT}
      aria-label={`${prefix}at least about ${formatInt(n)} estimated tokens (${ESTIMATE_HINT})`}
      className="whitespace-nowrap text-slate-500"
    >
      {prefix}≥ ≈ {formatInt(n)}
    </span>
  );
}
