// npm run test:rules: offline, no LLM. Runs the rule engine directly on every golden case and checks
// the planted mistakes produce exactly the expected error/warning findings. If this fails, the bug is in
// a rule or a mutation; if this passes but `npm run evals` fails, the bug is in the agent's behaviour.
import { readFileSync } from "node:fs";
import { findPage, visiblePages } from "../src/data.ts";
import { checkNetwork, checkPage, checkSite } from "../src/rules/engine.ts";
import { loadSnapshot } from "../src/data.ts";
import { applyMutation, type Mutation } from "./mutations.ts";

interface Case { id: string; scope: "page" | "site"; mutate: Mutation[]; expect: { ruleId: string; page?: number; slug?: string }[] }
const base = loadSnapshot(process.argv[2] ?? "evals/fixtures/base.json");
const { cases }: { cases: Case[] } = JSON.parse(readFileSync("evals/golden.json", "utf8"));

let failed = 0;
for (const c of cases) {
  const snap = structuredClone(base);
  for (const m of c.mutate) applyMutation(snap, m);
  const pages = c.scope === "page" ? [findPage(snap, snap.pages[c.mutate[0]?.page ?? 0].slug)!] : visiblePages(snap);
  const found = [...(c.scope === "site" ? checkSite(snap) : checkSite(snap).filter(() => false)), ...pages.flatMap((p) => [...checkPage(snap, p), ...checkNetwork(snap, p)])]
    .filter((f) => f.severity !== "info");
  // Page-scoped runs still see site findings via list_pages; include them for the precision check.
  if (c.scope === "page") found.push(...checkSite(snap).filter((f) => f.severity !== "info"));
  const expected = c.expect.map((e) => ({ ruleId: e.ruleId, slug: e.slug ?? snap.pages[e.page ?? 0].slug }));
  const missed = expected.filter((e) => !found.some((f) => f.ruleId === e.ruleId && f.slug === e.slug));
  const extra = found.filter((f) => !expected.some((e) => e.ruleId === f.ruleId && e.slug === f.slug));
  const ok = !missed.length && !extra.length;
  if (!ok) failed++;
  console.log(`${ok ? "✓" : "✗"} ${c.id.padEnd(22)}${missed.length ? ` missed: ${missed.map((m) => `${m.ruleId}@${m.slug}`).join(", ")}` : ""}${extra.length ? ` extra: ${extra.map((f) => `${f.ruleId}@${f.slug} (${f.message})`).join("; ")}` : ""}`);
}
console.log(`\n${cases.length - failed}/${cases.length} cases produce exactly the expected findings`);
process.exitCode = failed ? 1 : 0;
