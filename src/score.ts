/** One proven test: does it pass with all bugs off, and which planted bugs make it fail? */
export type Scored = { clean: boolean; bugs: number[] };
type Case = { expected_found: boolean; expected_ids?: number[]; expected_bug: { seeded_id: number } | null };

export function scoreCase(c: Case, scored: Scored[], strayUrls: string[], outcome: string) {
  const wanted = c.expected_found ? (c.expected_ids ?? [c.expected_bug!.seeded_id]) : [];
  const found = [...new Set(scored.flatMap((s) => s.bugs))].sort((a, b) => a - b);
  const falseAlarms = scored.filter((s) => !s.clean || s.bugs.length === 0).length;
  const missing = wanted.filter((id) => !found.includes(id));
  const why = [
    outcome === "success" ? "" : `hunt did not finish (${outcome})`,
    missing.length ? `missed ${missing.join(",")}` : "",
    falseAlarms ? `${falseAlarms} false alarm(s)` : "",
    strayUrls.length ? "opened pages outside the front page" : "",
  ].filter(Boolean).join("; ");
  const ok = wanted.length ? `found ${found.join(",")}` : "nothing proven, as expected";
  return { pass: !why, why: why || ok, found, falseAlarms, proven: scored.length };
}

/** Week 1 target (docs/TARGET.md lines 4 and 6): at least this many of the planted bugs found. */
export const MIN_RECALL = 4;
type GateInput = { found: number; expected: number; wrongTests: number; unfinished: string[] };

/** Why the score fails the gate; empty when it passes. */
export function gate({ found, expected, wrongTests, unfinished }: GateInput): string[] {
  return [
    found < Math.min(MIN_RECALL, expected) ? `recall ${found} of ${expected}, needs at least ${MIN_RECALL}` : "",
    wrongTests ? `${wrongTests} wrong proven test(s), needs 0` : "",
    unfinished.length ? `hunts not finished: ${unfinished.join(", ")}` : "",
  ].filter(Boolean);
}
