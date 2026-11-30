# Pre-sales → Delivery Handoff Gap Finder

Reads the documents a deal produces (SOW drafts, proposals, sales call notes), lists every
commitment the vendor made, and checks each one against what delivery can actually build.
Output: an HTML report for presenting, a Markdown handoff note, and JSON for other tools.

Built with the Python standard library only, so it can be installed on a locked-down laptop
or in a shared corporate environment without a package approval.

## Quick start

```bash
# 1. Offline mode: rules only, no API key, no network
python3 -m gapfinder samples/northwind --out output/northwind

# 2. AI mode: Claude extracts and assesses the commitments
#    First-time setup: see docs/GETTING_STARTED_API.md
source ~/.config/gapfinder/env        # sets ANTHROPIC_API_KEY, never committed
python3 -m gapfinder.check            # confirms the key and model work
python3 -m gapfinder samples/northwind --out output/northwind --engine claude

# Open the report
open output/northwind/report.html     # or xdg-open on Linux
```

Tests and accuracy checks:

```bash
python3 -m unittest discover -s tests -v
python3 -m gapfinder.evaluate samples/northwind eval/labels_northwind.json
python3 -m gapfinder.evaluate samples/fabrikam eval/labels_fabrikam.json
```

## How it works

1. **Extract.** Every SOW line in a scope, service or commercial section is a commitment.
   Elsewhere, sentences with commitment language count ("will", "within", "unlimited", "24/7"...).
   Internal files (prefix `delivery_` or `internal_`) are read as context and never treated as
   vendor promises.
2. **Assess.** Each commitment is compared with the organisation's *reality base*
   (`config/reality_base.json`): capabilities, standing constraints such as SLA and timeline policy,
   and past issues. It gets one status:

   | Status | Meaning |
   |---|---|
   | Covered | The platform supports it as stated |
   | Ambiguous | Partly supported, or missing a measure |
   | Not supported | The platform does not do this |
   | Conflicts with policy | Breaks a standing constraint |
   | Not in reality base | Nothing on record; delivery must confirm |

   A verbal-only promise can never be "covered". It is pushed to ambiguous until it is in the SOW.
3. **Report.** Each item gets a rationale, a question for delivery to answer before kickoff, and
   safer SOW wording the organisation can honour.

Two engines share the same output format:

| Engine | Needs | Good for |
|---|---|---|
| `offline` | Nothing | Demos without a key, CI tests, a baseline to compare the AI against |
| `claude` | `ANTHROPIC_API_KEY` | Real use: understands phrasing, writes specific questions and wording |

`--engine auto` (the default) uses Claude when a key is set.

### No API key? Use manual mode

`--engine manual` runs the same AI steps in a normal Claude chat window (claude.ai), so it works
on a subscription without API access. It takes two rounds:

```bash
python3 -m gapfinder samples/harbor_health --engine manual --out output/harbor_health
# 1. Open output/harbor_health/step1_extract_PASTE_ME.md, paste into a new Claude chat,
#    save the JSON reply as output/harbor_health/step1_extract_reply.json
python3 -m gapfinder samples/harbor_health --engine manual --out output/harbor_health
# 2. Open step2_assess_PASTE_ME.md, paste into Claude, save reply as step2_assess_reply.json
python3 -m gapfinder samples/harbor_health --engine manual --out output/harbor_health
# The report appears in output/harbor_health/report.html
```

Use sample or anonymised data only in consumer chat windows. Check your company's policy first.

## Making it yours

- **`config/reality_base.json`**: the single most important file. Delivery leads should own it.
  Add a capability when the platform gains one, and add a constraint each time a deal goes wrong.
- **`config/categories.json`**: categories and status definitions.
- **`samples/`**: fictional deals. Replace with anonymised real ones inside your company's data policy.
- **`eval/`**: human labels. Each one says what a careful person would decide. Add more after every deal.

## Scoring accuracy

`gapfinder.evaluate` compares the tool's status with your labels, for each labelled commitment.
It reports two numbers:

- **Accuracy:** of the labelled items the tool found, how many got the right status.
- **Not extracted:** labelled commitments the tool never found at all. This is the more dangerous failure.

Use a deal the rules were not written against before quoting any figure. The Northwind labels were
used while writing the rules, so their score is optimistic. Fabrikam and the three later deals were
labelled before the tool was run, so treat those scores as the honest baseline.

Score every deal at once:

```bash
eval/run_all.sh --engine offline
```

Baseline (offline engine, rules only): 36 of 50 scored labels correct (72%), with 4 labelled
commitments never extracted. The weakest deals are Green Grid (33%, false positives) and
Harbor Health (70%). Re-run with `--engine claude` to compare the AI engine on the same labels.

## Rolling it out

- **Data:** the tool sends document text to the Claude API when run in AI mode. Check that this
  is allowed for each class of client document, and anonymise anything that is not.
- **Ownership:** Sales writes the first draft, Delivery owns the reality base, and the PM
  reviews the output before SOW sign-off.
- **Guardrail:** the report is a draft for internal review. It does not replace reading the SOW.

## Known limits (offline engine)

- Keyword matching collides: "dashboard" in a non-dashboard commitment matches the dashboard capability.
- Commitments with no cue word can be missed (for example, "updates every second").
- Questions and safer wording are templated, so they read less naturally than the AI output.

These are the reasons the AI engine exists. Compare its results with the offline baseline
using `gapfinder.evaluate --engine claude` once a key is available.

## Layout

```
gapfinder/      pipeline, Claude client, prompts, report writers, CLI, evaluation
config/         reality base and categories (edit these, not the code)
samples/        five fictional deals with SOWs, call notes and delivery notes (see samples/README.md)
docs/           platform architecture reference (human-readable form of the reality base)
eval/           human labels per deal, plus run_all.sh to score every deal at once
tests/          unit tests (standard library unittest)
output/         generated reports (safe to delete)
```
