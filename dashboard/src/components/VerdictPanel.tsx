import { useState } from "react";
import { ApiError } from "../api/client";
import { useApi } from "../api/context";
import type { FindingDetail } from "../api/types";
import { formatTime, humanize } from "../format";

type Verdict = "confirmed" | "false_positive";
type Notice = { kind: "ok" | "warn" | "error"; text: string } | null;

interface Props {
  finding: FindingDetail;
  /** Replace the finding locally (optimistic update / revert). */
  onChange: (next: FindingDetail) => void;
  onReload: () => void;
}

const NOTE_MAX = 2000;

/** Confirmed / false-positive buttons. Optimistic: the state flips at once and reverts on failure. */
export function VerdictPanel({ finding, onChange, onReload }: Props) {
  const api = useApi();
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<Notice>(null);
  const [changing, setChanging] = useState(false);
  const decided = finding.verdict === "confirmed" || finding.verdict === "false_positive";

  async function decide(verdict: Verdict) {
    const before = finding;
    const force = decided && changing;
    const trimmed = note.trim();
    onChange({ ...finding, verdict, state: verdict, verdict_note: trimmed || null });
    setBusy(true);
    setNotice(null);
    try {
      const updated = await api.setVerdict(finding.finding_id, {
        verdict,
        ...(trimmed ? { note: trimmed } : {}),
        ...(force ? { force: true } : {}),
      });
      onChange({ ...before, ...updated });
      setNotice({ kind: "ok", text: `Saved as ${humanize(verdict).toLowerCase()}.` });
      setNote("");
      setChanging(false);
    } catch (err) {
      onChange(before);
      if (err instanceof ApiError && err.status === 409) {
        setNotice({
          kind: "warn",
          text: `Already decided by someone else${err.body?.detail ? ` (${err.body.detail})` : ""}. Your change was not saved.`,
        });
      } else {
        const msg = err instanceof Error ? err.message : String(err);
        setNotice({ kind: "error", text: `Could not save the verdict: ${msg}` });
      }
    } finally {
      setBusy(false);
    }
  }

  const noticeStyle = {
    ok: "border-emerald-200 bg-emerald-50 text-emerald-900",
    warn: "border-amber-300 bg-amber-50 text-amber-900",
    error: "border-red-200 bg-red-50 text-red-900",
  };

  return (
    <section
      aria-labelledby="verdict-title"
      className="rounded-lg border border-slate-200 bg-white p-4"
    >
      <h2 id="verdict-title" className="mb-2 text-sm font-semibold text-slate-900">
        Your verdict
      </h2>
      {decided && !changing ? (
        <div className="text-sm text-slate-700">
          <p>
            Marked <strong>{humanize(finding.verdict ?? "")}</strong>
            {finding.verdict_by ? ` by ${finding.verdict_by}` : ""}
            {finding.verdict_at ? ` on ${formatTime(finding.verdict_at)}` : ""}.
          </p>
          {finding.verdict_note && (
            <p className="mt-1 text-slate-600">Note: {finding.verdict_note}</p>
          )}
          <button
            type="button"
            onClick={() => setChanging(true)}
            disabled={busy}
            className="mt-2 text-sm font-medium text-indigo-700 underline disabled:opacity-50"
          >
            Change verdict
          </button>
        </div>
      ) : (
        <>
          <label className="mb-2 block text-xs font-medium text-slate-600">
            Note (optional)
            <textarea
              value={note}
              onChange={(e) => setNote(e.target.value.slice(0, NOTE_MAX))}
              rows={2}
              maxLength={NOTE_MAX}
              placeholder="Why this is or isn't a real problem"
              className="mt-1 block w-full rounded-md border border-slate-300 p-2 text-sm text-slate-900 focus-visible:outline-2 focus-visible:outline-indigo-600"
            />
          </label>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={() => decide("confirmed")}
              className="rounded-md bg-red-700 px-3 py-1.5 text-sm font-medium text-white hover:bg-red-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-red-700 disabled:opacity-60"
            >
              Confirm
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => decide("false_positive")}
              className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-800 hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600 disabled:opacity-60"
            >
              False positive
            </button>
            {changing && (
              <button
                type="button"
                onClick={() => setChanging(false)}
                className="px-2 text-sm text-slate-600 underline"
              >
                Cancel
              </button>
            )}
          </div>
        </>
      )}
      {notice && (
        <div
          role={notice.kind === "ok" ? "status" : "alert"}
          className={`mt-3 rounded-md border px-3 py-2 text-sm ${noticeStyle[notice.kind]}`}
        >
          {notice.text}
          {notice.kind === "warn" && (
            <button type="button" onClick={onReload} className="ml-2 font-medium underline">
              Show current verdict
            </button>
          )}
        </div>
      )}
    </section>
  );
}
