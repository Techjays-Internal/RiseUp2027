import { defineRule } from "../define.ts";

const MB = 1024 * 1024;

export default [
  defineRule({
    id: "media.video-poster", name: "Video posters", category: "media", scope: "media", kind: "code", severity: "error",
    description: "Every uploaded video has a poster image (otherwise visitors see a black box until it loads)",
    check: ({ media }) => (media!.kind === "video" && media!.uploaded && !media!.item.thumbnailUrl ? { message: "uploaded video has no poster/thumbnail" } : null),
  }),
  defineRule({
    id: "media.video-duration", name: "Video durations", category: "media", scope: "media", kind: "code", severity: "warning",
    description: "Every uploaded video has its duration filled in",
    check: ({ media }) => (media!.kind === "video" && media!.uploaded && !media!.item.duration ? { message: "uploaded video has no duration" } : null),
  }),
  defineRule({
    id: "media.video-too-long", name: "Video length", category: "media", scope: "media", kind: "code", severity: "warning",
    params: { warnSeconds: 180, errorSeconds: 600 },
    description: "Uploaded portfolio videos are short (warn > 3 min, error > 10 min); put long films on YouTube",
    check: ({ media, params }) => {
      const d = media!.item.duration;
      if (media!.kind !== "video" || !media!.uploaded || !d) return null;
      const min = `${Math.floor(d / 60)}m ${d % 60}s`;
      if (d > params.errorSeconds) return { message: `video is ${min}; most visitors leave long before the end`, severity: "error" };
      if (d > params.warnSeconds) return { message: `video is ${min}; consider a shorter cut` };
      return null;
    },
  }),
  defineRule({
    id: "media.video-too-large", name: "Video file size", category: "speed", scope: "media", kind: "code", severity: "warning",
    needsNetwork: true, params: { warnMB: 50, errorMB: 150 },
    description: "Uploaded video files are small enough to stream on a phone (warn > 50 MB, error > 150 MB); the app serves video files as-is",
    check: ({ media, m, params }) => {
      if (media!.kind !== "video" || !media!.uploaded || m?.bytes == null) return null;
      const mb = Math.round(m.bytes / MB);
      if (mb > params.errorMB) return { message: `video file is ${mb} MB`, severity: "error" };
      if (mb > params.warnMB) return { message: `video file is ${mb} MB` };
      return null;
    },
  }),
];
