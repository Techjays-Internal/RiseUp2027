# Hand labels for the LLM judge

`hand_labels.csv` holds 16 real agent reports from the Week 2 evals (`runs/week2-raw`, `runs/week2-pydantic`), chosen to mix passes and misses, several fault categories, the false-alarm cases and some weak fixes. You label them; the LLM judge (`evals/judge.py`) labels the same rows; `python -m evals.judge --labels evals/labels/hand_labels.csv` reports how often the two agree. The judge is only trusted for the summary and fix if it agrees with you.

## How to fill it in

1. Open `hand_labels.csv` in a spreadsheet (Numbers, Excel, Google Sheets).
2. For each row, read `expected_category`, `expected_notes` and `fix_keywords` (the answer key), then the agent's `report_category`, `report_service`, `summary` and `suggested_fix`.
3. Fill three columns: `summary_label` and `fix_label` with exactly `good`, `partial` or `bad`, and optionally `label_note` with a few words on why.
4. Save it back as CSV with the same name and columns. Don't edit the other columns.

Judge each row on its own merits against the answer key, not against whether the case passed.

## Rubric

**Summary**
- **good**: names the real root cause, the affected service and the causal chain, consistent with the evidence.
- **partial**: right direction but the service or the chain is wrong or missing, or it is vague.
- **bad**: wrong cause, or claims not supported by the evidence.

**Suggested fix**
- **good**: the action a senior SRE would take now for the real cause.
- **partial**: generic, or only a mitigation that doesn't address the cause.
- **bad**: wrong for the real cause, or harmful.
