// MSW handlers implementing the contract (core/api/openapi.yaml) over an in-memory MockDb.
import { http, HttpResponse } from "msw";
import type {
  DemoJobRequest,
  EndpointUpdate,
  FindingDetail,
  FindingSummary,
  ScanReport,
  ScanRequest,
  TokenGroup,
  VerdictRequest,
} from "../api/types";
import type { MockDb } from "./data";
import { emptyTelemetry, newDemoJob } from "./demo";
import { tokenRollups } from "./runtime";

// Match any origin: the dashboard calls same-origin in the browser, http://localhost in tests.
const api = (path: string) => `*/api${path}`;

export function toSummary(f: FindingDetail): FindingSummary {
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  const { readings, evidence_payload, linked_spans, ...summary } = f;
  return summary;
}

const notFound = (what: string) =>
  HttpResponse.json({ error: "not_found", detail: `${what} not found` }, { status: 404 });

const invalid = (detail: string) =>
  HttpResponse.json({ error: "invalid", detail }, { status: 422 });

export function scanSummary(r: ScanReport) {
  return {
    scan_id: r.scan_id,
    repo_id: r.repo_id,
    commit_sha: r.commit_sha,
    type: r.type,
    status: r.status,
    started_at: r.started_at,
    finished_at: r.finished_at ?? null,
    coverage_before: r.coverage_before ?? null,
    coverage_after: r.coverage_after ?? null,
    endpoints: r.endpoints?.length ?? 0,
    regression_alerts: r.regression_alerts?.length ?? 0,
  };
}

let scanSeq = 100;

