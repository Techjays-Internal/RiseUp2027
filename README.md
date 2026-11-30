# Scheme Sahayak: government-scheme eligibility agent

Rise Up 2027, Engineering track. One project carried across three weeks:
Week 1 agentic framework (this), Week 2 harness, Week 3 evals.

A citizen describes their situation in plain language. The agent asks for what it
still needs, then lists the central government schemes they likely qualify for,
why, which documents to carry, and where to apply. Every answer ends with a
"verify with the office" caveat.

**No real data.** Scheme information is public (sourced from myScheme.gov.in and
official scheme sites). Every citizen in `data/personas.json` is invented.
Benefit amounts are indicative and may lag official revisions.

## Problem statement

**User:** a citizen (or the volunteer at a common service centre helping them)
who does not know which of the hundreds of central schemes apply to them, and
cannot read eligibility legalese.

**Task:** from a plain-language description, return the schemes they likely
qualify for, why, the documents to carry and where to apply, asking only for
the facts that would change the answer.

**Done looks like:** for an invented citizen with a known profile, the agent's
eligible list equals the hand-written expected list; it never names a scheme
the rule engine did not mark eligible; it asks at most three questions per
turn; and every answer ends with the "confirm with the office" caveat.

**Why an agent and not one LLM call:** the answer depends on facts the citizen
did not volunteer, so the system has to decide what to ask, ask it, fold the
reply into a structured profile and re-run the rules, over several turns. A
single prompt would either guess the missing facts or dump all 33 schemes. The
loop (extract, match, decide, ask or answer) is the product; the model is only
the reader and the writer at its edges.

Five example inputs and the expected behaviour (all eleven, with full expected
lists, are in `data/personas.json`):

| Input (abridged) | Expected |
|------------------|----------|
| Murugan, 35, farmer near Madurai, two and a half acres, BPL card | One round of questions (business plans, vending, disability), then 12 schemes: PM-KISAN, PM-KMY, PMFBY, KCC, PMJAY, APY, PMJJBY, PMSBY, Surya Ghar, PMKVY, PM-SYM, PMGKAY |
| Kamala, 68, widow in Kerala, lives alone, BPL | IGNOAPS, IGNWPS, SCSS, PMJAY, PMGKAY, Ujjwala, Surya Ghar, PMSBY; nothing that needs land or a business |
| Arun, 19, first-year BSc student, SC, Coimbatore | Post-matric SC scholarship, APY, PMJJBY, PMSBY, PMKVY, Surya Ghar; not NMMSS (that is for class 9-12) |
| Rekha, 42, sells vegetables from a cart in Delhi, 1.5 lakh a year | PM SVANidhi, PMAY-U, PMJJBY, PMSBY, PMKVY; asks about BPL and house before health and housing schemes |
| Lakshmi, 24, Bihar, expecting her first baby, husband does daily wage work | Asks about bank account, income, house (at most three per turn), then PMMVY, Ujjwala, PMJAY, PMGKAY, PMAY and the insurance/pension schemes, 12 in all |

## How it works

```
user message
   -> extract   (LLM structured output: facts -> Profile; unknown stays null)
   -> match     (deterministic rule engine over data/schemes.json)
   -> decide    (ask if a scheme is 1-2 answers away and < 4 asks so far)
   -> ask       (LLM asks at most three plain-language questions) -> END
   -> answer    (LLM writes the reply from matcher output ONLY)    -> END
```

Each scheme is `eligible` (all rules pass), `maybe` (no rule failed, some unknown)
or `not_eligible` (a rule failed, and the failing field is recorded). The LLM
never decides eligibility; it only extracts facts and explains results.

