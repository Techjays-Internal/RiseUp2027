import type { Payload, Reading } from "../api/types";
import { evidenceRanges, highlightSegments, payloadText, type PayloadField } from "../evidence";
import { formatInt } from "../format";

const FIELDS: { field: PayloadField; label: string }[] = [
  { field: "input", label: "Input (redacted)" },
  { field: "output", label: "Output (redacted)" },
];

/** The redacted payload with each reading's evidence span highlighted at its exact offsets. */
export function EvidenceView({
  payload,
  readings,
}: {
  payload: Payload | null | undefined;
  readings: Reading[];
}) {
  if (!payload) {
    return (
      <p className="text-sm text-slate-600">
        The payload for this finding was not retained, so there is no evidence text to show.
      </p>
    );
  }
  const blocks = FIELDS.map(({ field, label }) => ({
    field,
    label,
    text: payloadText(payload, field),
    ranges: evidenceRanges(readings, field),
  })).filter((b) => b.text !== null && b.text !== "");
  if (blocks.length === 0) {
    return <p className="text-sm text-slate-600">The retained payload is empty.</p>;
  }
  return (
    <div className="space-y-3">
      {blocks.map((b) => (
        <div key={b.field}>
          <h3 className="mb-1 text-xs font-medium uppercase tracking-wide text-slate-500">
            {b.label}
          </h3>
          <pre
            data-testid={`payload-${b.field}`}
            className="max-h-80 overflow-auto whitespace-pre-wrap break-words rounded-md border border-slate-200 bg-slate-50 p-3 font-mono text-xs leading-relaxed text-slate-800"
          >
            {highlightSegments(b.text ?? "", b.ranges).map((seg) =>
              seg.highlight ? (
                <mark
                  key={seg.start}
                  data-start={seg.start}
                  data-end={seg.end}
                  className="rounded bg-amber-200 px-0.5 text-slate-900 ring-1 ring-amber-400"
                >
                  <span className="sr-only">Evidence: </span>
                  {seg.text}
                </mark>
              ) : (
                <span key={seg.start}>{seg.text}</span>
              ),
            )}
          </pre>
        </div>
      ))}
      <p className="text-xs text-slate-500">
        {formatInt(payload.size_bytes ?? null)} bytes{payload.truncated ? ", truncated" : ""}.
        Secrets are shown as placeholders; Telltale never stores their values.
      </p>
    </div>
  );
}
