# PM Ritual: a 15-minute Claude Code loop for mornings and Friday afternoons

Two rituals, one shared context graph, and an eval gate on every prompt change.

| Ritual | When | Output (15 min budget) |
|---|---|---|
| **Morning** | Every workday, 15 min | Today's calendar ranked by what each meeting moves; open loops from yesterday's meetings, with the exact line each came from |
| **Friday** | Friday afternoon, 15 min | Top 3 strategic priorities for next week, each with a cited reason; loops that carry into next week |

Design principle: **deterministic code does counting, dates, and graph queries. The model does judgment and language, and must cite its evidence.** Every claim the model makes is checked against the input, which is how the evals catch hallucinated loops.

## Try it in the browser (recommended first step)

```bash
git clone https://github.com/babu-duraiswamy/pm-ritual && cd pm-ritual
python3 -m ritual.web          # open http://127.0.0.1:8765
```

The tester has four panels:

1. **Input.** Load any fixture, edit the day as JSON (meetings, notes, initiatives, deadlines), and watch the output update as you type. Save an edited day as a new fixture with **Save as fixture**.
2. **Output.** **Run · rules** is the deterministic baseline. **Run · LLM** calls the model and needs `ANTHROPIC_API_KEY`. **Compare both** shows the two side by side, which is how you see where the model adds value. Accept, edit, or dismiss each loop. Dismiss asks for a reason.
3. **Evals.** Runs the fixture suite with the same thresholds as the CLI.
4. **Telemetry.** Summary of runs and feedback from `telemetry/runs.jsonl`.

The server listens on 127.0.0.1 only. Edits made in the page stay in the page until you **Save as fixture**. Live rules runs while editing are not logged.

To use the LLM:

```bash
export ANTHROPIC_API_KEY=your-key
python3 -m ritual.web
```

Use synthetic data until your data policy is checked.

## 1. Architecture

```
  calendar export ─┐
  meeting notes ───┼─► context graph ─► rules baseline ─┐
  initiatives.json ┘   (people, meetings,   (open loops,  │
                        initiatives, edges)  ranking)     ├─► ritual output ─► you ─► feedback
                                                          │        │                    │
                               LLM layer (--llm) ─────────┘        ▼                    ▼
                               prompts/*.md, evidence-cited   telemetry/runs.jsonl ─► evals/fixtures
                                                                     (local only)     (dismissed = new case)
```

- **Context graph** (`ritual/core.py: build_graph`): nodes are meetings, people, and initiatives. Edges are `attended` and `relates_to`. It is small on purpose: the graph gives the model relationships to reason over, not a database to maintain.
- **Rules baseline** (`core.py`): finds tagged action items (`[A-101] ...`) and checks later notes for a closing mention. It is the floor. The LLM must beat it, and the evals say whether it does.
- **LLM layer** (`llm.py` + `prompts/`): handles untagged commitments ("she'd send it by Monday"), writes prep lines, and ranks priorities with reasons.
- **Telemetry** (`telemetry.py`): one line per run (mode, latency, token counts, loop count, prompt version) and one per feedback action (accepted, edited, dismissed, with a reason).

## 2. Run it

```bash
cd pm-ritual
python3 -m evals.run_evals                                   # baseline scores, no key
python3 -m ritual morning --input evals/fixtures/morning_01.json
python3 -m ritual friday  --input evals/fixtures/friday_01.json

export ANTHROPIC_API_KEY=...                                 # synthetic data only, until you check policy
python3 -m evals.run_evals --llm
python3 -m ritual morning --input evals/fixtures/morning_01.json --llm

python3 -m ritual feedback --run-id <id> --item A-101 --verdict dismissed --reason "already handled offline"
python3 -m ritual stats
```

The Claude Code layer goes on top of this: `prompts/` is the instruction set, and a `/morning` and `/friday` slash command or a scheduled task calls the CLI and reads the result back into the conversation. Keep the CLI as the source of truth so the same code runs in evals, in a terminal, and in a scheduled run.

## 3. Evals: how the ritual earns trust

Each fixture is a synthetic day with a known answer. Metrics:

