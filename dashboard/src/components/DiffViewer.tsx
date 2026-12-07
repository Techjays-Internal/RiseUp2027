import { useMemo } from "react";
import { parseUnifiedDiff, type DiffLineKind } from "../diff";

const ROW: Record<DiffLineKind, string> = {
  file: "bg-slate-50 text-slate-500",
  meta: "bg-slate-50 text-slate-500",
  hunk: "bg-sky-50 text-sky-800",
  add: "bg-emerald-50 text-emerald-950",
  del: "bg-red-50 text-red-950",
  ctx: "text-slate-700",
};

const SIGN: Record<DiffLineKind, string> = {
  file: "",
  meta: "",
  hunk: "",
  add: "+",
  del: "−",
  ctx: "",
};

const SR: Partial<Record<DiffLineKind, string>> = { add: "added: ", del: "removed: " };

/** Unified diff with old/new line numbers; additions green, removals red. */
export function DiffViewer({
  file,
  diff,
  added,
  removed,
}: {
  file: string;
  diff: string;
  added?: number;
  removed?: number;
}) {
  const lines = useMemo(() => parseUnifiedDiff(diff), [diff]);
  return (
    <figure className="overflow-hidden rounded-lg border border-slate-200 bg-white">
      <figcaption className="flex items-center justify-between border-b border-slate-200 bg-slate-50 px-3 py-1.5 text-xs">
        <span className="font-mono font-medium text-slate-800">{file}</span>
        <span className="tabular-nums">
          <span className="text-emerald-700">
            +{added ?? lines.filter((l) => l.kind === "add").length}
          </span>{" "}
          <span className="text-red-700">
            −{removed ?? lines.filter((l) => l.kind === "del").length}
          </span>
        </span>
      </figcaption>
      {lines.length === 0 ? (
        <p className="px-3 py-2 text-xs text-slate-500">Empty patch.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full font-mono text-xs" aria-label={`Diff of ${file}`}>
            <tbody>
              {lines.map((l, i) => (
                <tr key={i} data-kind={l.kind} className={ROW[l.kind]}>
                  <td
                    className="w-10 select-none px-2 text-right text-slate-400"
                    aria-hidden="true"
                  >
                    {l.oldNo ?? ""}
                  </td>
                  <td
                    className="w-10 select-none px-2 text-right text-slate-400"
                    aria-hidden="true"
                  >
                    {l.newNo ?? ""}
                  </td>
                  <td className="w-4 select-none text-center" aria-hidden="true">
                    {SIGN[l.kind]}
                  </td>
                  <td className="whitespace-pre pr-3" data-testid="diff-text">
                    {SR[l.kind] && <span className="sr-only">{SR[l.kind]}</span>}
                    {l.text}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </figure>
  );
}
