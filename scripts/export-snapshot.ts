/**
 * Read-only export of ONE user's portfolio from Firestore into data/snapshot.json.
 *
 * Safety design (see DECISIONS.md, 2026-12-04):
 *  - Credentials are read from the PORTFOLIO APP's .env, never from this repo's .env.
 *  - firebase-admin is loaded from the portfolio app's node_modules, so this repo
 *    does not even depend on it. The agent never touches Firestore.
 *  - Only reads (get) are issued. No set/update/delete anywhere in this file.
 *  - Private fields (email, uid, role, userId, customDomain, ...) are dropped;
 *    the snapshot only contains what a visitor of the public site can already see.
 *
 * Usage:
 *   npm run export-snapshot -- --username <name>       # resolve via the app's usernames collection
 *   npm run export-snapshot -- --user <uid>
 *   npm run export-snapshot                            # no user given: lists available usernames
 *   options: --portfolio ../Photo.Portfolio.UI  --out data/snapshot.json
 */
import { createRequire } from "node:module";
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { resolve, dirname } from "node:path";
import { parse } from "dotenv";

// Print one readable line for any failure (never the credentials themselves).
process.on("uncaughtException", (err: any) => {
  console.error(`Export failed: [code ${err?.code ?? "?"}] ${err?.message ?? err}`);
  process.exit(1);
});

function arg(name: string, fallback?: string): string | undefined {
  const i = process.argv.indexOf(`--${name}`);
  return i > -1 ? process.argv[i + 1] : fallback;
}

const portfolioDir = resolve(arg("portfolio", "../Photo.Portfolio.UI")!);
const outPath = resolve(arg("out", "data/snapshot.json")!);
const env = parse(readFileSync(resolve(portfolioDir, ".env")));

for (const k of ["FIREBASE_PROJECT_ID", "FIREBASE_CLIENT_EMAIL", "FIREBASE_PRIVATE_KEY"]) {
  if (!env[k]) throw new Error(`Missing ${k} in ${portfolioDir}/.env`);
}

const requireFromPortfolio = createRequire(resolve(portfolioDir, "package.json"));
const { initializeApp, cert } = requireFromPortfolio("firebase-admin/app");
const { getFirestore } = requireFromPortfolio("firebase-admin/firestore");

const app = initializeApp({
  credential: cert({
    projectId: env.FIREBASE_PROJECT_ID,
    clientEmail: env.FIREBASE_CLIENT_EMAIL,
    privateKey: env.FIREBASE_PRIVATE_KEY.replace(/\\n/g, "\n"),
  }),
}, "portfolio-auditor-export");
const db = getFirestore(app);

// Who to export: --user <uid>, else --username <name> (or the app's default username), resolved the same
// way the app does (usernames/{name} → userId). With neither, list usernames (public: they're in URLs).
let userId = arg("user", env.NEXT_PUBLIC_DEFAULT_USER_ID || undefined);
const username = arg("username", env.NEXT_PUBLIC_DEFAULT_USERNAME || undefined);
if (!userId && username) {
  const u = await db.collection("usernames").doc(username.toLowerCase()).get();
  if (!u.exists) {
    console.error(`Export failed: no user with username "${username}"`);
    process.exit(1);
  }
  userId = u.data().userId;
}
if (!userId) {
  const names = (await db.collection("usernames").get()).docs.map((d: any) => d.id);
  console.log(`Which portfolio? Run one of:\n${names.map((n: string) => `  npm run export-snapshot -- --username ${n} --out data/snapshot-${n}.json`).join("\n")}`);
  process.exit(0);
}

const pick = <T extends object>(o: any, keys: (keyof T | string)[]) =>
  Object.fromEntries(keys.filter((k) => o?.[k as string] !== undefined).map((k) => [k, o[k as string]]));

let userDoc: any, routesSnap: any, contentSnap: any;
try {
  [userDoc, routesSnap, contentSnap] = await Promise.all([
    db.collection("users").doc(userId).get(),
    db.collection("portfolio_routes").where("userId", "==", userId).get(),
    db.collection("portfolio_content").where("userId", "==", userId).get(),
  ]);
} catch (err: any) {
  // One clear line, never the credentials. code 8 = RESOURCE_EXHAUSTED (quota), 7 = PERMISSION_DENIED, 16 = UNAUTHENTICATED
  console.error(`Export failed: [code ${err?.code ?? "?"}] ${err?.message ?? err}`);
  process.exit(1);
}

const user = userDoc.data() ?? {};
// Public profile fields only. email / uid / role / customDomain / timestamps are dropped.
const profile = pick(user, ["username", "displayName", "tagline", "heroTitle", "heroSubtitle", "aboutText", "socials", "themeId"]);

const sections = routesSnap.docs
  .map((d: any) => ({
    id: d.id,
    ...pick(d.data(), ["route", "label", "sectionName", "hidden", "order", "pinned", "hideFromHome", "excludeFromGallery", "isNotLink"]),
  }))
  .sort((a: any, b: any) => (a.order ?? 0) - (b.order ?? 0));

const pages = contentSnap.docs.map((d: any) =>
  pick(d.data(), ["slug", "blocks", "brands", "tags", "filmedAt", "sectionNames", "createdAt", "updatedAt"]),
);

const snapshot = {
  exportedAt: new Date().toISOString(),
  source: "firestore (read-only export)",
  site: { baseUrl: env.NEXT_PUBLIC_SITE_URL ?? null, username: (profile as any).username ?? null },
  profile,
  sections,
  pages,
};

mkdirSync(dirname(outPath), { recursive: true });
writeFileSync(outPath, JSON.stringify(snapshot, null, 2) + "\n");
console.log(`Exported ${sections.length} sections and ${pages.length} pages -> ${outPath}`);
console.log(`Firestore reads: ~${1 + routesSnap.size + contentSnap.size} documents`);
