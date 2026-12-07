// Runs code rules. Three entry points mirror the agent's tools:
//   checkPage   → non-network media/page rules for one page   (check_rules)
//   checkSite   → site rules                                   (list_pages)
//   checkNetwork→ network media/page rules, after measurement  (measure_media)
import { mediaRefs, pageMetrics, type MediaRef } from "../metrics.ts";
import type { Finding, FindingMedia, MediaMeasurement, Page, Snapshot } from "../types.ts";
import type { CodeRule, Hit } from "./define.ts";
import { RULES } from "./index.ts";

const codeRules = () => RULES.filter((r): r is CodeRule & { file: string; enabled: boolean } => r.kind === "code");

function toFindings(rule: CodeRule, raw: ReturnType<CodeRule["check"]>, slug: string, defaultTarget: string, media?: MediaRef): Finding[] {
  const hits: Hit[] = raw ? (Array.isArray(raw) ? raw : [raw]) : [];
  return hits.map((h) => ({
    ruleId: rule.id, category: rule.category, source: "code" as const,
    severity: h.severity ?? rule.severity, slug: h.slug ?? slug, target: h.target ?? defaultTarget, message: h.message,
    ...(media ? { media: mediaInfo(media) } : {}),
  }));
}

function mediaInfo(r: MediaRef): FindingMedia {
  return {
    url: r.item.url, kind: r.kind, title: r.item.title?.trim() || null, poster: r.item.thumbnailUrl ?? null,
    blockId: r.block.id, index: (r.block.media ?? []).indexOf(r.item),
  };
}

function safe(rule: CodeRule, run: () => ReturnType<CodeRule["check"]>, slug: string, target: string, media?: MediaRef): Finding[] {
  try {
    return toFindings(rule, run(), slug, target, media);
  } catch (err: any) {
    // A buggy rule must not take the whole audit down; it reports itself instead.
    return [{ ruleId: rule.id, category: rule.category, source: "code", severity: "info", slug, target, message: `rule crashed: ${err?.message ?? err}` }];
  }
}

function runFor(snap: Snapshot, page: Page, network: boolean): Finding[] {
  const metrics = pageMetrics(page, snap);
  const refs = mediaRefs(page);
  const out: Finding[] = [];
  for (const rule of codeRules().filter((r) => !!r.needsNetwork === network)) {
    if (rule.scope === "page") out.push(...safe(rule, () => rule.check({ snap, page, metrics, params: rule.params }), page.slug, "page"));
    if (rule.scope === "media") {
      for (const media of refs) {
        const m: MediaMeasurement | undefined = network ? snap.measurements?.[media.item.url] : undefined;
        if (network && !m) continue;
        out.push(...safe(rule, () => rule.check({ snap, page, metrics, media, m, params: rule.params }), page.slug, media.label, media));
      }
    }
  }
  return out;
}

export const checkPage = (snap: Snapshot, page: Page) => runFor(snap, page, false);

/** Network rules; expects snap.measurements to hold the page's media (measure_media fills it). */
export const checkNetwork = (snap: Snapshot, page: Page) => runFor(snap, page, true);

export function checkSite(snap: Snapshot): Finding[] {
  return codeRules()
    .filter((r) => r.scope === "site")
    .flatMap((rule) => safe(rule, () => rule.check({ snap, params: rule.params }), "(site)", "site"));
}

export type { MediaRef };
