import { defineRule } from "../define.ts";
import { mediaRefs } from "../../metrics.ts";

const fmt = (s: number) => (s >= 60 ? `${Math.floor(s / 60)} min ${s % 60} s` : `${s} s`);

export default [
  defineRule({
    id: "media.aspect-mix", name: "Aspect-ratio mix", category: "media", scope: "page", kind: "code", severity: "info",
    params: { minItems: 6, minVariety: 0.3 },
    description: "Pages with many visuals mix frame shapes (16:9, 4:5, 1:1, 9:16) so the scroll has rhythm instead of one repeated shape",
    check: ({ metrics, params }) => {
      const n = Object.values(metrics!.ratioMix).reduce((a, b) => a + b, 0);
      if (n < params.minItems) return null;
      const mix = Object.entries(metrics!.ratioMix).map(([r, c]) => `${r}×${c}`).join(", ");
      if (metrics!.ratioVariety < params.minVariety) return { target: "layout", message: `${n} visuals but almost all the same frame shape (${mix}); variety ${metrics!.ratioVariety}`, severity: "warning" };
      return null;
    },
  }),
  defineRule({
    id: "media.orientation-mix", name: "Orientation mix", category: "media", scope: "page", kind: "code", severity: "info", needsNetwork: true,
    params: { minPhotos: 6 },
    description: "Photo sets with many shots mix landscape and portrait (from the real image sizes)",
    check: ({ page, snap, params }) => {
      const o: Record<string, number> = {};
      for (const r of mediaRefs(page!).filter((x) => x.kind === "image")) {
        const m = snap.measurements?.[r.item.url];
        if (m?.width && m?.height) {
          const k = m.width > m.height * 1.05 ? "landscape" : m.height > m.width * 1.05 ? "portrait" : "square";
          o[k] = (o[k] ?? 0) + 1;
        }
      }
      const total = Object.values(o).reduce((a, b) => a + b, 0);
      if (total >= params.minPhotos && Object.keys(o).length === 1) return { target: "photos", message: `all ${total} photos are ${Object.keys(o)[0]}` };
      return null;
    },
  }),
  defineRule({
    id: "media.photo-count", name: "Photo count", category: "structure", scope: "page", kind: "code", severity: "warning",
    params: { min: 3, max: 30 },
    description: "A project page shows enough to judge the work but not everything shot (3-30 visuals)",
    check: ({ metrics, params }) => {
      const n = metrics!.photos + metrics!.videos + metrics!.embeds;
      if (n < params.min) return { target: "page", message: `only ${n} photo/video(s); the project feels thin` };
      if (n > params.max) return { target: "page", message: `${n} visuals; curate down to the best ${params.max} or fewer` };
      return null;
    },
  }),
  defineRule({
    id: "media.page-too-long", name: "Page length", category: "structure", scope: "page", kind: "code", severity: "warning",
    params: { maxBrowseSeconds: 240, maxBlocks: 25 },
    description: "A visitor can get through a project page in about 4 minutes (estimated: reading at 230 wpm + 3 s per photo + 10 s per video)",
    check: ({ metrics, params }) => {
      if (metrics!.browseSeconds > params.maxBrowseSeconds) return { target: "page", message: `takes ~${fmt(metrics!.browseSeconds)} to get through (${metrics!.photos} photos, ${metrics!.videos + metrics!.embeds} videos, ${metrics!.words} words)` };
      if (metrics!.blocks > params.maxBlocks) return { target: "page", message: `${metrics!.blocks} content blocks; long to scroll` };
      return null;
    },
  }),
  defineRule({
    id: "media.duplicate", name: "No duplicate photos", category: "media", scope: "site", kind: "code", severity: "warning",
    description: "The same photo/video file isn't reused across pages or twice on one page",
    check: ({ snap }) => {
      const where = new Map<string, string[]>();
      for (const p of snap.pages) for (const r of mediaRefs(p)) if (r.uploaded) where.set(r.item.url, [...(where.get(r.item.url) ?? []), `${p.slug} (${r.label})`]);
      return [...where.values()].filter((w) => w.length > 1).map((w) => ({ target: w[0], message: `same file appears ${w.length} times: ${w.join("; ")}` }));
    },
  }),
];
