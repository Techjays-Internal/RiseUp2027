# Human labels for the explanation judge

The LLM judge (evals/judge.py) is only trustworthy if it agrees with a person. **A human labels; never the model.**
Labelling with Claude or any LLM defeats the purpose: the number would measure model-vs-model.

## Workflow
1. Produce a report with explanations: `python -m evals.run_evals` (rows now carry `explanation`).
2. `python -m evals.make_label_sheet evals/reports/<report>.json --n 20 --seed 7`
   -> `evals/labels/label_sheet.csv` (stratified over verdict types; all non-PASS types included).
3. Open the CSV and fill `faithful, right_reason, actionable, clear` with 1 (pass) or 0 (fail) per the rubric
   in `evals/judge.py` (`RUBRIC`). Read the case facts if unsure. Use `notes` for doubts. Save as
   `evals/labels/human_labels.csv`.
4. `python -m evals.run_judge evals/reports/<report>.json --llm subapi` -> `evals/reports/judge_<stem>.json`
5. `python -m evals.agreement evals/labels/human_labels.csv evals/reports/judge_<stem>.json`
   -> per-criterion and overall agreement + Cohen's kappa, written to `evals/reports/judge_agreement_<ts>.md`.

## Acceptable agreement
Overall (all four pass) agreement >= 80% and Cohen's kappa >= 0.6. If below: read the disagreements, tighten
the rubric wording (definitions, fail examples) in `RUBRIC`, re-run steps 4-5 on the SAME labels. Do not
relabel to match the judge. Record the final number (and the rubric iterations) in EVALS.md.
The mock judge (`--llm mock`) is a deterministic heuristic for offline runs; its agreement says nothing about the real judge.
