// Measures media over the network with ONE ranged GET per file (first 64 KB for images, 64 bytes for
// videos): HTTP status, full size (from Content-Range), response time, real format (magic bytes) and,
// for images, pixel dimensions from the file header.
// If the snapshot already carries a measurement for a URL (eval fixtures do), that is used instead.
import type { MediaMeasurement, Snapshot } from "./types.ts";

const TIMEOUT_MS = 10_000;
const cache = new Map<string, Promise<MediaMeasurement>>();

export function sniffFormat(b: Uint8Array): string {
  const s = (o: number, n: number) => String.fromCharCode(...b.slice(o, o + n));
  if (b.length < 4) return "unknown";
  if (b[0] === 0xff && b[1] === 0xd8 && b[2] === 0xff) return "jpeg";
  if (b[0] === 0x89 && s(1, 3) === "PNG") return "png";
  if (s(0, 4) === "RIFF" && s(8, 4) === "WEBP") return "webp";
  if (s(0, 3) === "GIF") return "gif";
  if (s(4, 4) === "ftyp") {
    const brand = s(8, 4);
    if (/avif|avis/.test(brand)) return "avif";
    if (/qt {2}/.test(brand)) return "mov";
    return "mp4";
  }
  if (b[0] === 0x1a && b[1] === 0x45 && b[2] === 0xdf && b[3] === 0xa3) return "webm";
  if (s(0, 5).toLowerCase() === "<!doc" || s(0, 5).toLowerCase() === "<html") return "html";
  return "unknown";
}

export function imageSize(b: Uint8Array, format: string): { width: number; height: number } | null {
  const dv = new DataView(b.buffer, b.byteOffset, b.byteLength);
  try {
    if (format === "png" && b.length >= 24) return { width: dv.getUint32(16), height: dv.getUint32(20) };
    if (format === "gif" && b.length >= 10) return { width: dv.getUint16(6, true), height: dv.getUint16(8, true) };
    if (format === "webp" && b.length >= 30) {
      const chunk = String.fromCharCode(...b.slice(12, 16));
      if (chunk === "VP8X") return { width: 1 + (b[24] | (b[25] << 8) | (b[26] << 16)), height: 1 + (b[27] | (b[28] << 8) | (b[29] << 16)) };
      if (chunk === "VP8 ") return { width: dv.getUint16(26, true) & 0x3fff, height: dv.getUint16(28, true) & 0x3fff };
      if (chunk === "VP8L") {
        const bits = dv.getUint32(21, true);
        return { width: (bits & 0x3fff) + 1, height: ((bits >> 14) & 0x3fff) + 1 };
      }
    }
    if (format === "jpeg") {
      let i = 2;
      while (i + 9 < b.length) {
        if (b[i] !== 0xff) { i++; continue; }
        const marker = b[i + 1];
        const len = dv.getUint16(i + 2);
        if ((marker >= 0xc0 && marker <= 0xc3) || (marker >= 0xc5 && marker <= 0xc7) || (marker >= 0xc9 && marker <= 0xcb) || (marker >= 0xcd && marker <= 0xcf)) {
          return { height: dv.getUint16(i + 5), width: dv.getUint16(i + 7) };
        }
        i += 2 + len;
      }
    }
  } catch {
    /* truncated header */
  }
  return null;
}

/** Transient failures worth retrying: network error/timeout (status 0), rate limiting, server errors. */
const RETRYABLE = (status: number) => status === 0 || status === 408 || status === 429 || status >= 500;
const MAX_ATTEMPTS = 3;
const backoffMs = (attempt: number) => 400 * 2 ** (attempt - 1) + Math.floor(Math.random() * 200); // 400, 800 (+ jitter)

/** One measurement with retries + exponential backoff. `attempts` is recorded so the trace can show retries. */
async function measureWithRetry(url: string, type: "image" | "video"): Promise<MediaMeasurement & { attempts: number }> {
  let last: MediaMeasurement = { status: 0, bytes: null, contentType: null, ms: 0 };
  for (let attempt = 1; attempt <= MAX_ATTEMPTS; attempt++) {
    last = await measureLive(url, type);
    if (!RETRYABLE(last.status) || attempt === MAX_ATTEMPTS) return { ...last, attempts: attempt };
    await new Promise((r) => setTimeout(r, backoffMs(attempt)));
  }
  return { ...last, attempts: MAX_ATTEMPTS };
}

async function measureLive(url: string, type: "image" | "video"): Promise<MediaMeasurement> {
  const started = performance.now();
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), TIMEOUT_MS);
  try {
    const want = type === "image" ? 65535 : 63;
    const res = await fetch(url, { headers: { Range: `bytes=0-${want}` }, redirect: "follow", signal: ctrl.signal });
    const ms = Math.round(performance.now() - started);
    const contentType = res.headers.get("content-type");
    const range = res.headers.get("content-range"); // "bytes 0-65535/1234567"
    const total = range?.split("/")[1];
    let bytes: number | null = total && /^\d+$/.test(total) ? Number(total) : null;
    // Read only what we asked for, even if the server ignored Range and sent the whole file.
    const chunks: Uint8Array[] = [];
    let got = 0;
    const reader = res.body?.getReader();
    while (reader && got <= want) {
      const { done, value } = await reader.read();
      if (done) break;
      chunks.push(value);
      got += value.length;
    }
    await reader?.cancel().catch(() => {});
    const head = new Uint8Array(got);
    chunks.reduce((o, c) => (head.set(c, o), o + c.length), 0);
    if (bytes === null) {
      const len = res.headers.get("content-length");
      bytes = res.status === 200 && len && /^\d+$/.test(len) ? Number(len) : res.status < 400 && got < want ? got : null;
    }
    const format = res.status < 400 ? sniffFormat(head) : null;
    const dims = format && type === "image" ? imageSize(head, format) : null;
    return { status: res.status, bytes, contentType, ms, format, width: dims?.width ?? null, height: dims?.height ?? null };
  } catch {
    return { status: 0, bytes: null, contentType: null, ms: Math.round(performance.now() - started) };
  } finally {
    clearTimeout(timer);
  }
}

export function measure(snap: Snapshot, url: string, type: "image" | "video"): Promise<MediaMeasurement> {
  const recorded = snap.measurements?.[url];
  if (recorded) return Promise.resolve(recorded);
  if (!cache.has(url)) cache.set(url, measureWithRetry(url, type));
  return cache.get(url)!;
}

/** Run fn over items with at most `limit` in flight (be polite to the CDN). */
export async function mapLimit<T, R>(items: T[], limit: number, fn: (t: T) => Promise<R>): Promise<R[]> {
  const out: R[] = new Array(items.length);
  let i = 0;
  await Promise.all(
    Array.from({ length: Math.min(limit, items.length) }, async () => {
      while (i < items.length) {
        const idx = i++;
        out[idx] = await fn(items[idx]);
      }
    }),
  );
  return out;
}
