# Results: five runs per deal, via subAPI (Claude)

Run with `python3 -m eval.repeat_runs --runs 5 --engine claude` on 5 fictional deals.
Route: subAPI gateway, Claude CLI on a personal subscription. Model: `claude` (default: sonnet, low effort).
Labels are the team's own judgement (`eval/labels_*.json`), not validated by sales.

## Accuracy against labels

| Deal | Via subAPI: mean (range) | Rules-only baseline | Avg labelled items not extracted |
|---|---|---|---|
| Fabrikam | 59.6% (43–71) | 86% | 1.6 |
| Green Grid Energy | 77% (57–88) | 33% | 2.0 |
| Harbor Health | 77.4% (67–90) | 70% | 1.2 |
| Lumen Credit Union | 71% (64–78) | 64% | 2.8 |
| Northwind | 73.4% (70–78) | 100%* | 2.6 |
| **Overall** | **71.7%** | **70.6%** | |

\* Northwind was used while writing the rules, so its rules-only score is optimistic.

## What stood out

- **Stability is low.** 23 of 54 labelled items were correct in every run. 14 were correct in some runs
  only. 17 were never correct, mostly because the item was not extracted at all.
- **High-risk items were missed in some runs.** "Works offline" (Harbor Health) was never caught.
  "Store associate app" (Northwind) was never caught. The tablet app (Harbor Health) and the
  "every second" map update (Fabrikam) were each missed in at least one run.
- **Runs are slow.** 28 to 42 seconds per deal, mostly in the judgement step.
- **Overall, the AI route is no better than the rules on these labels.** It is better on Green Grid,
  where the rules over-flag, and worse on Fabrikam.

## What this does not tell us

- Results are via subAPI. Direct API results could differ, and we have not measured that.
- Five runs per deal is enough to see instability, not to estimate accuracy precisely.
- Labels were written by one person. Sales and delivery have not reviewed them.

## Implication

Do not present these scores as the tool's accuracy. Before relying on the AI route, improve the
extraction step (it misses items most often) and rerun. Keep any high-risk item that is missed in
any run as a visible review item, not a silent miss.

## Step 1: recall backstop and wider cue words (five runs, via subAPI)

Changes: a rules-based scan adds any promise the model did not report (`found_by: backstop`),
the offline cue words were widened, and "offline" and "tablet" were added to the mobile
capability keywords (the architecture document says offline mode is not available).

| Measure | Before | After |
|---|---|---|
| Overall mean accuracy | 71.7% | 70.2% |
| Labels correct in every run | 23 of 54 | 24 of 54 |
| Labels never correct | 17 | 13 |
| Average labelled items not extracted per run | 2.0 | 2.1 |

Reading: no clear improvement. The difference is within run-to-run noise. Individual items moved
both ways ("works offline" improved, "as much as they like" got worse). The backstop is kept as a
safety net, but it did not fix extraction on its own.

Rules-only note: Harbor Health stays at 64% because "works offline" ties between two capabilities
and the first one wins. That is a matching weakness in the rules engine, not something to tune
away by label.

## Step 2: two-pass extraction and high thinking effort (five runs, via subAPI)

Changes: the extraction prompt quotes candidate sentences before classifying them, and the
request asks for `reasoning_effort: high`.

**Evaluation fix first.** The label matcher only checked the model's restated text, so a
paraphrase counted as a miss ("Host customer data in the EU region" did not match "Data hosted in
the EU region"). It now also checks the exact source quote. All three test sets were rescored with
this matcher using `python3 -m eval.rescore`, without new model calls, so the comparison is fair.

| Test | Overall (rescored) | Labels correct in every run | Labels never correct |
|---|---|---|---|
| Baseline | 70.4% | 32 of 54 | 13 |
| Step 1: backstop and wider cues | 68.6% | 31 of 54 | 8 |
| Step 2: two-pass and high effort | 65.4% | 34 of 54 | 15 |

Per deal (Step 2): Fabrikam 40%, Green Grid 60%, Harbor Health 82%, Lumen 69% (four runs, one run
lost), Northwind 75%.

**Reading.** Extraction improved: the two-pass prompt found the verbal promises more reliably.
Judgement got worse: at high effort the model marked clearly covered items ("CSV export",
"REST API") as ambiguous, which cost more accuracy than extraction gained. Fabrikam and Green Grid
dropped most. Keeping the two-pass prompt and dropping high effort was tested next: see Step 3.

**Run incident.** The Step 2 test was stopped early by a `pkill` I issued while Northwind was still
running, so Northwind's runs were refused. Northwind was rerun separately and merged. Lumen's fifth
run was cut off by the gateway and is missing. The overall figure above includes that gap.

## Step 3: two-pass extraction only, default effort (five runs, via subAPI)

Changes: the two-pass extraction prompt is kept. `GAPFINDER_REASONING_EFFORT` is left unset, so the
gateway default applies. This is now the default setting for the tool.

| Test | Overall (rescored) | Labels correct in every run | Labels never correct |
|---|---|---|---|
| Baseline | 70.4% | 32 of 54 | 13 |
| Step 2: two-pass and high effort | 65.4% | 34 of 54 | 15 |
| Step 3: two-pass, default effort | 74.8% | 33 of 54 | 7 |

Per deal (Step 3): Fabrikam 55%, Green Grid 82%, Harbor Health 87%, Lumen 80%, Northwind 69%.
Not extracted on average: 0 (Step 2 and baseline both missed some labelled items).

**Reading.** Removing high effort recovered the judgement loss, and the two-pass extraction kept its
recall gain. Five runs per deal is a small sample: Northwind fell while Harbor and Green Grid rose,
so the gain should be confirmed on more runs before it is presented as settled. Fabrikam is still
the weakest deal.

Raw output: `output/repeat_step3/` (gitignored), summary in `summary.json`.

## Holdout check: three new deals, not used for tuning

Labels were written from the reality base before any run (commit "Add three new fictional deals").
One run per deal. Small sample: treat as a first look, not a measure.

| Deal | Style | Rules engine | Claude |
|---|---|---|---|
| kestrel_logistics | formal SOW plus delivery notes | 100% (10 of 10) | 80% (8 of 10) |
| bluepeak_clinic | one-page summary, bullet list | 50% (4 of 8 scored, 4 not extracted) | 75% (3 of 4 scored, 4 not extracted) |
| orchid_bank | call notes only, no SOW | 57% (4 of 7) | 100% (7 of 7) |

Findings:
- **Missed promises:** in the one-page summary, four bullets were never extracted by either engine: "99.95 percent", "zero downtime", "CSV" and "API". Bullets without section headings or cue words are dropped. This is the main thing to fix before claiming the tool works for all SOW styles.
- **SSO judged ambiguous by Claude:** both Kestrel and Bluepeak state SSO plainly, but Claude marks it ambiguous. The assessment prompt asks for "measurable enough" wording, which non-numeric features rarely have. The prompt should be fixed on a fresh set of deals, not on these, since these labels were used to spot it.
- **Rules engine on the SOW:** its 100% is not fair evidence. The rules were written with the same vocabulary as the sample deals.

Not changed: no prompt or rule was tuned on these three deals.
