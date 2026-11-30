// End-to-end smoke test against the real Gemini Live model, in real Chrome.
//
// Starts its own Forkcast server on port 8011 with a throwaway database, then drives the web
// app in headless Chrome with fake media devices:
//   1. voice: a new user starts a voice session, Forkcast greets them first and asks about
//      their eating; the fake mic answers; the answers must be saved to their memory;
//   2. meal: the user describes a lunch by voice; Forkcast must price it with
//      lookup_nutrition and log it only after the fake mic says "yes";
//   3. camera (runs when the plate photo exists, see evals/README.md): the camera shows a
//      plate photo; Forkcast must price it, and log it after "yes".
// Checks the results through the REST API and exits non-zero on failure.
//
// Needs: Chrome, a GEMINI_API_KEY in the project's .env, and Playwright
// (`cd e2e && npm install`, or set PLAYWRIGHT_MODULE to an installed copy).
// Run: `make e2e` (or `node e2e/live_smoke.mjs [--screenshots docs/images]`).

import { spawn } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = resolve(HERE, "..");
const PORT = Number(process.env.E2E_PORT || 8011);
const BASE = `http://localhost:${PORT}`;
const args = process.argv.slice(2);
const shotsDir = args.includes("--screenshots") ? resolve(ROOT, args[args.indexOf("--screenshots") + 1]) : null;
const plate = resolve(ROOT, process.env.E2E_PLATE || "evals/data/plates/dal-rice.jpg");
const flows = (process.env.E2E_FLOWS || "voice,meal,camera").split(",").filter((f) => {
  if (f !== "camera" || existsSync(plate)) return true;
  console.log(`skipping the camera flow: no plate photo at ${plate} (generate one with make eval-plates)`);
  return false;
});
const playwright = await import(process.env.PLAYWRIGHT_MODULE || "playwright");
const { chromium } = playwright.chromium ? playwright : playwright.default;

const tmp = mkdtempSync(join(tmpdir(), "forkcast-e2e-"));
const failures = [];
const check = (ok, what) => {
  console.log(`${ok ? "ok  " : "FAIL"} ${what}`);
  if (!ok) failures.push(what);
};

// --- fixtures: speech with silence around it, and a plate "video" -----------------------

// Chrome loops the fake mic file; pad the speech with silence so it plays once per window.
// The fixtures are 16-bit mono PCM WAV; the output is a plain 48 kHz WAV, which Chrome's fake
// mic handles reliably.
function readWav(path) {
  const buf = readFileSync(path);
  let rate = 0;
  let data = null;
  for (let i = 12; i + 8 <= buf.length; ) {
    const id = buf.toString("ascii", i, i + 4);
    const size = buf.readUInt32LE(i + 4);
    if (id === "fmt ") rate = buf.readUInt32LE(i + 12);
    if (id === "data") data = buf.subarray(i + 8, i + 8 + size);
    i += 8 + size + (size & 1);
  }
  if (!rate || !data) throw new Error(`not a PCM WAV: ${path}`);
  return { rate, data };
}

function wavFile(pcm, rate) {
  const h = Buffer.alloc(44);
  h.write("RIFF", 0);
  h.writeUInt32LE(36 + pcm.length, 4);
  h.write("WAVEfmt ", 8);
  h.writeUInt32LE(16, 16);
  h.writeUInt16LE(1, 20); // PCM
  h.writeUInt16LE(1, 22); // mono
  h.writeUInt32LE(rate, 24);
  h.writeUInt32LE(rate * 2, 28);
  h.writeUInt16LE(2, 32);
  h.writeUInt16LE(16, 34);
  h.write("data", 36);
  h.writeUInt32LE(pcm.length, 40);
  return Buffer.concat([h, pcm]);
}

// A mic track: each [start_s, fixture] is spoken at start_s; silence everywhere else.
function micTrack(segments, total_s) {
  const OUT_RATE = 48000;
  const pcm = Buffer.alloc(Math.round(OUT_RATE * total_s) * 2);
  // A faint noise floor, like a real mic in a quiet room (a real mic never sends exact zeros,
  // which the page would rightly report as a silent mic).
  for (let j = 0; j < pcm.length / 2; j++) pcm.writeInt16LE(Math.round((Math.random() - 0.5) * 240), j * 2);
  for (const [start_s, name] of segments) {
    const { rate, data } = readWav(join(HERE, "fixtures", name));
    const factor = OUT_RATE / rate;
    const offset = Math.round(OUT_RATE * start_s);
    for (let j = 0; j < Math.floor((data.length / 2) * factor) && offset + j < pcm.length / 2; j++) {
      pcm.writeInt16LE(data.readInt16LE(Math.floor(j / factor) * 2), (offset + j) * 2);
    }
  }
  const out = join(tmp, `mic-${segments.map(([, n]) => n).join("+")}`);
  writeFileSync(out, wavFile(pcm, OUT_RATE));
  return out;
}

