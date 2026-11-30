import type { ChatResult } from "../types";

export function makeResult(answer: Partial<ChatResult["answer"]> = {}, extra: Partial<ChatResult> = {}): ChatResult {
  return {
    run_id: "run1",
    thread_id: "thread1",
    stop_reason: "answered",
    tools_called: ["find_medicine", "find_generic", "check_interactions"],
    usage: { model_calls: 3, tool_calls: 9, input_tokens: 19000, output_tokens: 2400, latency_ms: 24100 },
    trace_path: "traces/run1.jsonl",
    answer: {
      verdict: "urgent_review",
      medicines: [
        { input_name: "Telma 40", identified: true, salt: "telmisartan", strength: "40 mg",
          generic_available: true, brand_monthly_inr: 270, generic_monthly_inr: 72 },
        { input_name: "Ecosprin 75", identified: true, salt: "aspirin", strength: "75 mg",
          generic_available: true, brand_monthly_inr: 15, generic_monthly_inr: 9 },
        { input_name: "Brufen 400", identified: true, salt: "ibuprofen", strength: "400 mg",
          generic_available: true, brand_monthly_inr: 30, generic_monthly_inr: 16 },
      ],
      interactions: [
        { salts: ["aspirin", "ibuprofen"], severity: "major", explanation: "Higher bleeding risk." },
      ],
      message: "Please call the doctor before the next dose. Please show this list to the doctor before changing anything.",
      ...answer,
    },
    ...extra,
  };
}
