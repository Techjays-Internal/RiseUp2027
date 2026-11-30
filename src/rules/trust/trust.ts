import { defineRule } from "../define.ts";
import { mediaRefs, storyOf } from "../../metrics.ts";
import { wordsOf } from "../../text.ts";

export default [
  defineRule({
    id: "trust.brand-logo", name: "Client logo", category: "trust", scope: "page", kind: "code", severity: "warning",
    description: "Every client/brand on a page has a logo",
    check: ({ page }) => (page!.brands ?? []).filter((b) => !b.logoUrl?.trim()).map((b) => ({ target: `brand "${b.name}"`, message: "brand has no logo" })),
  }),
  defineRule({
    id: "trust.social-proof", name: "Testimonials", category: "trust", scope: "site", kind: "code", severity: "warning",
    params: { minPct: 25 },
    description: "Enough project pages carry a client review/testimonial (≥ 25% of pages with clients)",
    check: ({ snap, params }) => {
      const withBrands = snap.pages.filter((p) => p.brands?.length);
      if (!withBrands.length) return { target: "portfolio", message: "no project names a client; nothing for a new client to trust" };
      const reviewed = withBrands.filter((p) => p.brands!.some((b) => b.review?.trim())).length;
      const pct = Math.round((100 * reviewed) / withBrands.length);
      return pct < params.minPct ? { target: "portfolio", message: `only ${reviewed}/${withBrands.length} client projects have a testimonial (${pct}%)` } : null;
    },
  }),
  defineRule({
    id: "trust.client-variety", name: "Client variety", category: "trust", scope: "site", kind: "code", severity: "info",
    params: { maxSharePct: 50, minPages: 4 },
    description: "One client doesn't dominate the portfolio",
    check: ({ snap, params }) => {
      const pagesBy = new Map<string, number>();
      for (const p of snap.pages) for (const n of new Set((p.brands ?? []).map((b) => b.name.trim().toLowerCase()))) pagesBy.set(n, (pagesBy.get(n) ?? 0) + 1);
      if (snap.pages.length < params.minPages) return null;
      const top = [...pagesBy].sort((a, b) => b[1] - a[1])[0];
      return top && (100 * top[1]) / snap.pages.length > params.maxSharePct
        ? { target: `client "${top[0]}"`, message: `appears on ${top[1]} of ${snap.pages.length} pages` }
        : null;
    },
  }),
  defineRule({
    id: "trust.about", name: "About & hero", category: "trust", scope: "site", kind: "code", severity: "warning",
    params: { minAboutWords: 40 },
    description: "The site has a hero title and an about text of at least 40 words",
    check: ({ snap, params }) => {
      const p = snap.profile ?? {};
      const out = [];
      if (!String(p.heroTitle ?? "").trim()) out.push({ target: "hero", message: "no hero title" });
      const n = wordsOf(String(p.aboutText ?? "")).length;
      if (n < params.minAboutWords) out.push({ target: "about", message: n ? `about text is only ${n} words` : "no about text" });
      return out;
    },
  }),
  defineRule({
    id: "trust.socials", name: "Contact & socials", category: "trust", scope: "site", kind: "code", severity: "warning",
    description: "Visitors can find at least one social/contact link",
    check: ({ snap }) => {
      const p = snap.profile ?? {};
      const n = (Array.isArray(p.socials) ? p.socials.length : 0) + Object.keys(p.socialHandles ?? {}).length;
      return n ? null : { target: "profile", message: "no social or contact links" };
    },
  }),
  defineRule({
    id: "trust.results", name: "Results mentioned", category: "trust", scope: "page", kind: "code", severity: "info",
    params: { minWords: 40 },
    description: "Client projects mention an outcome (a number, an award, where it ran, how the client used it)",
    check: ({ page, metrics, params }) => {
      if (!page!.brands?.length || metrics!.words < params.minWords) return null;
      const s = storyOf(page!);
      return /\d|award|featured|views|sold|launched|aired|campaign|screened|published|reached/i.test(s)
        ? null
        : { target: "story text", message: "client project with no outcome mentioned (views, launch, award, how it was used)" };
    },
  }),
  defineRule({
    id: "trust.cover-titled", name: "Cover photo", category: "trust", scope: "page", kind: "code", severity: "info",
    description: "The first visual on a page (the project card thumbnail) is a titled photo, not a video or an embed",
    check: ({ page }) => {
      const first = mediaRefs(page!)[0];
      if (!first) return null;
      if (first.kind !== "image") return { target: first.label, message: "page opens with a video/embed; the project card has no photo thumbnail" };
      return null;
    },
  }),
];
