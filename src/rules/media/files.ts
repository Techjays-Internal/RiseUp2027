// Network-backed file checks. They run inside measure_media, using a ranged GET of each file's first 64 KB.
import { defineRule } from "../define.ts";

const KB = 1024;
const IMAGE_FORMATS = ["jpeg", "png", "webp", "gif", "avif"];
const VIDEO_FORMATS = ["mp4", "mov", "webm"];

export default [
  defineRule({
    id: "media.broken", name: "Links work", category: "media", scope: "media", kind: "code", severity: "error", needsNetwork: true,
    description: "Every uploaded photo/video URL loads (HTTP status below 400)",
    check: ({ media, m }) => {
      if (!media!.uploaded || !m) return null;
      if (m.status === 0) return { message: "unreachable (network error or timeout)" };
      if (m.status >= 400) return { message: `broken link (HTTP ${m.status})` };
      return null;
    },
  }),
  defineRule({
    id: "media.corrupt", name: "Files intact", category: "media", scope: "media", kind: "code", severity: "error", needsNetwork: true,
    description: "Files are real images/videos: not empty, not an HTML error page, and their first bytes match a known format",
    check: ({ media, m }) => {
      if (!media!.uploaded || !m || m.status === 0 || m.status >= 400) return null;
      const want = media!.item.type === "image" ? IMAGE_FORMATS : VIDEO_FORMATS;
      if (m.bytes === 0) return { message: "file is empty (0 bytes)" };
      if (m.contentType?.startsWith("text/html")) return { message: "URL returns a web page, not a media file" };
      if (m.format && m.format !== "unknown" && !want.includes(m.format)) return { message: `file content is ${m.format}, not a${media!.item.type === "image" ? "n image" : " video"}` };
      if (m.format === "unknown") return { message: "file header doesn't match any known image/video format (possibly corrupted)", severity: "warning" };
      return null;
    },
  }),
  defineRule({
    id: "media.image-heavy", name: "Image file size", category: "speed", scope: "media", kind: "code", severity: "warning", needsNetwork: true,
    params: { warnKB: 3072, errorKB: 10240 },
    // Calibrated on the real portfolio (4 Dec): 500 KB / 2 MB flagged 98 photos. next/image re-encodes
    // photos for visitors, so only genuinely oversized originals (slow first optimisation, CDN quota) matter.
    description: "Original image uploads aren't oversized (warn > 3 MB, error > 10 MB). Next.js re-encodes photos for visitors, but huge originals slow the first load and eat CDN quota",
    check: ({ media, m, params }) => {
      if (media!.kind !== "image" || m?.bytes == null) return null;
      const kb = Math.round(m.bytes / KB);
      if (kb > params.errorKB) return { message: `original image is ${(kb / 1024).toFixed(1)} MB`, severity: "error" };
      if (kb > params.warnKB) return { message: `original image is ${(kb / 1024).toFixed(1)} MB` };
      return null;
    },
  }),
  defineRule({
    id: "media.slow", name: "Media speed", category: "speed", scope: "media", kind: "code", severity: "warning", needsNetwork: true,
    params: { warnMs: 1500, errorMs: 4000 },
    description: "Media starts arriving quickly (warn > 1.5 s, error > 4 s to first response)",
    check: ({ media, m, params }) => {
      if (!media!.uploaded || !m || m.status === 0) return null;
      if (m.ms > params.errorMs) return { message: `took ${m.ms} ms to respond`, severity: "error" };
      if (m.ms > params.warnMs) return { message: `took ${m.ms} ms to respond` };
      return null;
    },
  }),
  defineRule({
    id: "media.low-res", name: "Resolution", category: "media", scope: "media", kind: "code", severity: "warning", needsNetwork: true,
    params: { minLongEdge: 1600, errorLongEdge: 900 },
    description: "Photos are sharp on large screens (long edge ≥ 1600 px; error below 900 px)",
    check: ({ media, m, params }) => {
      if (media!.kind !== "image" || !m?.width || !m?.height) return null;
      const edge = Math.max(m.width, m.height);
      if (edge < params.errorLongEdge) return { message: `only ${m.width}×${m.height} px; will look blurry`, severity: "error" };
      if (edge < params.minLongEdge) return { message: `${m.width}×${m.height} px; may look soft on large screens` };
      return null;
    },
  }),
  defineRule({
    id: "media.portrait-cropped", name: "Portrait framing", category: "media", scope: "media", kind: "code", severity: "warning", needsNetwork: true,
    description: "Portrait photos aren't forced into landscape frames (the app crops to fill the frame, so a portrait photo in a 16:9 slot loses most of the picture)",
    check: ({ media, m }) => {
      if (media!.kind !== "image" || !m?.width || !m?.height) return null;
      const [w, h] = media!.displayedRatio.split("/").map(Number);
      const frame = w / h, photo = m.width / m.height;
      if (photo < 0.9 && frame > 1.2) {
        const kept = Math.round((photo / frame) * 100);
        return { message: `portrait photo shown in a ${media!.displayedRatio} frame; only ~${kept}% of its height is visible. Use a half-width block with 4/5 or 9/16` };
      }
      return null;
    },
  }),
];
