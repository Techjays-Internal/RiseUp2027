"use server";

import { createHash } from "node:crypto";
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { revalidatePath } from "next/cache";
import { signIn, signOut, requireUser } from "@/auth";
import { sql } from "@/lib/db";
import { categoryConfig, reality, realityVersion } from "@/lib/config";

// Errors are returned as values, not thrown: production hides the text of thrown server-action errors.
export type ActionState = { error?: string; ok?: boolean };

type IncomingDoc = { name: string; kind: string; text: string };

const KINDS = ["sales", "delivery"];
const STATUSES = ["covered", "ambiguous", "unsupported", "conflict", "unverified"];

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

function message(e: unknown): string {
  return e instanceof Error ? e.message : "Something went wrong. Try again.";
}

export async function signInWithGoogle() {
  await signIn("google", { redirectTo: "/" });
}

export async function signOutUser() {
  await signOut({ redirectTo: "/" });
}

// ---------------------------------------------------------------- create deal

async function createDealCore(formData: FormData): Promise<string> {
  await requireUser();

  const alias = String(formData.get("alias") ?? "").trim().toLowerCase();
  if (!/^[a-z0-9_-]{2,60}$/.test(alias)) {
    throw new Error("Deal name must be 2 to 60 characters: letters, numbers, dash or underscore.");
  }

  let docs: IncomingDoc[];
  try {
    docs = JSON.parse(String(formData.get("docs") ?? "[]"));
  } catch {
    throw new Error("The documents could not be read. Remove them and upload again.");
  }
  docs = docs.filter((d) => d && typeof d.name === "string" && typeof d.text === "string" && d.text.trim());
  docs = docs.map((d) => ({ ...d, kind: KINDS.includes(d.kind) ? d.kind : "sales" }));
  if (!docs.some((d) => d.kind === "sales")) {
    throw new Error("Add at least one sales document (pitch, RFP, SOW or notes).");
  }

  const rows = (await sql()`INSERT INTO deals (alias) VALUES (${alias})
                            ON CONFLICT (alias) DO NOTHING RETURNING id`) as { id: string }[];
  if (rows.length === 0) throw new Error(`A deal named "${alias}" already exists. Choose another name.`);
  const dealId = rows[0].id;

  await sql().transaction(
    docs.map((d) => {
      const sha = createHash("sha256").update(d.text, "utf8").digest("hex");
      return sql()`INSERT INTO documents (deal_id, name, kind, body, body_sha256)
                   VALUES (${dealId}, ${d.name}, ${d.kind}, ${d.text}, ${sha})
                   ON CONFLICT DO NOTHING`;
    }),
  );
  return dealId;
}

export async function createDealAction(_prev: ActionState, formData: FormData): Promise<ActionState> {
  let dealId: string;
  try {
    dealId = await createDealCore(formData);
  } catch (e) {
    return { error: message(e) };
  }
  redirect(`/deals/${dealId}`);
}

// ---------------------------------------------------------------- run analysis

async function runAnalysisCore(dealId: string): Promise<string> {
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
  if (docs.length === 0) throw new Error("Add at least one sales document before running the analysis.");

  const secret = process.env.ANALYSE_SECRET ?? "";
  if (!secret) {
    throw new Error("ANALYSE_SECRET is missing in Vercel. Add it under Settings, Environment Variables, then redeploy.");
  }

  const h = await headers();
  const host = h.get("host");
  const proto = h.get("x-forwarded-proto") ?? (host?.startsWith("localhost") ? "http" : "https");

  let res: Response;
  try {
    res = await fetch(`${proto}://${host}/api/analyse`, {
      method: "POST",
      headers: { "content-type": "application/json", "x-analyse-secret": secret },
      body: JSON.stringify({
        docs: docs.map((d) => ({ name: d.name, text: d.body })),
        categories: categoryConfig,
        reality: { ...reality, architecture: architecture || undefined },
      }),
      cache: "no-store",
    });
  } catch {
    throw new Error("The analysis service could not be reached. Try again in a minute.");
  }
  const result = (await res.json().catch(() => ({ error: "Unreadable reply from the analysis service." }))) as AnalysisResult;
  if (!res.ok || result.error) throw new Error(result.error ?? `Analysis failed (${res.status}).`);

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
  return runId;
}

export async function runAnalysisAction(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const dealId = String(formData.get("dealId") ?? "");
  let runId: string;
  try {
    runId = await runAnalysisCore(dealId);
  } catch (e) {
    return { error: message(e) };
  }
  redirect(`/deals/${dealId}/runs/${runId}`);
}

// ---------------------------------------------------------------- human decision

export async function saveReviewAction(_prev: ActionState, formData: FormData): Promise<ActionState> {
  try {
    const reviewer = await requireUser();
    const dealId = String(formData.get("dealId") ?? "");
    const runId = String(formData.get("runId") ?? "");
    const commitmentId = String(formData.get("commitmentId") ?? "");
    const finalStatus = String(formData.get("finalStatus") ?? "");
    const note = String(formData.get("note") ?? "").trim().slice(0, 1000) || null;

    if (!STATUSES.includes(finalStatus)) return { error: "Choose a status before saving." };

    const inserted = (await sql()`INSERT INTO reviews (commitment_id, reviewer, final_status, note)
                 SELECT c.id, ${reviewer}, ${finalStatus}, ${note}
                 FROM commitments c WHERE c.id = ${commitmentId} AND c.run_id = ${runId}
                 RETURNING id`) as { id: string }[];
    if (inserted.length === 0) return { error: "That promise is not part of this report." };

    revalidatePath(`/deals/${dealId}/runs/${runId}`);
    return { ok: true };
  } catch (e) {
    return { error: message(e) };
  }
}