// Motion JPEG is just JPEG frames back to back; Chrome's fake camera plays it.
function plateVideo() {
  const jpeg = readFileSync(plate);
  const out = join(tmp, "plate.mjpeg");
  writeFileSync(out, Buffer.concat(Array.from({ length: 30 }, () => jpeg)));
  return out;
}

// --- server --------------------------------------------------------------------------------

async function startServer() {
  const server = spawn("uv", ["run", "python", "-m", "forkcast"], {
    cwd: ROOT,
    env: { ...process.env, FORKCAST_PORT: String(PORT), FORKCAST_DB: join(tmp, "e2e.db") },
    stdio: ["ignore", "pipe", "pipe"],
  });
  const log = [];
  server.stdout.on("data", (d) => log.push(String(d)));
  server.stderr.on("data", (d) => log.push(String(d)));
  for (let i = 0; i < 60; i++) {
    try {
      if ((await fetch(`${BASE}/api/health`)).ok) return { server, log };
    } catch {}
    await new Promise((r) => setTimeout(r, 500));
  }
  throw new Error(`server did not start:\n${log.join("")}`);
}

async function session(name, { mic, video, cameraAt, seconds, shot }) {
  const browser = await chromium.launch({
    channel: "chrome",
    headless: true,
    args: [
      "--use-fake-ui-for-media-stream",
      "--use-fake-device-for-media-stream",
      `--use-file-for-fake-audio-capture=${mic}`,
      ...(video ? [`--use-file-for-fake-video-capture=${video}`] : []),
    ],
  });
  const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
  const events = [];
  page.on("websocket", (ws) => {
    ws.on("framereceived", ({ payload }) => {
      const m = JSON.parse(payload);
      if (m.type === "tool_call" || m.type === "tool" || (m.type === "transcript" && m.final)) events.push(m);
      if (m.type === "tool_call") console.log(`     tool: ${m.name}`);
    });
  });
  await page.goto(BASE);
  await page.fill("#nameInput", name);
  await page.click("#nameSubmit");
  await page.waitForTimeout(800);
  await page.click("#start");
  if (cameraAt) {
    await page.waitForTimeout(cameraAt * 1000);
    await page.click("#camera");
  }
  await page.waitForTimeout((seconds - (cameraAt || 0)) * 1000);
  if (shotsDir && shot) {
    mkdirSync(shotsDir, { recursive: true });
    await page.screenshot({ path: join(shotsDir, `${shot}-desktop.png`) });
    await page.setViewportSize({ width: 390, height: 844 });
    await page.waitForTimeout(400);
    await page.screenshot({ path: join(shotsDir, `${shot}-phone.png`), fullPage: true });
  }
  const user = await page.evaluate(() => JSON.parse(localStorage.getItem("forkcast.user")));
  const api = (path) => fetch(`${BASE}${path}`, { headers: { "X-Forkcast-User": user.id } }).then((r) => r.json());
  const result = { events, profile: await api("/api/profile"), today: await api("/api/today") };
  await page.click("#stop").catch(() => {});
  await page.waitForTimeout(300);
  await browser.close();
  return result;
}

const { server, log } = await startServer();
try {
  if (flows.includes("voice")) {
  console.log("1. voice onboarding");
  const a = await session("Ravi", { mic: micTrack([[18, "onboarding.wav"]], 80), seconds: 50, shot: "voice" });
  const said = a.events.filter((e) => e.type === "transcript" && e.role === "agent");
  check(said.length > 0, "Forkcast spoke first and answered");
  check(a.profile.memories.length > 0 || a.profile.allergies, "what the user said was saved to their memory");
  check(/peanut/i.test(JSON.stringify(a.profile)), "the peanut allergy is remembered");
  }

  if (flows.includes("meal")) {
    console.log("2. a meal described by voice, priced, then logged");
    const m = await session("Mina", {
      mic: micTrack([[18, "meal.wav"], [44, "yes-log-it.wav"]], 120),
      seconds: 70,
      shot: "meal",
    });
    const priced = m.events.filter((e) => e.type === "tool" && e.name === "lookup_nutrition");
    check(priced.length > 0, "Forkcast priced the described meal with lookup_nutrition");
    check(m.today.meals.length > 0, "the meal was logged after the user said yes");
  }

  if (flows.includes("camera")) {
  console.log("3. camera on a plate, then log it");
  const b = await session("Mina", {
    mic: micTrack([[32, "yes-log-it.wav"]], 90),
    video: plateVideo(),
    cameraAt: 4,
    seconds: 60,
    shot: "camera",
  });
  const lookups = b.events.filter((e) => e.type === "tool" && e.name === "lookup_nutrition");
  check(lookups.length > 0, "Forkcast priced the plate with lookup_nutrition");
  const range = lookups.at(-1)?.response;
  check(range && range.plate_kcal_low < range.plate_kcal_high, "the price is a range from the lookup");
  check(b.today.meals.length > 0, "the meal was logged after the user said yes");
  }
} finally {
  server.kill();
}
if (failures.length) {
  console.log(`\n${failures.length} check(s) failed. Server log:\n${log.join("").slice(-3000)}`);
  process.exit(1);
}
console.log("\nall checks passed");
