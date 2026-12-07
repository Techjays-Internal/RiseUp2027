"use client";

import { useActionState, useEffect, useState } from "react";
import { runAnalysisAction, type ActionState } from "@/app/actions";

// The server does the work in one request, so the stages below are timed estimates, not live progress.
const STAGES = [
  { from: 0, label: "Reading the sales documents" },
  { from: 6, label: "Finding every promise" },
  { from: 22, label: "Judging each promise against the reference" },
  { from: 45, label: "Still working. Large deals take longer" },
];

export default function RunButton({ dealId }: { dealId: string }) {
  const [state, formAction, pending] = useActionState<ActionState, FormData>(runAnalysisAction, {});
  const [seconds, setSeconds] = useState(0);

  useEffect(() => {
    if (!pending) {
      setSeconds(0);
      return;
    }
    const started = Date.now();
    const timer = setInterval(() => setSeconds(Math.floor((Date.now() - started) / 1000)), 500);
    return () => clearInterval(timer);
  }, [pending]);

  const stage = [...STAGES].reverse().find((s) => seconds >= s.from) ?? STAGES[0];

  return (
    <form action={formAction}>
      <input type="hidden" name="dealId" value={dealId} />
      <button className="btn" type="submit" disabled={pending}>
        {pending ? "Analysing…" : "Run gap analysis"}
      </button>

      {pending && (
        <div className="progress-wrap" role="status" aria-live="polite">
          <div className="progress-label">
            {stage.label}… <span className="muted">{seconds}s</span>
          </div>
          <div className="bar indeterminate"><span /></div>
          <p className="hint">Keep this page open. Stage names are estimates; the bar shows that work is still running.</p>
        </div>
      )}

      {state.error && <p className="error">{state.error}</p>}
    </form>
  );
}
