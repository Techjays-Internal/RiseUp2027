export type Category =
  | "MATCHED"
  | "TYPO_MATCH"
  | "VALUE_MISMATCH"
  | "FILED_LATE"
  | "NOT_FILED"
  | "DUPLICATE_IN_BOOKS"
  | "MISSING_IN_BOOKS";

export interface Invoice {
  id: string;
  source: "books" | "2b" | "2b_next";
  gstin: string;
  supplier_name: string;
  invoice_no: string;
  invoice_date: string;
  taxable_value: number;
  gst_rate: number;
  itc: number;
}

export interface Supplier {
  gstin: string;
  name: string;
  contact_name: string;
  email: string;
  filing_frequency: string;
}

export interface CaseSummary {
  name: string;
  client_name: string;
  period: string;
  books: number;
  gstr2b: number;
  gstr2b_next: number;
  tests: string;
  planted: Partial<Record<Category, number>>;
}

export interface CaseDetail {
  name: string;
  client_name: string;
  client_gstin: string;
  period: string;
  tests: string;
  books: Invoice[];
  gstr2b: Invoice[];
  gstr2b_next: Invoice[];
  suppliers: Supplier[];
}

export interface Decision {
  row_id: string;
  category: Category;
  linked_id: string | null;
  note: string;
  decided_by: "code" | "agent";
}

export interface EmailDraft {
  gstin: string;
  to: string;
  subject: string;
  body: string;
  row_ids: string[];
}

export interface Summary {
  books_itc: number;
  claim_now: number;
  at_risk: number;
  claim_next_period: number;
  not_claimable: number;
  unrecorded_in_books: number;
  undecided: number;
}

export interface Metrics {
  llm_calls: number;
  tool_calls: number;
  tool_errors: number;
  prompt_tokens: number;
  completion_tokens: number;
  llm_latency_ms: number;
  wall_ms: number;
}

export interface RunResult {
  run_id: string;
  case: string;
  engine: string;
  model: string;
  stop_reason: string;
  error: string | null;
  final_message: string;
  summary: Summary;
  decisions: Record<string, Decision>;
  open_rows: string[];
  emails: Record<string, EmailDraft>;
  metrics: Metrics;
  trace: string;
  run_dir: string;
}

export interface Grade {
  case: string;
  passed: boolean;
  checks: Record<string, boolean>;
  row_accuracy: number;
  wrong_rows: { row: string; expected: string; got: string }[];
}

export interface TraceEvent {
  t_ms: number;
  step: number;
  type: string;
  [key: string]: unknown;
}

export interface Health {
  llm_base_url: string;
  model: string;
  reachable: boolean;
  detail: string;
}

export interface EvalSet {
  label: string;
  overall: {
    engine: string;
    model: string;
    when: string;
    cases: number;
    passed: number;
    row_accuracy: number;
    avg_llm_calls: number;
    avg_tokens: number;
    avg_seconds: number;
    disabled_tools?: string[];
  };
  cases: { case: string; passed: boolean; row_accuracy: number; checks: Record<string, boolean>; metrics: Partial<Metrics> }[];
}

export interface RunDone {
  status: "done" | "error";
  result: RunResult | null;
  grade: Grade | null;
  error: string | null;
}
