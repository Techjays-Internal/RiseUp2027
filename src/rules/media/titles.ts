import { defineRule } from "../define.ts";
import { mediaRefs } from "../../metrics.ts";

const JUNK = /^(img|dsc|dscf|dji|gopr|pxl|mvi|vid|mov|photo|image|untitled|frame|copy|screenshot|whatsapp|final|edit|export)?[\s_-]*\d+([\s_-]*(copy|final|edit|v\d+))?(\.(jpe?g|png|webp|heic|mp4|mov))?$/i;
const FILE_EXT = /\.(jpe?g|png|webp|heic|tiff?|mp4|mov|m4v)$/i;
const PLACEHOLDER = /^(untitled|no title|title|image|photo|video|picture|pic|test|asdf|xxx|tbd|todo|new|-|\.)$/i;

export default [
  defineRule({
    id: "media.title-missing", name: "Titles present", category: "media", scope: "media", kind: "code", severity: "error",
    description: "Every photo/video has a title (it is also the image's alt text for screen readers and search)",
    check: ({ media }) => (!media!.item.title?.trim() ? { message: "missing title (also leaves the image without alt text)" } : null),
  }),
  defineRule({
    id: "media.title-junk", name: "Meaningful titles", category: "media", scope: "media", kind: "code", severity: "warning",
    description: "Titles are words, not camera file names or placeholders (IMG_4521, DSC0012, untitled, photo.jpg)",
    check: ({ media }) => {
      const t = media!.item.title?.trim();
      if (!t) return null;
      if (JUNK.test(t) || FILE_EXT.test(t) || PLACEHOLDER.test(t)) return { message: `title "${t}" looks like a file name or placeholder` };
      return null;
    },
  }),
  defineRule({
    id: "media.title-length", name: "Title length", category: "media", scope: "media", kind: "code", severity: "info",
    params: { minChars: 3, maxChars: 60 },
    description: "Titles are short but not cryptic (3-60 characters)",
    check: ({ media, params }) => {
      const t = media!.item.title?.trim();
      if (!t) return null;
      if (t.length < params.minChars) return { message: `title "${t}" is too short to mean anything` };
      if (t.length > params.maxChars) return { message: `title is ${t.length} characters; captions this long get cut off`, severity: "warning" };
      return null;
    },
  }),
  defineRule({
    id: "media.title-duplicate", name: "Unique titles", category: "media", scope: "page", kind: "code", severity: "warning",
    description: "No two photos/videos on a page share the same title",
    check: ({ page }) => {
      const seen = new Map<string, number>();
      for (const r of mediaRefs(page!)) {
        const t = r.item.title?.trim().toLowerCase();
        if (t) seen.set(t, (seen.get(t) ?? 0) + 1);
      }
      return [...seen].filter(([, n]) => n > 1).map(([t, n]) => ({ target: `title "${t}"`, message: `used ${n} times on this page` }));
    },
  }),
  defineRule({
    id: "media.title-case-mixed", name: "Consistent title style", category: "media", scope: "page", kind: "code", severity: "info",
    description: "Titles on a page use one capitalisation style (Title Case or Sentence case), not a mix",
    check: ({ page }) => {
      const titles = mediaRefs(page!).map((r) => r.item.title?.trim() ?? "").filter((t) => t.split(/\s+/).length >= 3);
      const style = (t: string) => {
        const w = t.split(/\s+/).filter((x) => x.length > 3);
        const caps = w.filter((x) => /^[A-Z]/.test(x)).length;
        return caps === w.length ? "title" : caps <= 1 ? "sentence" : "mixed";
      };
      const styles = new Set(titles.map(style));
      return titles.length >= 3 && styles.size > 1 ? { target: "titles", message: `titles mix capitalisation styles (${[...styles].join(", ")})` } : null;
    },
  }),
  defineRule({
    id: "media.no-project", name: "Linked to project", category: "media", scope: "media", kind: "code", severity: "warning",
    // Calibrated on the real portfolio (4 Dec): on a single-client page every photo implicitly belongs to that
    // client, so only multi-client pages need per-photo links. A link to a deleted client is always an error.
    description: "Every photo/video belongs to its project: no links to deleted clients, and on pages with 2+ clients each item says which client it's for",
    check: ({ media, page }) => {
      const ids = new Set((page!.brands ?? []).map((b) => b.id));
      const b = media!.item.brandId;
      if (b && !ids.has(b)) return { message: `linked to client "${b}" which is not on this page`, severity: "error" };
      if (!b && ids.size > 1) return { message: `page has ${ids.size} clients but this item isn't linked to any of them` };
      return null;
    },
  }),
];
