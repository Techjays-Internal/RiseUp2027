"use server";

import { createHash } from "node:crypto";
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { signIn, signOut, requireUser } from "@/auth";
import { sql } from "@/lib/db";
import { categoryConfig, reality, realityVersion } from "@/lib/config";

type IncomingDoc = { name: string; kind: string; text: string };

const KINDS = ["sales", "delivery"];
// Sales side: scanned for promises. Delivery side: given to the assessment step.

type Commitment = {
  id: string;
  text: string;
  source_doc: string;
  source_quote: string | null;
  category: string;
  is_measurable: boolean;
  in_sow: boolean;
  status: string;
  reality_ref: string | null;
  rationale: string | null;
  question_for_delivery: string | null;
  safer_wording: string | null;
};

type AnalysisResult = {
  engine: "claude" | "offline";
  model: string | null;
  counts: Record<string, number>;
  totals: { commitments: number; high_risk: number; needs_review: number };
  readiness_pct: number;
  commitments: Commitment[];
  error?: string;
};

const STATUSES = ["covered", "ambiguous", "unsupported", "conflict", "unverified"];

export async function signInWithGoogle() {
  await signIn("google", { redirectTo: "/" });
}

export async function signOutUser() {
  await signOut({ redirectTo: "/" });
}

export async function createDeal(formData: FormData) {
  await requireUser();

  const alias = String(formData.get("alias") ?? "").trim().toLowerCase();
  if (!/^[a-z0-9_-]{2,60}$/.test(alias)) {
    throw new Error("Deal name must be 2 to 60 characters: letters, numbers, dash or underscore.");
  }

  let docs: IncomingDoc[];
  try {
    docs = JSON.parse(String(formData.get("docs") ?? "[]"));
  } catch {
    throw new Error("Documents could not be read. Try uploading them again.");
  }
  docs = docs.filter((d) => d && typeof d.name === "string" && typeof d.text === "string" && d.text.trim());
  docs = docs.map((d) => ({ ...d, kind: KINDS.includes(d.kind) ? d.kind : "sales" }));
  if (!docs.some((d) => d.kind === "sales")) throw new Error("Add at least one sales document (pitch, RFP, SOW or notes).");

  const rows = (await sql()`INSERT INTO deals (alias) VALUES (${alias})
                            ON CONFLICT (alias) DO NOTHING RETURNING id`) as { id: string }[];
  if (rows.length === 0) throw new Error(`A deal named "${alias}" already exists.`);
  const dealId = rows[0].id;

  await sql().transaction(
    docs.map((d) => {
      const sha = createHash("sha256").update(d.text, "utf8").digest("hex");
      return sql()`INSERT INTO documents (deal_id, name, kind, body, body_sha256)
                   VALUES (${dealId}, ${d.name}, ${d.kind}, ${d.text}, ${sha})
                   ON CONFLICT DO NOTHING`;
    }),
  );

  redirect(`/deals/${dealId}`);
}

export async function runAnalysis(dealId: string) {
  const user = await requireUser();

  const all = (await sql()`SELECT DISTINCT ON (name) name, kind, body FROM documents
                           WHERE deal_id = ${dealId} ORDER BY name, uploaded_at DESC`) as {
    name: string;
    kind: string;
    body: string;
  }[];
  const docs = all.filter((d) => d.kind === "sales");
  const architecture = all
    .filter((d) => d.kind === "delivery")
    .map((d) => `=== ${d.name} ===\n${d.body}`)
    .join("\n\n");
  if (docs.length === 0) throw new Error("Add at least one sales document (pitch, RFP, SOW or notes).");

  const h = await headers();
  const host = h.get("host");
  const proto = h.get("x-forwarded-proto") ?? (host?.startsWith("localhost") ? "http" : "https");
  const secret = process.env.ANALYSE_SECRET ?? "";
  if (!secret) throw new Error("ANALYSE_SECRET is not set on the server.");

  const res = await fetch(`${proto}://${host}/api/analyse`, {
    method: "POST",
    headers: { "content-type": "application/json", "x-analyse-secret": secret },
    body: JSON.stringify({
      docs: docs.map((d) => ({ name: d.name, text: d.body })),
      categories: categoryConfig,
      reality: { ...reality, architecture: architecture || undefined },
    }),
    cache: "no-store",
  });
  const result = (await res.json()) as AnalysisResult;
  if (!res.ok || result.error) throw new Error(result.error ?? `Analysis failed (${res.status})`);

  const rv = JSON.stringify(reality);
  await sql()`INSERT INTO reality_versions (version, content, owner)
              VALUES (${realityVersion}, ${rv}::jsonb, ${user})
              ON CONFLICT (version) DO NOTHING`;

  const runRows = (await sql()`INSERT INTO runs
      (deal_id, reality_version, engine, backend, model, finished_at,
       commitment_count, high_risk_count, needs_review_count, readiness_pct)
    VALUES (${dealId}, ${realityVersion}, ${result.engine},
            ${result.engine === "claude" ? "anthropic" : null}, ${result.model}, now(),
            ${result.totals.commitments}, ${result.totals.high_risk}, ${result.totals.needs_review},
            ${result.readiness_pct})
    RETURNING id`) as { id: string }[];
  const runId = runRows[0].id;

  const writes = [];
  for (const c of result.commitments) {
    const status = STATUSES.includes(c.status) ? c.status : "unverified";
    writes.push(
      sql()`INSERT INTO commitments
              (run_id, code, text, source_document, source_quote, category, is_measurable, in_sow)
            VALUES (${runId}, ${c.id}, ${c.text}, ${c.source_doc}, ${c.source_quote},
                    ${c.category}, ${c.is_measurable}, ${c.in_sow})`,
      sql()`INSERT INTO assessments
              (commitment_id, status, reality_ref, rationale, question_for_delivery, safer_wording)
            VALUES ((SELECT id FROM commitments WHERE run_id = ${runId} AND code = ${c.id}),
                    ${status}, ${c.reality_ref}, ${c.rationale},
                    ${c.question_for_delivery}, ${c.safer_wording})`,
    );
  }
  if (writes.length) await sql().transaction(writes);

  redirect(`/deals/${dealId}/runs/${runId}`);
}
