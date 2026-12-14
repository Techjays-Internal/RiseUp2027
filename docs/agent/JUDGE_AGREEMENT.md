# Naming judge: agreement with reference labels

**Who labelled.** The user chose not to hand-label (2026-12-16). The reference labels in
[`evals/naming_review_reference.csv`](../../evals/naming_review_reference.csv) were produced by
**Claude (the orchestrating session), not a human**. It read the code behind each of the 20 names
(model call sites, MCP server configs, tool functions) and rated each name independently of the
judge's scores, on the judge's two scales: accuracy 1–5 and specificity 1–5 (rubric:
[`JUDGE_RUBRIC.md`](JUDGE_RUBRIC.md)). The human columns in `evals/naming_review.csv` stay empty,
and the human-agreement number stays "pending" in `EVALS.md`.

| Scale | Within ±1 | Exact | Spearman |
|---|---|---|---|
| accuracy | 100% | 85% | 0.87 |
| specificity | 100% | 70% | 0.76 |

Target (E01 plan): ±1 on at least 80% of items, or Spearman ≥ 0.6. **Met on both scales.**

**Where they differ.** All differences are exactly one point:
- MCP servers whose names reflect their scope (`read_runbooks` for a filesystem server rooted at `./runbooks`): the reference rates these higher than the judge did.
- `draft_report`: the reference rates specificity 4, the judge 3.

**Caveat.** A model judging a model is weaker evidence than human labels. The two may share
blind spots, for example both accepting generic model-call names at accuracy 4. Treat this as a
consistency check of the rubric, not as human validation.

Recompute: `python3 scripts/judge_reference_agreement.py` (reads both CSVs, prints the table).