export function createHandlers(db: MockDb) {
  return [
    http.get(api("/health"), () => HttpResponse.json(db.health)),
    http.get(api("/overview"), () => HttpResponse.json(db.overview)),
    http.get(api("/findings"), ({ request }) => {
      const url = new URL(request.url);
      const p = url.searchParams;
      const limit = Number(p.get("limit") ?? 50);
      const offset = Number(p.get("offset") ?? 0);
      const q = (p.get("q") ?? "").toLowerCase();
      const matches = db.findings.filter((f) => {
        if (p.get("state") && f.state !== p.get("state")) return false;
        if (p.get("sensor") && f.sensor !== p.get("sensor")) return false;
        if (p.get("severity") && f.severity !== p.get("severity")) return false;
        if (p.get("session") && f.session_id !== p.get("session")) return false;
        if (q) {
          const hay = [f.title, f.label, f.sensor, f.endpoint_name, f.session_id, f.text?.what]
            .filter(Boolean)
            .join(" ")
            .toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });
      return HttpResponse.json({
        total: matches.length,
        limit,
        offset,
        items: matches.slice(offset, offset + limit).map(toSummary),
      });
    }),
    http.get(api("/findings/:id"), ({ params }) => {
      const f = db.findings.find((x) => x.finding_id === params.id);
      return f ? HttpResponse.json(f) : notFound(`finding ${String(params.id)}`);
    }),
    http.post(api("/findings/:id/verdict"), async ({ params, request }) => {
      const f = db.findings.find((x) => x.finding_id === params.id);
      if (!f) return notFound(`finding ${String(params.id)}`);
      const body = (await request.json()) as VerdictRequest;
      if (body.verdict !== "confirmed" && body.verdict !== "false_positive") {
        return HttpResponse.json(
          { error: "invalid", detail: "verdict: must be confirmed or false_positive" },
          { status: 422 },
        );
      }
      if (f.verdict && !body.force) {
        return HttpResponse.json(
          { error: "already_decided", detail: `finding ${f.finding_id} is ${f.verdict}` },
          { status: 409 },
        );
      }
      Object.assign(f, {
        verdict: body.verdict,
        state: body.verdict,
        verdict_note: body.note ?? null,
        verdict_by: "local",
        verdict_at: new Date().toISOString(),
      });
      return HttpResponse.json(toSummary(f));
    }),
    http.get(api("/sessions"), ({ request }) => {
      const p = new URL(request.url).searchParams;
      const limit = Number(p.get("limit") ?? 50);
      const offset = Number(p.get("offset") ?? 0);
      return HttpResponse.json({
        total: db.sessions.length,
        limit,
        offset,
        items: db.sessions.slice(offset, offset + limit),
      });
    }),
    http.get(api("/sessions/:id"), ({ params }) => {
      const s = db.sessions.find((x) => x.session_id === params.id);
      if (!s) return notFound(`session ${String(params.id)}`);
      const bySensor: Record<string, number> = {};
      for (const f of db.findings.filter((x) => x.session_id === s.session_id)) {
        bySensor[f.sensor] = (bySensor[f.sensor] ?? 0) + 1;
      }
      return HttpResponse.json({
        ...s,
        estimated_tokens: s.estimated_tokens ?? 0,
        findings_by_sensor: bySensor,
      });
    }),
    http.get(api("/sessions/:id/spans"), ({ params }) => {
      const id = String(params.id);
      const roots = db.trees[id];
      return roots ? HttpResponse.json({ session_id: id, roots }) : notFound(`session ${id}`);
    }),
    http.get(api("/spans/:id/payload"), ({ params }) => {
      const p = db.payloads[String(params.id)];
      return p ? HttpResponse.json(p) : notFound(`payload for span ${String(params.id)}`);
    }),
    http.get(api("/endpoints"), ({ request }) => {
      const p = new URL(request.url).searchParams;
      const status = p.get("status");
      const repo = p.get("repo");
      return HttpResponse.json(
        db.endpoints.filter(
          (e) => (!status || e.status === status) && (!repo || e.repo_id === repo),
        ),
      );
    }),
    http.patch(api("/endpoints/:id"), async ({ params, request }) => {
      const e = db.endpoints.find((x) => x.endpoint_id === params.id);
      if (!e) return notFound(`endpoint ${String(params.id)}`);
      const body = (await request.json()) as EndpointUpdate;
      const name = (body.name ?? "").trim();
      if (!name) return invalid("name: must not be empty");
      if (name.length > 40) return invalid("name: at most 40 characters");
      Object.assign(e, {
        name,
        description: body.description ?? e.description,
        name_source: "human",
        name_locked: true,
        named_at: new Date().toISOString(),
      });
      return HttpResponse.json(e);
    }),
    http.get(api("/scans"), () => HttpResponse.json(db.scans.map(scanSummary))),
    http.get(api("/scans/:id"), ({ params }) => {
      const r = db.scans.find((x) => x.scan_id === params.id);
      return r ? HttpResponse.json(r) : notFound(`scan ${String(params.id)}`);
    }),
    http.post(api("/scans"), async ({ request }) => {
      const body = (await request.json()) as ScanRequest;
      if (body.type === "targeted") {
        if (!body.endpoint_id) return invalid("endpoint_id: required for a targeted scan");
      } else if (!body.repo_path) return invalid("repo_path: must not be empty");
      db.scanRequests.push(body);
      scanSeq += 1;
      return HttpResponse.json({ scan_id: `sc_${scanSeq}` }, { status: 202 });
    }),
    http.get(api("/demo/targets"), () =>
      HttpResponse.json(
        db.demoTargets.map((t) => ({
          ...t,
          active_job:
            Object.values(db.demoJobs).find(
              (j) => j.target === t.id && (j.status === "queued" || j.status === "running"),
            )?.job_id ?? null,
        })),
      ),
    ),
    http.post(api("/demo/jobs"), async ({ request }) => {
      const body = (await request.json()) as DemoJobRequest;
      db.demoRequests.push(body);
      if (!["instrument", "run", "all"].includes(body.action)) return invalid("action: invalid");
      if (body.target === "all") {
        if (body.action !== "all") return invalid("target 'all' needs action 'all'");
        const parent = newDemoJob(db, body);
        parent.children = db.demoTargets.map(
          (t) => newDemoJob(db, { ...body, target: t.id }, parent.job_id).job_id,
        );
        return HttpResponse.json(parent, { status: 202 });
      }
      if (!db.demoTargets.some((t) => t.id === body.target)) {
        return notFound(`demo target ${body.target}`);
      }
      const busy = Object.values(db.demoJobs).find(
        (j) => j.target === body.target && (j.status === "queued" || j.status === "running"),
      );
      if (busy) {
        return HttpResponse.json(
          {
            error: "conflict",
            detail: `target '${body.target}' already has an active job (${busy.job_id})`,
          },
          { status: 409 },
        );
      }
      return HttpResponse.json(newDemoJob(db, body), { status: 202 });
    }),
    http.get(api("/demo/jobs/:id"), ({ params }) => {
      const j = db.demoJobs[String(params.id)];
      return j ? HttpResponse.json(j) : notFound(`demo job ${String(params.id)}`);
    }),
    http.get(api("/demo/jobs/:id/telemetry"), ({ params }) => {
      const j = db.demoJobs[String(params.id)];
      if (!j) return notFound(`demo job ${String(params.id)}`);
      return HttpResponse.json({ ...emptyTelemetry(j), ...db.demoTelemetry[j.job_id] });
    }),
    http.post(api("/demo/reset"), () => {
      db.demoResets += 1;
      db.demoJobs = {};
      for (const t of db.demoTargets) t.instrumented = false;
      return HttpResponse.json({ reset: true, sandboxes_removed: [] });
    }),
    http.get(api("/tokens"), ({ request }) => {
      const p = new URL(request.url).searchParams;
      const groupBy = p.get("group_by");
      if (groupBy !== "session" && groupBy !== "endpoint" && groupBy !== "model") {
        return invalid("group_by: must be session, endpoint or model");
      }
      return HttpResponse.json(
        tokenRollups(db, groupBy as TokenGroup, p.get("since"), p.get("until")),
      );
    }),
  ];
}
