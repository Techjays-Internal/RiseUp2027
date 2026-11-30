export type Verdict = "ok" | "caution" | "urgent_review" | "refuse" | "out_of_scope" | "incomplete";

export interface Medicine {
  input_name: string;
  identified: boolean;
  brand?: string | null;
  salt?: string | null;
  strength?: string | null;
  form?: string | null;
  generic_available?: boolean;
  generic_code?: string | null;
  brand_monthly_inr?: number | null;
  generic_monthly_inr?: number | null;
}

export interface Interaction {
  salts: string[];
  severity: "major" | "moderate";
  explanation: string;
}

export interface ChatResult {
  run_id: string;
  thread_id: string;
  stop_reason: string;
  tools_called: string[];
  answer: {
    verdict: Verdict;
    medicines: Medicine[];
    interactions: Interaction[];
    message: string;
  };
  usage: {
    model_calls: number;
    tool_calls: number;
    input_tokens: number;
    output_tokens: number;
    latency_ms: number;
  };
  trace_path: string;
}
