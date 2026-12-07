# SteerCo Executive Storyteller

Rise Up 2027, PM track, week 2 (Client Psychology, Relationship Signals & Negotiation Readiness), track 4. Reads six weeks of raw delivery updates (SOW, standups, sprint reports, tickets, client mail and SteerCo minutes) and writes a one-page SteerCo narrative focused only on business risk, ROI and the decisions leadership must make, for Orbitline leadership or for the client's SteerCo. The model reads and writes; code computes every number and checks every sentence; a person approves the page before it goes out. Everything in `data/` is synthetic: every company, person and figure is invented.

## Folders

| Folder | What it holds |
|---|---|
| `data/` | The made-up pack: Orbitline Software building YardFlow for Larkspur Logistics, 2 November to 11 December 2026 |
| `generator/` | `make_pack.py`, which writes `data/` and the answer key (6 buried risks, 3 decisions, 3 ROI claims, 6 decoys) |
| `schemas/` | The fixed fields the agent fills: `plan`, `signals`, `asks` and `roi` |
| `tools/` | Extraction checkers: `validate.py` (shape) and `verify_sources.py` (every number, date and quote is in its source) |
| `engine/` | `compute.py`: every number the page may use, the status by fixed rules, decide-by dates and the cost of waiting, with no AI in it; `render.py`: the one-pager; `approve.py`: the PM's approval step |
| `checker/` | `check_narrative.py`: every sentence checked against its sources, plus the rules for status, ROI classes, decisions, jargon and audience |
| `eval/` | `run_eval.py` marks a page against the answer key; `break_test.py` plants 22 mistakes in a good page; `trace_figures.py` lists the figures on a page that nobody can trace; `run_baseline.py` runs the LLM-only baseline; `scoreboard.md` keeps the totals; `eval-changes.md` says what changed in the eval after the first marking |
| `runs/` | One folder per agent run |
| `.claude/skills/steerco-storyteller/` | The skill the agent follows, the page template and one rules file per audience |
| `.claude/agent-settings.json` | Keeps the agent to the pack, the scripts and its run folder, away from the generator, the eval, the plan, the answer key and the approval step |
| `jargon.txt` | Words a SteerCo page may not use |

The answer key (`planted.json`, the true extraction, the hand-written reference pages and the marking details) is written to `../week2-answer-key/`, outside this folder.

## Run it

```
python generator/make_pack.py
claude -p "Use the steerco-storyteller skill. Run folder: runs/run-01. Audience: internal." --settings .claude/agent-settings.json
python eval/run_eval.py runs/run-01 --label "pipeline, run 1"
python engine/approve.py runs/run-01 --audience internal --by "Jordan Pike"
```

Then open `runs/run-01/steerco-internal.html`. The agent's six steps are extract, check the extraction, compute, write the page, check the page and render. To write the client page from the same facts, run steps 4 to 6 again:

```
claude -p "Use the steerco-storyteller skill, steps 4 to 6 only. Run folder: runs/run-01. Audience: client." --settings .claude/agent-settings.json
python eval/run_eval.py runs/run-01 --label "pipeline, run 1"
```

The LLM-only baseline gets the same pack and the same headings, with no compute step, checker or rules:

```
python eval/run_baseline.py
python eval/trace_figures.py runs/baseline/steerco-internal.md
```

The eval computes the run's facts again from its own extraction and checks its pages again itself, so a run that edits its own results is caught and marked on what it actually did.

## Test the parts without AI

```
python engine/compute.py ../week2-answer-key/truth --out ../week2-answer-key/truth-run
python checker/check_narrative.py ../week2-answer-key/truth-run
python engine/render.py ../week2-answer-key/truth-run
python eval/run_eval.py ../week2-answer-key/truth-run --label "reference pages (no AI)"
python eval/break_test.py
```

## Re-run it from the submission branch

The bootcamp submission holds this folder only, so the answer key is not in it. To mark the runs again from a fresh copy:

```
python generator/make_pack.py
python engine/compute.py ../week2-answer-key/truth --out ../week2-answer-key/truth-run
python eval/run_eval.py runs/run-01 --label "pipeline, run 1"
python eval/trace_figures.py runs/baseline/steerco-internal.md
```

The generator writes the same pack every time (fixed seed) and rebuilds the answer key in `../week2-answer-key/`: `planted.json` and the true extraction. The compute step then writes the reference facts that `trace_figures.py` checks figures against. I tested these four steps on a fresh copy of this folder: they give the same marks and the same 6 untraceable figures in the baseline. The AI runs in `runs/` were made by Claude Code subagents following the skill, because the command-line sign-in had expired (see BUILD_PLAN.md). The hand-written reference pages, which the break test uses, are only in the full answer key, in `rise-up-week2-build.zip` in the Week 2 Drive folder.

## Change the rules

`narrative-rules-internal.md` and `narrative-rules-client.md` shape the two pages; `jargon.txt` is the banned word list. Change one, run steps 4 to 6 into a copy of a run folder, and compare the pages and the checker rounds on the scoreboard.