## Setup

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy .env.example .env      # then put your Gemini or Anthropic key in .env
```

`.env` (one provider is enough; Gemini is used when `GOOGLE_API_KEY` is set):

```
GOOGLE_API_KEY=AIza...          # free tier from https://aistudio.google.com
GEMINI_MODEL=gemini-3.5-flash-lite   # free tier: flash is capped at 20 requests/day, lite is roomier
# or
ANTHROPIC_API_KEY=sk-ant-...
ANTHROPIC_MODEL=claude-opus-5-5
```

## Run

```powershell
.venv\Scripts\python -m scheme_agent chat             # interactive
.venv\Scripts\python -m scheme_agent persona murugan  # one invented citizen, end to end
.venv\Scripts\python -m scheme_agent check            # all personas vs expected schemes
.venv\Scripts\python -m scheme_agent list             # persona names
.venv\Scripts\python -m pytest                        # 47 offline tests + 1 live (skips without key)
```

## Evals (golden set)

`data/personas.json` is the golden set: 11 invented citizens, each with a
story, the full profile the story implies, and the hand-written list of
scheme ids they should come out eligible for. Two runners:

- **Offline, exact:** `pytest tests/test_personas_offline.py` feeds each
  persona's profile straight to the rule engine and asserts the eligible set
  equals the expected set. No network. This proves the rules and data.
- **Live, end to end:** `python -m scheme_agent check` sends each story to the
  real model, answers the agent's questions from the persona's profile, and
  compares the final eligible set to the expected one. Prints a pass/fail table
  with the missing and unexpected ids per persona. Exit code 1 on any failure.
  Last run on `gemini-3.5-flash-lite`: 11/11 (10/11 before one prompt fix).

Add a case by appending a persona with `expected_eligible`; the offline test
fails immediately if the expectation and the rules disagree.

## Trace

Every `chat`, `persona` and `check` run prints a step-by-step trace at the end
and appends it to `traces/<timestamp>.jsonl`: one row per model call (graph
node, model, latency, input and output tokens) and per rule-engine call
(fields known, eligible / maybe / not-eligible counts), plus a total row.

```
1. model  extract  gemini-3.5-flash-lite  3147 ms  475 in / 109 out
2. tool   match    match_all  1 ms  known_fields=10 schemes=33 eligible=12 maybe=10 not_eligible=11
3. model  ask      gemini-3.5-flash-lite  2528 ms  184 in / 71 out
...
9. model  answer   gemini-3.5-flash-lite  4907 ms  1515 in / 1252 out
total: 6 model calls, 4005 in / 1662 out tokens, 16169 ms
```

## Three-minute demo script

1. `.venv\Scripts\python -m scheme_agent persona murugan`: a farmer's story goes
   in. The agent asks one short round of questions for schemes that are one answer
   away (for example business plans, street vending, disability), the runner answers
   from the persona's profile, and the agent lists 12 schemes with a one-line reason,
   documents and links.
2. `.venv\Scripts\python -m scheme_agent chat`, then type:
   `I'm 24, pregnant with my first child, from Bihar, we have a BPL card`
   The agent asks two or three short rounds of questions (bank account, income, house,
   business plans), each at most three questions, then answers. Short replies like
   "yes" or "we rent" work because the whole conversation is passed to the extractor.
3. `.venv\Scripts\python -m scheme_agent check`: runs all 11 personas through the
   live model and compares the eligible set to hand-written expectations. This is the
   seed of the Week 3 eval set.

## Repository layout

```
data/schemes.json        33 central schemes: rules, benefit, documents, apply + source URLs
data/personas.json       11 invented citizens with hand-authored expected schemes
scheme_agent/state.py    Profile, Rule, Scheme models
scheme_agent/rules.py    deterministic matcher (eligible / maybe / not_eligible)
scheme_agent/data.py     loader + validator
scheme_agent/personas.py persona loader + offline check
scheme_agent/prompts.py  extract / ask / answer prompts, field hints, caveat
scheme_agent/graph.py    LangGraph graph
scheme_agent/trace.py    run trace (model calls, tool calls, tokens, latency)
scheme_agent/cli.py      chat, persona, check, list
tests/                   rule engine, data, personas (offline); graph wiring (stub LLM); trace; one live test
traces/                  one .jsonl per run (git-ignored)
DECISIONS.md             dated decisions: problem, rules-first design, framework, provider
docs/writeup-week1.md    Saturday write-up
docs/superpowers/        design spec and implementation plan
```

## Three-week plan

| Week | Theme | What changes |
|------|-------|--------------|
| 1 | Agentic framework | This repo: LangGraph loop, rule engine, CLI, 11 personas |
| 2 | Harness | RAG over official scheme pages for nuance, document-checklist tool, Tamil/Hindi output, confirmation step, memory across sessions, hallucination guard on answer text |
| 3 | Evals | 30+ persona golden set, exact-match on eligible ids, LLM-judge on answer clarity, refusal rate on out-of-scope questions, model-swap run |

## Adding a scheme

Append to `data/schemes.json`. Rules may only reference `Profile` fields; the
test suite rejects anything else. Ops: `eq`, `in`, `lte`, `gte`, `between`,
`is_true`. Use `any_of` for OR groups. Always include an official `source_url`.
