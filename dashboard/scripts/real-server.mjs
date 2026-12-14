// Starts the real Telltale server (M09) with the built dashboard and loads the fixtures, for the
// real-server e2e (M10-T07) and `make demo-M10`. Throwaway DuckDB + reports dir under $TMPDIR.
//
//   const srv = await startRealServer({ port: 8080 });   // falls back to a free port
//   ... srv.url, srv.loaded ...
//   await srv.stop();
//
// Settings go through core.config env vars (TELLTALE__SECTION__KEY); nothing is hardcoded
// beyond the demo's preferred port.
import { spawn, spawnSync } from "node:child_process";
import { mkdtempSync, openSync, readdirSync, readFileSync } from "node:fs";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
export const DASHBOARD_DIR = resolve(here, "..");
export const REPO_ROOT = resolve(DASHBOARD_DIR, "..");
export const STATIC_DIR = join(REPO_ROOT, "server", "static");
const FIXTURES = join(REPO_ROOT, "fixtures", "otlp");
const SEED = join(DASHBOARD_DIR, "e2e", "real", "seed_scans.py");

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/** `port` if it is free on 127.0.0.1, else any free port. */
export function pickPort(preferred = 0) {
  return new Promise((resolvePort) => {
    const tryListen = (port) => {
      const srv = createServer();
      srv.once("error", () => (port === 0 ? resolvePort(0) : tryListen(0)));
      srv.listen(port, "127.0.0.1", () => {
        const { port: got } = srv.address();
        srv.close(() => resolvePort(got));
      });
    };
    tryListen(preferred);
  });
}

export function hasUv() {
  return spawnSync("uv", ["--version"], { stdio: "ignore" }).status === 0;
}

async function waitHealthy(url, proc, timeoutMs = 90_000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (proc.exitCode !== null) throw new Error(`server exited with code ${proc.exitCode}`);
    try {
      const res = await fetch(`${url}/api/health`);
      if (res.ok) return res.json();
    } catch {
      // not up yet
    }
    await sleep(200);
  }
  throw new Error("server did not become healthy");
}

async function post(url, body) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: typeof body === "string" ? body : JSON.stringify(body),
  });
  if (!res.ok && res.status !== 202) {
    throw new Error(`POST ${url}: HTTP ${res.status} ${(await res.text()).slice(0, 200)}`);
  }
}

/** Wait until the overview stops changing (sensor workers drained). */
async function settle(url, timeoutMs = 20_000) {
  let last = "";
  let stableSince = Date.now();
  const deadline = Date.now() + timeoutMs;
  let ov;
  while (Date.now() < deadline) {
    ov = await (await fetch(`${url}/api/overview`)).json();
    const key = JSON.stringify([ov.events_captured, ov.findings_by_sensor, ov.needs_review]);
    if (key !== last) {
      last = key;
      stableSince = Date.now();
    } else if (Date.now() - stableSince > 1000) {
      return ov;
    }
    await sleep(200);
  }
  return ov;
}

/** Scan reports (endpoints + scans) from e2e/real/seed_scans.py, then fixtures/otlp/*.json. */
export async function loadFixtures(url) {
  const seed = spawnSync("uv", ["run", "--quiet", "python", SEED], {
    cwd: REPO_ROOT,
    encoding: "utf8",
    env: { ...process.env, PYTHONWARNINGS: "ignore" },
  });
  if (seed.status !== 0) throw new Error(`seed_scans.py failed: ${seed.stderr}`);
  const scans = JSON.parse(seed.stdout);
  for (const report of scans) await post(`${url}/api/scans/import`, report);
  const files = readdirSync(FIXTURES)
    .filter((f) => f.endsWith(".json"))
    .sort();
  for (const f of files) {
    const text = readFileSync(join(FIXTURES, f), "utf8");
    const route = Array.isArray(JSON.parse(text)) ? "/ingest/hook" : "/ingest/otlp";
    await post(`${url}${route}`, text);
  }
  const overview = await settle(url);
  const sessions = await (await fetch(`${url}/api/sessions?limit=1`)).json();
  const findings = await (await fetch(`${url}/api/findings?limit=1`)).json();
  return {
    fixtures: files.length,
    scans: scans.length,
    sessions: sessions.total,
    findings: findings.total,
    events: overview.events_captured,
    needsReview: overview.needs_review,
  };
}

/**
 * Start `python -m telltale_server.app` serving `staticDir` and load the fixtures.
 * Returns { url, port, workDir, health, loaded, stop }.
 */
export async function startRealServer({ port = 0, staticDir = STATIC_DIR, load = true } = {}) {
  const chosen = await pickPort(port);
  const workDir = mkdtempSync(join(tmpdir(), "telltale-m10-"));
  const url = `http://127.0.0.1:${chosen}`;
  const logFd = openSync(join(workDir, "server.log"), "w");
  const proc = spawn("uv", ["run", "--quiet", "python", "-m", "telltale_server.app"], {
    cwd: REPO_ROOT,
    env: {
      ...process.env,
      PYTHONWARNINGS: "ignore",
      TELLTALE__STORAGE__URL: join(workDir, "telltale.duckdb"),
      TELLTALE__SERVER__HOST: "127.0.0.1",
      TELLTALE__SERVER__PORT: String(chosen),
      TELLTALE__SERVER__STATIC_DIR: staticDir,
      TELLTALE__SERVER__REPORTS_DIR: join(workDir, "reports"),
      TELLTALE__SERVER__SSE_HEARTBEAT_S: "2",
      // M13 demo jobs: sandboxes under the throwaway dir, runs on the host (no Docker needed)
      TELLTALE__DEMO__WORK_DIR: join(workDir, "demo"),
      TELLTALE__DEMO__RUNTIME: "local",
    },
    stdio: ["ignore", logFd, logFd],
  });
  const stop = async () => {
    if (proc.exitCode !== null) return;
    proc.kill("SIGTERM");
    for (let i = 0; i < 75 && proc.exitCode === null; i++) await sleep(200);
    if (proc.exitCode === null) proc.kill("SIGKILL");
  };
  try {
    const health = await waitHealthy(url, proc);
    const loaded = load ? await loadFixtures(url) : null;
    return { url, port: chosen, workDir, health, loaded, stop };
  } catch (err) {
    await stop();
    const log = readFileSync(join(workDir, "server.log"), "utf8").slice(-2000);
    throw new Error(
      `${err instanceof Error ? err.message : String(err)}\n--- server log ---\n${log}`,
      { cause: err },
    );
  }
}

/** Production build of the dashboard into server/static (never committed). */
export function buildDashboard() {
  const res = spawnSync("npx", ["vite", "build", "--logLevel", "warn"], {
    cwd: DASHBOARD_DIR,
    stdio: "inherit",
  });
  if (res.status !== 0) throw new Error("vite build failed");
}
