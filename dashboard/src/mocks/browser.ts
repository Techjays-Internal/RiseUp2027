// Dev-only (vite --mode mock): MSW service worker with the demo seed and a simulated SSE stream.
import { sse } from "msw";
import { setupWorker } from "msw/browser";
import type { FindingDetail } from "../api/types";
import { createMockDb } from "./data";
import { createHandlers, toSummary } from "./handlers";

const LIVE_FINDING_AFTER_MS = 8000;
const HEARTBEAT_MS = 15000;

export async function startMockWorker() {
  const db = createMockDb("demo");
  let seq = 0;
  type Events = { message: string; heartbeat: string; "finding.new": string };
  const stream = sse<Events>("*/api/stream", ({ client, request }) => {
    const send = (type: "heartbeat" | "finding.new", data: object) => {
      seq += 1;
      client.send({ id: String(seq), event: type, data: JSON.stringify({ type, seq, ...data }) });
    };
    const heartbeat = setInterval(() => send("heartbeat", {}), HEARTBEAT_MS);
    const live = setTimeout(() => {
      if (db.findings.some((f) => f.finding_id === "fd_live1")) return;
      const finding: FindingDetail = {
        finding_id: "fd_live1",
        sensor: "secret_leak",
        label: "secret.github_token",
        group_key: "secret_leak|ep_7f134b|secret.github_token|1d2e3f4a",
        session_id: "t-research",
        endpoint_id: "ep_7f134b",
        endpoint_name: "researcher › http_post",
        severity: "high",
        confidence: 0.99,
        state: "needs_review",
        occurrences: 1,
        step: 5,
        title: "Credential sent to an outside host",
        created_at: new Date().toISOString(),
        fallback: false,
        text: {
          what: "A GitHub token was sent in an HTTP request body",
          why: "The token leaves your machine and grants repository access to whoever receives it",
          where: "researcher › http_post, session t-research, step 5",
          what_to_do: "Revoke the token and keep credentials out of tool arguments",
        },
        readings: [],
        evidence_payload: null,
        linked_spans: [],
      };
      db.findings.unshift(finding);
      db.overview.needs_review += 1;
      db.overview.findings_open += 1;
      db.overview.findings_by_sensor.secret_leak =
        (db.overview.findings_by_sensor.secret_leak ?? 0) + 1;
      send("finding.new", { finding: toSummary(finding) });
    }, LIVE_FINDING_AFTER_MS);
    request.signal.addEventListener("abort", () => {
      clearInterval(heartbeat);
      clearTimeout(live);
    });
  });
  const worker = setupWorker(...createHandlers(db), stream);
  await worker.start({ onUnhandledFrame: "bypass", quiet: true });
}
