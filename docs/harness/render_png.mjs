// Render docs/harness/harness.html to docs/images/harness.png with headless Chromium (H03-T07).
// Usage: node docs/harness/render_png.mjs   (needs playwright: dashboard/node_modules)
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "..", "..");
const require = createRequire(path.join(process.env.PLAYWRIGHT_FROM || path.join(root, "dashboard"), "package.json"));
const { chromium } = require("playwright");

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1464, height: 640 }, deviceScaleFactor: 1 });
await page.goto("file://" + path.join(here, "harness.html"));
await page.screenshot({ path: path.join(root, "docs", "images", "harness.png"), fullPage: true });
await browser.close();
console.log("wrote docs/images/harness.png");
