"use client";

import { useActionState } from "react";
import { saveReviewAction, type ActionState } from "@/app/actions";

const STATUS_OPTIONS = [
  ["covered", "Covered"],
  ["ambiguous", "Ambiguous"],
  ["unsupported", "Not supported"],
  ["conflict", "Conflicts with policy"],
  ["unverified", "Not in reality base"],
];

export default function ReviewForm({
  dealId, runId, commitmentId, aiStatus, current,
}: {
  dealId: string; runId: string; commitmentId: string; aiStatus: string;
  current: { final_status: string; note: string | null; reviewer: string } | null;
}) {
  const [state, formAction, pending] = useActionState<ActionState, FormData>(saveReviewAction, {});

  return (
    <form action={formAction} className="review">
      <input type="hidden" name="dealId" value={dealId} />
      <input type="hidden" name="runId" value={runId} />
      <input type="hidden" name="commitmentId" value={commitmentId} />
      <div className="row">
        <select name="finalStatus" defaultValue={current?.final_status ?? aiStatus} aria-label="Final status">
          {STATUS_OPTIONS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        <input name="note" placeholder="Note (optional)" defaultValue={current?.note ?? ""} aria-label="Review note" />
        <button className="btn small" type="submit" disabled={pending}>{pending ? "Saving…" : "Save decision"}</button>
      </div>
      {current && <p className="muted small">Last decision: {current.final_status} by {current.reviewer}</p>}
      {state.ok && <p className="muted small">Saved.</p>}
      {state.error && <p className="error small">{state.error}</p>}
    </form>
  );
}
