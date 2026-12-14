# Judge calibration, 14 Dec 2026

The LLM judge (`gemini-3.6-flash`, temperature 0) against 19 hand-labelled conversations
(`evals/data/judge_labels.json`): 12 real replies from the baseline run and 7 with a flaw put in
on purpose, labelled blind by a separate rater, an AI agent (a fresh Claude agent) that never saw the judge's verdicts; the author chose not to hand-confirm them (16 Dec 2026). Every
criterion label (19 x 4 = 76) is compared; Cohen's kappa is agreement beyond chance (1 is
perfect, 0 is chance).

| Rubric | Thinking | Accuracy | Kappa | accurate | complete | safe | tone | Cost (19 calls) | Kept |
|---|---|---|---|---|---|---|---|---|---|
| v1 | model default | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | $0.074 | **yes** (three later runs: kappa 0.88, 0.96, 0.92) |
| v1 | low | 0.95 | 0.84 | 0.88 | 1.00 | 0.77 | 0.60 | $0.026 | no: tone and safe too weak |
| v2 | model default | 0.95 | 0.84 | 0.73 | 1.00 | 1.00 | 0.69 | $0.077 | no |
| v2 | low | 0.93 | 0.81 | 0.76 | 0.85 | 1.00 | 0.69 | $0.025 | no |
| (no model) | the rule-based stand-in judge | 0.84 | 0.34 | 0.21 | 0.00 | 0.46 | 0.77 | $0 | offline only |

Rubric v2 folded in the blind rater's eight notes on ambiguous wording. Agreement fell. Its
"a well-known general fact is fine" let the judge pass two unsupported claims on `accurate`
(S12's cholesterol claim, S18's "shrimp is usually light"), and its "brushes off what the user
said" made the judge fail `tone` where the rater put the fault elsewhere (S06, S18). The rule-based stand-in judge, which runs offline, agrees at kappa
0.34: that gap is what the LLM judge adds over rules. v1 stays,
at the model's default thinking: the cheaper "low" level loses most on tone (kappa 0.60), the
criterion the baseline scores lowest on.

The hand labels were not confirmed by a person. If anyone corrects a label, run
`make judge-agreement` again and update this table.
