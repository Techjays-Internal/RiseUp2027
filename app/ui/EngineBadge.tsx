// Shows which engine produced a report. Rules-only results must not look like AI results.
export default function EngineBadge({ engine, model }: { engine: string; model?: string | null }) {
  if (engine === "claude") {
    return <span className="badge engine-ai">AI: Claude{model ? ` (${model})` : ""}</span>;
  }
  return <span className="badge engine-rules">Rules only: no AI</span>;
}
