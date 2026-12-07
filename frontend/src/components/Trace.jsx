import { seconds } from "../format.js";

export const TOOL_NAMES = {
  get_forecast: "Read the forecast",
  get_past_errors: "Checked recent forecast errors",
  find_similar_days: "Found similar past days",
};

export function describeStep(event) {
  if (event.event === "model_call") {
    const asked = (event.tool_calls || []).map((c) => c.name).join(", ");
    return {
      title: `Model turn ${event.turn}`,
      detail: asked ? `asked for ${asked}` : "wrote the answer",
      ms: event.latency_ms,
    };
  }
  if (event.event === "tool_call") {
    const input = Object.entries(event.input || {}).map(([k, v]) => `${k} ${v}`).join(", ");
    return {
      title: TOOL_NAMES[event.name] || event.name,
      detail: event.is_error ? `failed: ${event.result?.error ?? "error"}` : input,
      ms: event.latency_ms,
      error: event.is_error,
    };
  }
  if (event.event === "guardrail") return { title: "Safety check", detail: event.note, guard: true };
  if (event.event === "repair") return { title: "Asked the model to fix its answer", detail: event.problem };
  return null;
}

// The steps of one run, in order, from the saved JSONL trace.
export default function Trace({ trace }) {
  const steps = trace.map(describeStep).filter(Boolean);
  if (steps.length === 0) return null;
  return (
    <details className="trace">
      <summary>How it got there ({steps.length === 1 ? "1 step" : `${steps.length} steps`})</summary>
      <ol>
        {steps.map((step, i) => (
          <li key={i} className={step.error ? "error" : step.guard ? "guard" : undefined}>
            <span className="step-title">{step.title}</span>
            <span className="step-detail">{step.detail}</span>
            {step.ms != null && <span className="step-ms">{seconds(step.ms)}</span>}
          </li>
        ))}
      </ol>
    </details>
  );
}
