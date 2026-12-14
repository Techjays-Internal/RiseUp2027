import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { listCasesOptions } from "../api/@tanstack/react-query.gen";
import type { CaseSummary, StartComparisonRequest } from "../api/types.gen";
import { person } from "./derive";

// What each letter of the golden set tests.
const BEHAVIOURS: Record<string, string> = {
  A: "Hidden constraint",
  B: "Nothing needed",
  C: "Superseded fact",
  D: "Nothing to find",
  E: "Conflicting data",
};

type Props = {
  busy: boolean;
  onRun: (request: StartComparisonRequest) => void;
};

export function TriggerBar({ busy, onRun }: Props) {
  const cases = useQuery(listCasesOptions());
  const [caseId, setCaseId] = useState<string | null>(null);
  const [trigger, setTrigger] = useState("");
  const [goal, setGoal] = useState("");
  const [asOf, setAsOf] = useState("");

  const list = cases.data ?? [];
  const chosen = list.find((item) => item.case_id === caseId) ?? null;
  const groups = groupByBehaviour(list);
  const ready = chosen !== null || trigger.trim() !== "";

  const run = () => {
    if (chosen) {
      onRun({ case_id: chosen.case_id });
    } else {
      onRun({ trigger, goal: goal || null, as_of: asOf || null });
    }
  };

  return (
    <section className="trigger-bar" aria-label="Choose a trigger">
      <div className="case-groups">
        {groups.map(([letter, items]) => (
          <fieldset key={letter} className="case-group">
            <legend>{BEHAVIOURS[letter] ?? letter}</legend>
            {items.map((item) => (
              <button
                key={item.case_id}
                type="button"
                className="case-chip"
                aria-pressed={item.case_id === caseId}
                title={item.subject}
                onClick={() =>
                  setCaseId(item.case_id === caseId ? null : item.case_id)
                }
              >
                {item.case_id}
              </button>
            ))}
          </fieldset>
        ))}
        {cases.isError && (
          <p className="problem" role="alert">
            The cases could not be loaded. Is the API running?
          </p>
        )}
      </div>

      {chosen ? (
        <p className="case-summary">
          <strong>{chosen.subject || chosen.trigger_id}</strong> from{" "}
          {person(chosen.sender)}. {chosen.goal}
        </p>
      ) : (
        <div className="own-trigger">
          <label>
            Or a trigger of your own
            <input
              value={trigger}
              onChange={(event) => setTrigger(event.target.value)}
              placeholder="A message id such as m-80a445803f, or free text"
            />
          </label>
          <label>
            Goal
            <input
              value={goal}
              onChange={(event) => setGoal(event.target.value)}
              placeholder="What the brief is for (optional)"
            />
          </label>
          <label>
            Only mail before
            <input
              value={asOf}
              onChange={(event) => setAsOf(event.target.value)}
              placeholder="2002-06-10T00:00:00Z (optional)"
            />
          </label>
        </div>
      )}

      <button
        type="button"
        className="run"
        disabled={busy || !ready}
        onClick={run}
      >
        {busy ? "Running both agents" : "Run both agents"}
      </button>
    </section>
  );
}

function groupByBehaviour(list: CaseSummary[]): [string, CaseSummary[]][] {
  const groups = new Map<string, CaseSummary[]>();
  for (const item of list) {
    groups.set(item.behaviour, [...(groups.get(item.behaviour) ?? []), item]);
  }
  return [...groups.entries()];
}
