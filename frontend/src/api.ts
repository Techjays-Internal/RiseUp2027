export type Status = "ready_to_submit" | "needs_more_info" | "route_to_clinician" | "no_auth_required";
export type CriterionStatus = "met" | "not_met" | "not_applicable" | "insufficient_evidence";
export type RunState = "running" | "awaiting_review" | "completed" | "error" | "stopped" | "orphaned" | "unknown";
export type Decision = "sign_off" | "return_for_info" | "decline_to_submit";

export interface AppConfig {
  configured: boolean;
  model: string | null;
  endpoint: string;
  max_steps: number;
  nodes: string[];
  checks: string[];
}

export interface Patient { id: string; name: string; dob: string; sex: string }
export interface Order {
  id: string; cpt: string; description: string; date: string; ordering_clinician: string; reason: string;
}

export interface RunSummary {
  run_id: string; case_id: string; started_ms: number; state: RunState;
  status: Status | null; decision: Decision | null; tokens_in: number; tokens_out: number;
  cost_usd: number | null;
}

export interface CaseListItem {
  case_id: string; title: string; patient: Patient; order: Order; insurer: string; insurer_name: string;
  expected_status: Status | null; latest_run: RunSummary | null; run_count: number;
}

export type ChartRecord = Record<string, unknown> & { id: string };
export interface Note { id: string; date: string; title: string; author: string; text: string }

export interface Bundle {
  case_id: string; title: string; patient: Patient; coverage: { insurer: string; member_id: string };
  order: Order; conditions: ChartRecord[]; procedures: ChartRecord[]; medications: ChartRecord[];
  observations: ChartRecord[]; imaging: ChartRecord[]; encounters: ChartRecord[]; notes: Note[];
}

export interface Expected {
  case_id: string; insurer: string; expected_status: Status; must_flag: string[];
  red_flag_path: boolean; must_call: string[]; must_not_call: string[];
}

export interface CaseDetail { bundle: Bundle; expected: Expected | null; runs: RunSummary[] }

export interface CitedRecord { id: string; kind: string; summary: string }
export interface PacketCriterion {
  id: string; title: string; text: string; status: CriterionStatus; rationale: string;
  evidence: CitedRecord[]; guardrail_notes: string[];
}
export interface Packet {
  case_id: string; run_id: string; patient: Patient; insurer: string; insurer_name: string; order: Order;
  auth_required: boolean; auth_reason: string; status: Status; status_reason: string;
  criteria: PacketCriterion[]; missing_items: { code: string; label: string; criterion: string | null }[];
  red_flag: { present: boolean; kind: string | null; evidence_ids: string[] };
  summary: string; evidence_steps: number; evidence_incomplete: boolean; tools_called: string[];
}

export interface TraceEvent {
  run_id: string; step: number; type: string; ts: string; node?: string; tool?: string;
  args?: Record<string, unknown>; result_preview?: string; tokens_in?: number; tokens_out?: number;
  cost_usd?: number | null; latency_ms?: number; message?: string; error?: string | boolean; tool_calls_requested?: string[];
  output_preview?: string; [k: string]: unknown;
}

export interface RunDetail extends RunSummary {
  packet: Packet | null;
  clinician_review: { decision: Decision; reviewer: string; note: string; at: string } | null;
  evidence: CitedRecord[];
  trace: TraceEvent[];
  error: string | null;
}

export interface EvalResult {
  case_id: string; run_id: string; expected_status: Status; status: Status | null; passed: boolean;
  checks: Record<string, boolean>; reasons: string[]; tools_called: string[]; model_calls: number;
  tokens_in: number; tokens_out: number; latency_ms: number; error: string | null;
  cost_usd?: number | null; categories?: string[];
  repeat?: number; split?: string | null; legacy_passed?: boolean;
  dimensions?: Record<string, { passed: boolean | null; reasons: string[] }>;
}
export interface DimensionScore { mean: number; min: number; max: number; per_run: number[]; graded: number }
export interface EvalSummary {
  started_at: string; model: string; endpoint: string; max_steps: number; passed: number; total: number;
  tokens_in: number; tokens_out: number; avg_latency_ms: number; results: EvalResult[];
  cost_usd?: number | null; avg_cost_usd?: number | null; failure_categories?: Record<string, number>;
  label?: string; split?: string | null; repeats?: number; cases?: number; flaky?: string[];
  judge_model?: string | null; dimensions?: Record<string, DimensionScore>;
}
export interface EvalProgress { running: boolean; done: EvalResult[]; total: number; error: string | null }

export interface Policy {
  service_name: string;
  missing_items: Record<string, string>;
  procedures: Record<string, string>;
  insurers: Record<string, {
    name: string; auth_required_cpt: string[]; conservative_therapy_weeks: number;
    therapy_window_months: number; imaging_lookback_months: number;
  }>;
  criteria_by_insurer: Record<string, { id: string; title: string; text: string; evidence_hint: string }[]>;
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch { /* not JSON */ }
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return res.json() as Promise<T>;
}

export const api = {
  config: () => req<AppConfig>("/api/config"),
  policy: () => req<Policy>("/api/policy"),
  cases: () => req<CaseListItem[]>("/api/cases"),
  caseDetail: (id: string) => req<CaseDetail>(`/api/cases/${id}`),
  startRun: (case_id: string) => req<{ run_id: string }>("/api/runs", { method: "POST", body: JSON.stringify({ case_id }) }),
  run: (id: string) => req<RunDetail>(`/api/runs/${id}`),
  evidence: (runId: string, evId: string) =>
    req<{ id: string; kind: string; summary: string; content: unknown }>(`/api/runs/${runId}/evidence/${evId}`),
  review: (id: string, body: { decision: Decision; note: string; reviewer: string }) =>
    req(`/api/runs/${id}/review`, { method: "POST", body: JSON.stringify(body) }),
  startEvals: (case_ids?: string[]) =>
    req<{ total: number }>("/api/evals", { method: "POST", body: JSON.stringify({ case_ids: case_ids ?? null }) }),
  evalsCurrent: () => req<EvalProgress>("/api/evals/current"),
  evalsLatest: () => req<EvalSummary | null>("/api/evals/latest"),
};
