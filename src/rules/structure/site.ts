import { defineRule } from "../define.ts";
import { mediaRefs, storyOf } from "../../metrics.ts";

const slugOf = (route?: string) => (route ?? "").replace(/^\//, "");

export default [
  defineRule({
    id: "structure.empty-page", name: "No empty pages", category: "structure", scope: "site", kind: "code", severity: "error",
    description: "Every page visible in the navigation has content",
    check: ({ snap }) =>
      snap.sections
        .filter((s) => !s.hidden && !s.isNotLink && slugOf(s.route))
        .filter((s) => {
          const p = snap.pages.find((x) => x.slug === slugOf(s.route));
          return !p || (mediaRefs(p).length === 0 && !storyOf(p).trim());
        })
        .map((s) => ({ target: `section "${s.label ?? slugOf(s.route)}"`, message: "visible in navigation but has no content", slug: slugOf(s.route) })),
  }),
  defineRule({
    id: "structure.orphan-page", name: "No orphan pages", category: "structure", scope: "site", kind: "code", severity: "warning",
    description: "All content belongs to a navigation section (otherwise visitors can't reach it)",
    check: ({ snap }) =>
      snap.pages
        .filter((p) => !snap.sections.some((s) => slugOf(s.route) === p.slug))
        .map((p) => ({ target: "page", message: "content exists but no navigation section points to it", slug: p.slug })),
  }),
  defineRule({
    id: "structure.meta-tags", name: "Tags", category: "structure", scope: "page", kind: "code", severity: "warning",
    description: "Every project page has tags (used for filtering and search)",
    check: ({ page }) => (!page!.tags?.length ? { target: "page", message: "no tags" } : null),
  }),
  defineRule({
    id: "structure.meta-location", name: "Filmed-at", category: "structure", scope: "page", kind: "code", severity: "warning",
    description: "Every project page says where/when it was shot",
    check: ({ page }) => (!page!.filmedAt?.trim() ? { target: "page", message: "no filmed-at location/date" } : null),
  }),
  defineRule({
    id: "structure.stale-page", name: "Page freshness", category: "structure", scope: "page", kind: "code", severity: "info",
    params: { days: 540 },
    description: "Project pages have been touched in the last ~18 months",
    check: ({ metrics, params }) =>
      metrics!.daysSinceUpdate !== null && metrics!.daysSinceUpdate > params.days
        ? { target: "page", message: `not updated for ${Math.round(metrics!.daysSinceUpdate / 30)} months` }
        : null,
  }),
  defineRule({
    id: "structure.stale-portfolio", name: "Portfolio freshness", category: "structure", scope: "site", kind: "code", severity: "warning",
    params: { days: 180 },
    description: "Something new was added in the last 6 months (clients look for recent work)",
    check: ({ snap, params }) => {
      const asOf = snap.asOf ? Date.parse(snap.asOf) : Date.now();
      const newest = Math.max(...snap.pages.map((p) => Date.parse(p.updatedAt ?? p.createdAt ?? "")).filter(Number.isFinite));
      if (!Number.isFinite(newest)) return null;
      const days = Math.floor((asOf - newest) / 86400000);
      return days > params.days ? { target: "portfolio", message: `newest change was ${Math.round(days / 30)} months ago` } : null;
    },
  }),
  defineRule({
    id: "structure.section-balance", name: "Section balance", category: "structure", scope: "site", kind: "code", severity: "info",
    params: { maxRatio: 5 },
    description: "Sections are roughly balanced (one with 20 projects and another with 1 looks unfinished)",
    check: ({ snap, params }) => {
      const counts = new Map<string, number>();
      for (const s of snap.sections) if (!s.hidden && s.sectionName) counts.set(s.sectionName, (counts.get(s.sectionName) ?? 0) + 1);
      if (counts.size < 2) return null;
      const sorted = [...counts].sort((a, b) => b[1] - a[1]);
      const [big, small] = [sorted[0], sorted[sorted.length - 1]];
      return big[1] / small[1] > params.maxRatio ? { target: "sections", message: `"${big[0]}" has ${big[1]} projects but "${small[0]}" has ${small[1]}` } : null;
    },
  }),
  defineRule({
    id: "structure.slug", name: "Readable URL", category: "accessibility", scope: "page", kind: "code", severity: "info",
    description: "Page URLs are readable words (/goa-wedding), not ids (/page-17, /untitled)",
    check: ({ page }) =>
      /^(page|untitled|new|test|copy|project|section)?-?\d*$/i.test(page!.slug) || /[A-Z_ ]|[0-9a-f]{12,}/.test(page!.slug)
        ? { target: "url", message: `URL "/${page!.slug}" is not descriptive` }
        : null,
  }),
];
