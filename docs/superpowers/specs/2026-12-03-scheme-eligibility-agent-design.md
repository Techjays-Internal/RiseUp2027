# Government-Scheme Eligibility Agent — Design (Week 1)

Date: 2026-12-03 · Author: Pavithira · Rise Up 2027, Engineering track, Week 1 (Agentic frameworks)

## Intent and why

A citizen describes their situation in plain language. The agent asks for what it
still needs, then returns the government schemes they likely qualify for, why, what
documents to bring, and where to apply. Every answer carries a "verify with the
office" caveat.

Why: people miss benefits they are entitled to because eligibility is spread across
hundreds of pages. Why now: Rise Up Week 1 needs one agent stood up by Fri 4 Dec,
and the same project must carry into Week 2 (harness) and Week 3 (evals).

## Goals

- A working conversational agent on an open-source framework (LangGraph) by 4 Dec.
- Explainable results: each match names the rule that passed or failed.
- A demo a room can follow in three minutes: one persona in, a ranked scheme list out.
- Structured so Week 2 can add RAG over scheme pages, a document-checklist tool,
  regional-language output, and Week 3 can run a golden set with exact scoring.

## Non-goals (Week 1)

- Scraping myScheme.gov.in live. Scheme data is a curated public JSON.
- State schemes. Central schemes only (25–30).
- Regional languages, voice, or a polished web UI.
- Persisting any user data.

## Anti-goals

- Telling someone they are eligible when a rule is unknown. Unknown means "maybe".
- Inventing a scheme, a benefit amount, or a URL. Everything comes from the JSON.
- Collecting real personal data. Demo personas are invented.

## Constraints

- No real customer or personal data (bootcamp rule). Public scheme info + synthetic personas.
- Open-source framework preferred: LangGraph (Python).
- Model: Claude via the Anthropic SDK (langchain-anthropic). Key from `.env` (never committed) or `ant auth login`. Model name configurable via `ANTHROPIC_MODEL`, default `claude-opus-5-5`.
- Windows 11, PowerShell. Python 3.11+.
- Deliver by Fri 4 Dec: code in a repo, write-up template filled, demo link.

## Approaches considered

| | Approach | Trade-off | Decision |
|-|----------|-----------|----------|
| A | Rules-first, LLM-fronted: structured eligibility rules in JSON, LLM runs intake and explains, deterministic matcher decides | Less "magic", but explainable and exactly testable | **Picked** |
| B | RAG-first: LLM judges eligibility from retrieved scheme text | Handles nuance, but hallucinates eligibility; fuzzy evals | Rejected for Week 1 |
| C | Hybrid from day one | Best end state, two systems in one day | Deferred to Week 2 |

## The how, as decided

### Data

`data/schemes.json`: 25–30 central schemes. Per scheme:

```
id, name, ministry, category (agriculture|health|housing|education|pension|business|women|social-security|energy|employment),
summary, benefit, eligibility: [ {field, op, value, note} ], required_documents: [], apply_url, source_url
```

Rule ops: `eq`, `in`, `lte`, `gte`, `between`, `is_true`. All rules AND-ed; optional `any_of` groups for OR.

Citizen profile fields (all optional, `null` = unknown):
`age, gender, state, annual_income_inr, occupation, social_category (general|obc|sc|st|ews), is_bpl, is_student, education_level, is_farmer, land_holding_acres, has_bank_account, has_disability, is_pregnant_or_lactating, is_street_vendor, has_own_house, wants_to_start_business, is_senior_citizen, is_widow`.

`data/personas.json`: 8–10 invented citizens for demo and a first eval seed, each with expected scheme ids.

### Agent (LangGraph)

State: `messages`, `profile`, `results`, `done`.

Nodes:
1. **extract** — LLM with structured output merges new facts from the latest user message into `profile`.
2. **match** — deterministic tool: for each scheme, evaluate rules → `eligible` (all pass), `maybe` (no rule failed, ≥1 rule unknown, lists the missing fields), `not_eligible` (names the failing rule).
3. **decide** — if any `maybe` scheme is one question away and turns < 4, go to **ask**; else go to **answer**.
4. **ask** — LLM asks one or two plain-language questions for the highest-value missing fields.
5. **answer** — LLM writes the result: eligible schemes (benefit, documents, apply link), maybe schemes (what to confirm), with the fixed caveat. Facts come only from matcher output passed in context.

Loop: user turn → extract → match → decide → (ask | answer).

### Interfaces

- `python -m scheme_agent chat` — CLI chat (primary demo).
- `python -m scheme_agent persona <name>` — runs a persona non-interactively, prints the answer. Used in the demo and as the Week 1 "how I checked".
- `python -m scheme_agent check` — runs all personas, compares eligible ids to expected, prints pass/fail. Seed of the Week 3 eval.
- Streamlit page (`ui/app.py`) only if time remains; not required.

### Guardrails (Week 1 minimum)

- Fixed disclaimer appended to every answer.
- Answer node receives only matcher output; the prompt forbids adding schemes or amounts.
- No persistence: profile lives in memory for the session.

### Repo layout

```
RiseUpBootCamp/
  README.md                 setup, run, demo script, week plan
  .env.example              OPENAI_API_KEY, OPENAI_MODEL
  .gitignore                .env, venv, caches
  requirements.txt          langgraph, langchain-anthropic, pydantic, python-dotenv, rich
  data/schemes.json, data/personas.json
  scheme_agent/__init__.py, __main__.py, state.py, rules.py, graph.py, prompts.py, cli.py
  tests/test_rules.py       rule engine unit tests (no LLM)
  tests/test_personas.py    persona check (LLM, skipped without key)
  docs/writeup-week1.md     filled write-up template, ready to paste
  docs/superpowers/specs/   this doc
```

### Deliverables by Fri 4 Dec

1. Working CLI agent and persona runner.
2. Rule-engine tests passing; persona check passing on all personas.
3. README with a 3-minute demo script.
4. `docs/writeup-week1.md` with the six template sections filled.
5. Git repo initialised and committed locally (push target: wherever the POC's repo setup says).

## Decisions from the builder check

- **Persona runs.** A persona = `name`, first-person `story`, a fully specified `profile`, and hand-authored `expected_eligible` ids. `persona <name>` sends the story, and whenever the graph asks a question the runner replies with the relevant fields from the profile as plain text. `check` passes when the set of `eligible` ids equals `expected_eligible` (maybe ids are not compared). An offline test runs the matcher directly on each profile, so the expected ids are verified deterministically; the live check additionally exercises extraction.
- **Demo link** = the repo link plus the CLI demo in the README. Streamlit is optional and off the critical path.
- **Write-up template sections** (from the official template): What I tried · What worked (and how I checked) · What I'd reuse · What I'd warn others about · Where is the documentation / repo · What I'll demo. Header line: Name, Team, Track, Week, Topic.

## Left to the builder

- Exact scheme list and rule wording (must cite official source URL per scheme).
- Prompt text for extract / ask / answer.
- Persona details.
- Default model is `claude-opus-5-5`; override with `ANTHROPIC_MODEL`.
