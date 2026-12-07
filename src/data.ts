import { readFileSync } from "node:fs";
import type { Page, Section, Snapshot } from "./types.ts";

export function loadSnapshot(path: string): Snapshot {
  const raw = JSON.parse(readFileSync(path, "utf8"));
  if (!Array.isArray(raw.pages) || !Array.isArray(raw.sections)) {
    throw new Error(`${path} is not a portfolio snapshot (needs "pages" and "sections" arrays)`);
  }
  return raw as Snapshot;
}

export const slugOfRoute = (route?: string) => (route ?? "").replace(/^\//, "");

export const sectionFor = (snap: Snapshot, slug: string): Section | undefined =>
  snap.sections.find((s) => slugOfRoute(s.route) === slug);

export const findPage = (snap: Snapshot, slug: string): Page | undefined => snap.pages.find((p) => p.slug === slug);

/** Pages a visitor can actually reach: content whose navigation section is not hidden. */
export const visiblePages = (snap: Snapshot): Page[] =>
  snap.pages.filter((p) => {
    const s = sectionFor(snap, p.slug);
    return s && !s.hidden;
  });

/** Public URL of a page, for humans reading the report. */
export function pageUrl(snap: Snapshot, slug: string): string | null {
  const base = snap.site?.baseUrl?.replace(/\/$/, "");
  const user = snap.site?.username;
  return base && user && slug !== "(site)" ? `${base}/${user}/${slug}` : null;
}
