// Cliché checks. The phrase list lives in ./lexicon.ts (phrases grouped by theme); add to it freely.
import { defineRule } from "../define.ts";
import { mediaRefs, storyOf } from "../../metrics.ts";
import { CLICHE_GROUPS, findCliches, lexiconSize } from "./lexicon.ts";

const list = (hits: ReturnType<typeof findCliches>) =>
  hits.map((h) => `"${h.phrase}"${h.count > 1 ? ` ×${h.count}` : ""}${h.better ? ` (→ ${h.better})` : ""}`).join(", ");

const groupRules = CLICHE_GROUPS.map((g) =>
  defineRule({
    id: `cliche.${g.id}`, name: g.label, category: "cliche", scope: "page", kind: "code", severity: "info",
    params: { warnAt: 2 }, // weighted hits at which it becomes a warning
    description: `Story text avoids ${g.label.toLowerCase()} (${g.entries.length} phrases in the lexicon)`,
    check: ({ page, params }) => {
      const hits = findCliches(storyOf(page!)).filter((h) => h.group === g.id);
      if (!hits.length) return null;
      const weight = hits.reduce((n, h) => n + h.count * h.weight, 0);
      // A lone weak intensifier ("really") is not worth reporting.
      if (weight < 1) return null;
      return { target: "story text", message: list(hits), severity: weight >= params.warnAt ? "warning" : "info" };
    },
  }),
);

export default [
  ...groupRules,
  defineRule({
    id: "cliche.density", name: "Cliché density", category: "cliche", scope: "page", kind: "code", severity: "warning",
    params: { maxPer100Words: 3, minWords: 40 },
    description: `Overall cliché density stays low (≤ 3 weighted hits per 100 words, across all ${lexiconSize()} lexicon phrases)`,
    check: ({ metrics, params }) =>
      metrics!.words >= params.minWords && metrics!.clichePer100Words > params.maxPer100Words
        ? { target: "story text", message: `${metrics!.clichePer100Words} clichés per 100 words (${metrics!.clicheHits} weighted hits in ${metrics!.words} words)` }
        : null,
  }),
  defineRule({
    id: "cliche.titles", name: "Fresh titles", category: "cliche", scope: "media", kind: "code", severity: "info",
    description: "Photo/video titles avoid stock phrases (\"Golden hour magic\", \"Happily ever after\")",
    check: ({ media }) => {
      const hits = findCliches(media!.item.title ?? "").filter((h) => h.weight >= 1);
      return hits.length ? { message: `title uses ${list(hits)}` } : null;
    },
  }),
  defineRule({
    id: "cliche.site-repeat", name: "No repeated clichés", category: "cliche", scope: "site", kind: "code", severity: "warning",
    params: { minPages: 3 },
    description: "The same stock phrase isn't repeated on 3+ pages (it makes every project sound the same)",
    check: ({ snap, params }) => {
      const pagesBy = new Map<string, string[]>();
      for (const p of snap.pages) {
        const text = [storyOf(p), ...mediaRefs(p).map((r) => r.item.title ?? "")].join(". ");
        for (const h of findCliches(text)) if (h.weight >= 1) pagesBy.set(h.phrase, [...(pagesBy.get(h.phrase) ?? []), p.slug]);
      }
      return [...pagesBy].filter(([, ps]) => ps.length >= params.minPages).map(([phrase, ps]) => ({ target: `"${phrase}"`, message: `appears on ${ps.length} pages: ${ps.join(", ")}` }));
    },
  }),
  defineRule({
    id: "cliche.about", name: "Fresh hero & about", category: "cliche", scope: "site", kind: "code", severity: "warning",
    description: "The hero, tagline and about text (the first thing a client reads) avoid stock phrases",
    check: ({ snap }) => {
      const p = snap.profile ?? {};
      return (["heroTitle", "heroSubtitle", "tagline", "aboutText"] as const).flatMap((k) => {
        const hits = findCliches(String(p[k] ?? "")).filter((h) => h.weight >= 1);
        return hits.length ? [{ target: k, message: list(hits) }] : [];
      });
    },
  }),
];
