// Page metrics: statistical, computed in code. Rules read these; the report prints them.
// To add a metric: add a field here and compute it in pageMetrics(). It appears in the report table.
import { findCliches } from "./rules/cliche/lexicon.ts";
import { readingSeconds, textStats } from "./text.ts";
import type { ContentBlock, MediaItem, MediaMeasurement, Page, Snapshot } from "./types.ts";

export interface MediaRef {
  item: MediaItem;
  label: string; // e.g. 'image #3 "Sunset"'
  kind: "image" | "video" | "youtube" | "instagram";
  blockType: string;
  block: ContentBlock;
  /** The frame the app actually shows it in: half layout uses the block's ratio, everything else 16/9. */
  displayedRatio: string;
  uploaded: boolean; // an uploaded file (not an embed)
}

export function mediaRefs(page: Page): MediaRef[] {
  const out: MediaRef[] = [];
  const counters: Record<string, number> = {};
  const blocks = [...(page.blocks ?? [])].sort((a, b) => (a.order ?? 0) - (b.order ?? 0));
  for (const b of blocks) {
    for (const m of b.media ?? []) {
      const kind = b.type === "youtube" ? "youtube" : b.type === "instagram" ? "instagram" : m.type;
      counters[kind] = (counters[kind] ?? 0) + 1;
      const name = m.title?.trim() ? ` "${m.title.trim()}"` : "";
      out.push({
        item: m, label: `${kind} #${counters[kind]}${name}`, kind, blockType: b.type, block: b,
        displayedRatio: b.layout === "half" && b.aspectRatio ? b.aspectRatio : "16/9",
        uploaded: b.type === "image",
      });
    }
  }
  return out;
}

export const storyOf = (page: Page) =>
  (page.blocks ?? []).filter((b) => b.type === "richtext" && b.markdown).map((b) => b.markdown!).join("\n\n");

/** Normalised Shannon entropy of a list of labels: 0 = all the same, 1 = evenly mixed. */
function variety(labels: string[]): number {
  if (labels.length < 2) return 0;
  const counts = Object.values(labels.reduce<Record<string, number>>((a, l) => ((a[l] = (a[l] ?? 0) + 1), a), {}));
  if (counts.length < 2) return 0;
  const h = -counts.reduce((s, c) => s + (c / labels.length) * Math.log2(c / labels.length), 0);
  return Math.round((h / Math.log2(counts.length)) * 100) / 100;
}

export interface PageMetrics {
  words: number;
  sentences: number;
  flesch: number | null;
  avgSentenceWords: number;
  longSentencePct: number;
  longWordPct: number;
  passivePct: number;
  clicheHits: number; // weighted count from the lexicon
  clichePer100Words: number;
  photos: number;
  videos: number; // uploaded
  embeds: number; // YouTube / Instagram
  blocks: number;
  videoMinutes: number; // total length of uploaded videos with a duration
  titleCoveragePct: number;
  brandCoveragePct: number | null; // null if the page lists no brands
  ratioMix: Record<string, number>; // displayed frame ratios
  ratioVariety: number; // 0..1
  orientationMix: Record<string, number>; // from real image size, when measured
  readSeconds: number; // reading the text at 230 wpm
  browseSeconds: number; // skim: read + 3 s/photo + 10 s per video/embed
  watchAllSeconds: number; // read + 3 s/photo + full length of every uploaded video
  pageWeightMB: number | null; // photos + video files, when measured
  daysSinceUpdate: number | null;
}

