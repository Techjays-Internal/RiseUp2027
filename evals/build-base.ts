// Builds evals/fixtures/base.json: a CLEAN copy of a few pages where no code rule raises an error or
// warning, with pre-recorded "good" network measurements so evals run offline and deterministically.
// Each golden case then plants known mistakes into this base (see evals/mutations.ts).
//
//   npm run evals:base                               # from the synthetic stand-in
//   npm run evals:base -- --from data/snapshot.json  # from your real portfolio (preferred)
import { writeFileSync } from "node:fs";
import { loadSnapshot, sectionFor, slugOfRoute, visiblePages } from "../src/data.ts";
import { mediaRefs } from "../src/metrics.ts";
import { checkNetwork, checkPage, checkSite } from "../src/rules/engine.ts";
import type { Finding, Page, Snapshot } from "../src/types.ts";

const arg = (n: string, d: string) => {
  const i = process.argv.indexOf(`--${n}`);
  return i > -1 ? process.argv[i + 1] : d;
};
const from = arg("from", "evals/fixtures/synthetic.json");
const maxPages = Number(arg("pages", "3"));
const MAX_MEDIA = 5;
const src = loadSnapshot(from);

const chosen: Page[] = visiblePages(src)
  .filter((p) => mediaRefs(p).filter((r) => r.uploaded && r.kind === "image").length >= 2)
  .sort((a, b) => mediaRefs(b).length - mediaRefs(a).length)
  .slice(0, maxPages)
  .map((p) => structuredClone(p));
if (chosen.length < 3) throw new Error(`Need 3 visible pages with ≥2 photos in ${from}, found ${chosen.length}`);

const FILLER_STORY =
  "The brief was simple: show the day the way it felt. We spent two days with a small crew and kept the light natural. " +
  "Each scene was planned with the client the night before. The final cut ran in two formats and opened their new season. " +
  "Want something like this? Get in touch.";

const NEUTRAL_PROFILE = {
  displayName: "Demo Studio",
  tagline: "Films and photographs for couples and brands in India",
  heroTitle: "Wedding, brand and travel films from Bengaluru",
  heroSubtitle: "Short films and photo stories, shot in natural light",
  aboutText:
    "I make short films and photo stories for couples, brands and travel boards. I work with a small crew and natural light, " +
    "plan every shoot with the client, and deliver edits sized for the web and for social. Based in Bengaluru, I travel across India.",
  socials: [{ platform: "instagram", url: "https://instagram.com/demo" }],
};

const textOrCliche = (f: Finding) => (f.category === "text" || f.category === "cliche") && f.severity !== "info";

for (const p of chosen) {
  const label = sectionFor(src, p.slug)?.label ?? p.slug;
  // Keep at most MAX_MEDIA visuals per page (keeps length/variety rules quiet and evals cheap).
  let kept = 0;
  const seenUrls = new Set<string>();
  for (const b of p.blocks ?? []) {
    if (!b.media) continue;
    b.media = b.media.filter((m) => !seenUrls.has(m.url) && kept < MAX_MEDIA && (seenUrls.add(m.url), ++kept));
  }
  p.blocks = (p.blocks ?? []).filter((b) => b.type === "richtext" || b.type === "spacer" || (b.media?.length ?? 0) > 0);

  p.brands = (p.brands ?? []).map((b) => ({ ...b, logoUrl: b.logoUrl || `https://img.example.com/logos/${b.id}.png`, review: b.review || "Clear plan, calm on the day, and the edit landed with our audience." }));
  const brandIds = new Set(p.brands.map((b) => b.id));
  let n = 0;
  for (const block of p.blocks) {
    for (const m of block.media ?? []) {
      n++;
      m.title = `${label}, scene ${n}`;
      if (m.brandId && !brandIds.has(m.brandId)) delete m.brandId;
      if (!m.brandId && p.brands.length) m.brandId = p.brands[0].id;
      if (m.type === "video" && block.type === "image") {
        m.thumbnailUrl ||= `${m.url}#poster`;
        if (!m.duration || m.duration > 170) m.duration = 90;
      }
    }
  }
  p.tags = p.tags?.length ? p.tags : ["portfolio"];
  p.filmedAt = p.filmedAt?.trim() || "India, 2026";
  p.updatedAt = "2026-11-20T10:00:00.000Z";
  // If the real story trips any text/cliché rule, swap in a neutral one.
  if (!p.blocks.some((b) => b.type === "richtext" && b.markdown?.trim()) || checkPage({ ...src, asOf: "2026-12-04" }, p).some(textOrCliche)) {
    p.blocks = p.blocks.filter((b) => b.type !== "richtext");
    p.blocks.unshift({ id: "story", type: "richtext", order: -1, markdown: FILLER_STORY });
  }
}

const slugs = new Set(chosen.map((p) => p.slug));
const base: Snapshot = {
  source: `base fixture built from ${from} (cleaned; measurements pre-recorded)`,
  asOf: "2026-12-04T00:00:00.000Z",
  site: src.site,
  profile: { ...NEUTRAL_PROFILE, username: src.profile?.username ?? "demo" },
  sections: src.sections.filter((s) => slugs.has(slugOfRoute(s.route))).map((s) => ({ ...s, hidden: false })),
  pages: chosen,
  measurements: {},
};
for (const p of chosen) {
  mediaRefs(p).filter((r) => r.uploaded).forEach(({ item }, i) => {
    base.measurements![item.url] = item.type === "video"
      ? { status: 200, bytes: 8_000_000 + 500_000 * i, contentType: "video/mp4", ms: 260 + 15 * i, format: "mp4", width: null, height: null }
      : { status: 200, bytes: 150_000 + 10_000 * i, contentType: "image/jpeg", ms: 220 + 15 * i, format: "jpeg", width: 2400, height: 1350 };
  });
}

// Prove it is clean: no errors or warnings from any code rule.
const all = [...checkSite(base), ...base.pages.flatMap((p) => [...checkPage(base, p), ...checkNetwork(base, p)])];
const loud = all.filter((f) => f.severity !== "info");
if (loud.length) throw new Error(`Base is not clean:\n${loud.map((f) => `${f.ruleId} ${f.slug} ${f.target}: ${f.message}`).join("\n")}`);

writeFileSync("evals/fixtures/base.json", JSON.stringify(base, null, 2) + "\n");
console.log(`evals/fixtures/base.json: ${base.pages.length} clean pages (${base.pages.map((p) => p.slug).join(", ")}) from ${from}; ${all.length} info-level suggestions remain`);