| Metric | What it catches | Threshold |
|---|---|---|
| `morning_recall` | Missed loops (the most costly error: a dropped promise) | ≥ 0.8 |
| `morning_precision` | Invented or wrong loops | ≥ 0.8 |
| `citation_validity` | A loop whose evidence is not in the notes (hallucination) | = 1.0 |
| `must_not_close` | Reporting an item as open after a later note closed it | = 1.0 |
| `friday_top3` | Priority ranking drifting from the PM's judgment | ≥ 0.67 |

Notes on the fixtures:
- `morning_01` has a `"baseline": false` item (an untagged offer). The rules baseline cannot find it, so it is excluded from baseline scoring and counted in `--llm`. The gap between the two runs is the value the LLM adds, measured.
- `must_not_close` guards the failure mode that matters most in a morning brief: re-raising something already done.

**Your task for the bootcamp:** grow the eval set from real use. Every `dismissed` feedback line with a reason becomes a fixture. Aim for 20 fixtures across the five error types before you tune a prompt, and never edit a fixture to make a failing case pass.

## 4. Telemetry: what to watch

`python3 -m ritual stats` reports:

- **Acceptance rate**: accepted ÷ all feedback. Below about 0.7 means the output needs work, not more features.
- **Top dismiss reasons**: each one is a prompt fix or a new eval case.
- **Median latency**: the 15-minute budget is for you, so the tool should take about 1 minute of compute.
- **Tokens per run**: input tokens grow with meeting count. Set a cap on notes per meeting before you hit it.

Log prompt versions (`PROMPT_VERSION` in `cli.py`) so you can compare runs before and after a change.

## 5. Context graph: where it goes next

Start with the JSON graph in `build_graph`. Add a `Commitment` node type once you have more than about 10 loops per week, and add `Decision` nodes when you want "what did we decide about pricing?" to be answerable. Do not add a graph database until a query needs a traversal that a dictionary cannot do. For this scale, the graph's value is the prompt context it produces, not storage.

## 6. Low-rank adaptation (LoRA): should you use it?

Short answer: **not for this project, and not yet.** Here is the reasoning, because it is the question an evaluator is most likely to test.

- **What LoRA does:** it trains small low-rank matrices added to a frozen base model. It changes the model's behaviour (style, format, a classification habit). It does not give the model new facts, and it does not give it this week's calendar.
- **What the ritual needs:** current data and a judgment about it. Retrieval (the graph and the input JSON) supplies the data. Few-shot exemplars and eval-driven prompt edits supply the judgment. Both change in minutes.
- **What LoRA would cost:** a labelled training set (hundreds of accepted or corrected examples, not 20), a training run, a model to host and version, and a fresh retrain whenever the good examples drift.
- **When it becomes worth it:** (a) the eval set is large and stable, (b) prompt tuning has plateaued below threshold on one specific sub-task, such as classifying a line as "commitment" or "question", and (c) you have a few hundred PM-labelled examples of that sub-task. Then LoRA a small model for that one classifier and keep the big model for the rest.

Plan for it as a stretch goal: write the classifier's eval first, measure the prompt-only baseline, and only then decide. Reporting "I tested LoRA and prompting got within 2 points, so I did not train" is a stronger capstone than training something you cannot evaluate.

## 7. Build order (suggested for the week)

1. **Day 1:** run the rules baseline on both fixtures. Read `core.py` until you can predict each output by hand.
2. **Day 2:** write `prompts/morning.md` and run `--llm`. Read the failures. Fix the prompt, not the fixture.
3. **Day 3:** add the Friday ritual's LLM path and check `friday_top3`. Add 5 fixtures from your own past week, anonymised.
4. **Day 4:** wire feedback and stats. Run the rituals for 3 real days with synthetic-equivalent data. Record acceptance.
5. **Day 5:** write the write-up: the eval table before and after, your top dismiss reason, and your LoRA verdict with the evidence.

## 8. Privacy and limits

- Calendar and notes go to the API when you pass `--llm`. Use anonymised data, and check your company's policy first.
- Telemetry stays in `telemetry/runs.jsonl`, which is git-ignored. Feedback reasons may contain names. Do not share the raw file.
- The rules baseline is intentionally narrow. A quiet morning brief can mean "no loops" or "the notes were untagged". Check the evidence before trusting silence.