export function pageMetrics(page: Page, snap: Snapshot): PageMetrics {
  const story = storyOf(page);
  const t = textStats(story);
  const refs = mediaRefs(page);
  const photos = refs.filter((r) => r.kind === "image");
  const videos = refs.filter((r) => r.kind === "video" && r.uploaded);
  const embeds = refs.filter((r) => r.kind === "youtube" || r.kind === "instagram");
  const titled = refs.filter((r) => r.item.title?.trim()).length;
  const brandIds = new Set((page.brands ?? []).map((b) => b.id));
  const branded = refs.filter((r) => r.item.brandId && brandIds.has(r.item.brandId)).length;
  const cl = findCliches([story, ...refs.map((r) => r.item.title ?? "")].join(". "));
  const clicheHits = Math.round(cl.reduce((n, h) => n + h.count * h.weight, 0) * 10) / 10;
  const videoSec = videos.reduce((n, v) => n + (v.item.duration ?? 0), 0);

  const visual = refs.filter((r) => r.uploaded);
  const ratioMix: Record<string, number> = {};
  for (const r of visual) ratioMix[r.displayedRatio] = (ratioMix[r.displayedRatio] ?? 0) + 1;
  const orientationMix: Record<string, number> = {};
  for (const r of photos) {
    const m = snap.measurements?.[r.item.url];
    if (m?.width && m?.height) {
      const o = m.width > m.height * 1.05 ? "landscape" : m.height > m.width * 1.05 ? "portrait" : "square";
      orientationMix[o] = (orientationMix[o] ?? 0) + 1;
    }
  }
  const measuredBytes = visual.map((r) => snap.measurements?.[r.item.url]?.bytes).filter((b): b is number => typeof b === "number");
  const asOf = snap.asOf ? Date.parse(snap.asOf) : Date.now();
  const updated = page.updatedAt ? Date.parse(page.updatedAt) : NaN;

  const read = readingSeconds(t.words);
  return {
    words: t.words, sentences: t.sentences, flesch: t.flesch, avgSentenceWords: t.avgSentenceWords,
    longSentencePct: t.longSentencePct, longWordPct: t.longWordPct, passivePct: t.passivePct,
    clicheHits, clichePer100Words: t.words ? Math.round((clicheHits / t.words) * 1000) / 10 : 0,
    photos: photos.length, videos: videos.length, embeds: embeds.length, blocks: page.blocks?.length ?? 0,
    videoMinutes: Math.round((videoSec / 60) * 10) / 10,
    titleCoveragePct: refs.length ? Math.round((100 * titled) / refs.length) : 100,
    brandCoveragePct: brandIds.size ? Math.round((100 * branded) / Math.max(1, refs.length)) : null,
    ratioMix, ratioVariety: variety(visual.map((r) => r.displayedRatio)), orientationMix,
    readSeconds: read,
    browseSeconds: read + 3 * photos.length + 10 * (videos.length + embeds.length),
    watchAllSeconds: read + 3 * photos.length + videoSec + 60 * embeds.length,
    pageWeightMB: measuredBytes.length ? Math.round((measuredBytes.reduce((a, b) => a + b, 0) / 1048576) * 10) / 10 : null,
    daysSinceUpdate: Number.isFinite(updated) ? Math.floor((asOf - updated) / 86400000) : null,
  };
}

/** Composite "reading & experience" score 0-100, from code metrics only (AI scores are reported separately). */
export function experienceScore(m: PageMetrics): number {
  let s = 100;
  if (m.flesch !== null) s -= Math.max(0, 60 - m.flesch) * 0.6; // hard text
  s -= Math.max(0, m.longSentencePct - 20) * 0.3;
  s -= Math.min(20, m.clichePer100Words * 5); // clichés
  s -= Math.max(0, 100 - m.titleCoveragePct) * 0.2; // untitled media
  if (m.words < 25) s -= 15; // no story
  if (m.browseSeconds > 240) s -= Math.min(15, (m.browseSeconds - 240) / 20); // too long to get through
  if (m.photos + m.videos + m.embeds < 3) s -= 10; // thin page
  if (m.pageWeightMB !== null && m.pageWeightMB > 15) s -= Math.min(15, m.pageWeightMB - 15);
  return Math.max(0, Math.round(s));
}

export type { MediaMeasurement };
