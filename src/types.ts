// Shapes mirror the portfolio app (Photo.Portfolio.UI/src/store/content/types.ts),
// minus private fields. A snapshot is what scripts/export-snapshot.ts writes.

export type BlockType = "image" | "richtext" | "spacer" | "youtube" | "instagram";

export interface MediaItem {
  url: string;
  type: "image" | "video";
  title?: string;
  date?: string;
  duration?: number; // seconds, video only
  link?: string;
  brandId?: string;
  thumbnailUrl?: string;
  thumbnailSize?: "small" | "large";
}

export interface ContentBlock {
  id: string;
  type: BlockType;
  layout?: string; // "full" | "half" | "third"
  aspectRatio?: string; // "16/9" | "1/1" | "4/5" | "9/16" (only used by the app for half layout)
  media?: MediaItem[];
  markdown?: string;
  order: number;
}

export interface Brand {
  id: string;
  name: string;
  logoUrl?: string;
  socialUrl?: string;
  review?: string;
}

export interface Page {
  slug: string;
  blocks?: ContentBlock[];
  brands?: Brand[];
  tags?: string[];
  filmedAt?: string;
  sectionNames?: Record<string, string>;
  createdAt?: string;
  updatedAt?: string;
}

export interface Section {
  id: string;
  route?: string;
  label?: string;
  sectionName?: string;
  hidden?: boolean;
  order?: number;
  pinned?: boolean;
  hideFromHome?: boolean;
  excludeFromGallery?: boolean;
  isNotLink?: boolean;
}

/** Network measurement of one URL. Eval fixtures pre-record these so tests are offline. */
export interface MediaMeasurement {
  status: number; // 0 = unreachable
  bytes: number | null; // full file size
  contentType: string | null;
  ms: number; // time to first response
  format?: string | null; // detected from the file's first bytes: jpeg | png | webp | gif | avif | mp4 | webm | mov | unknown
  width?: number | null; // images, from the file header
  height?: number | null;
}

export interface Snapshot {
  exportedAt?: string;
  source?: string;
  site?: { baseUrl?: string | null; username?: string | null };
  profile?: Record<string, any>;
  sections: Section[];
  pages: Page[];
  measurements?: Record<string, MediaMeasurement>;
  /** True when the snapshot holds only some pages (single-page API audits): site-wide rules are skipped. */
  partial?: boolean;
  /** Fixed "today" for evals so freshness rules are deterministic. */
  asOf?: string;
}

export type Severity = "error" | "warning" | "info";

export interface Finding {
  ruleId: string; // e.g. "media.title-missing"
  category: string;
  source: "code" | "ai";
  severity: Severity;
  slug: string; // page slug, or "(site)"
  target: string; // which item, e.g. 'image #3 "Sunset"'
  message: string;
  suggestion?: string; // AI rules: a concrete rewrite/fix
  /** For photo/video findings: which exact item, so a UI can show its thumbnail and link to it. */
  media?: FindingMedia;
}

export interface FindingMedia {
  url: string;
  kind: "image" | "video" | "youtube" | "instagram";
  title: string | null;
  poster: string | null; // video poster/thumbnail, if any
  blockId: string; // the content block it sits in
  index: number; // position inside that block (0-based)
}
