# Rise Up — Saturday Write-up

**Name:** Pavithira Bharathi M  **Team:** Engineering  **Track:** Agentic frameworks  **Week:** 1  **Topic / blip:** LangGraph: government-scheme eligibility agent

## What I tried

A conversational agent that takes a citizen's description in plain language, asks for the few facts it still needs, and returns the central government schemes they likely qualify for, with the reason, documents to carry and the apply link. Built on LangGraph (provider-agnostic: tested on Gemini 3.5 Flash-Lite, Claude ready via one env line) with the LLM doing only two jobs: extracting facts into a profile and explaining results. A deterministic rule engine over a public dataset of 33 schemes decides eligibility, so every answer is explainable and nothing is hallucinated.

## What worked

- The extract-match-decide-ask-answer loop. The agent asks at most three questions per turn, only for fields that would resolve a scheme that is one or two answers away, and stops asking after four turns.
- Three-state matching (eligible / maybe / not eligible) with the failing or unknown field recorded. An empty profile yields all "maybe", never a crash.
- `any_of` groups for schemes like Stand-Up India (women OR SC/ST).

How I checked:
- 41 offline tests, no network: rule engine semantics (including unknown-vs-fail inside OR groups), dataset validation (every rule field exists on the profile, every scheme has an official source URL), 11 invented personas whose hand-written expected schemes match the engine exactly, and graph wiring with a stub model (merge only non-null facts, "I don't know" leaves a field null, ask-turn cap, caveat always appended).
- `python -m scheme_agent check` runs all 11 personas through the live model (Gemini 3.5 Flash-Lite, free tier) and compares the eligible set to hand-written expectations. First full run: 10/11 passed. The miss was a prompt ambiguity (a first-year BSc student read as higher-secondary), fixed by tightening the field description; re-verified, that persona now passes too. Every persona has passed at least once; no wrong-eligibility answers were produced by the rule engine itself.

## What I'd reuse

- **The rules-first pattern**: keep eligibility (or any policy decision) as data plus a deterministic evaluator, and let the LLM only extract and explain. The matcher output is the only context the answer prompt sees. This made evals exact and the answer trustworthy.
- `scheme_agent/rules.py` and the `Rule` / `any_of` schema: a 60-line policy engine that works for any "does this person meet these criteria" problem (loan eligibility, insurance, HR policy).
- The persona-with-expected-outcome pattern (`data/personas.json` + `check`): a golden set that doubles as the demo and the Week 3 eval seed.

## What I'd warn others about

- The LLM will happily decide eligibility itself if you let it see the scheme text. Give the answer prompt only the matcher's output, and say "do not add schemes or amounts" explicitly. Then append the caveat in code, not in the prompt, so it is always there.
- "Unknown" must be a first-class state. Treating a missing field as false silently marks people ineligible. The `maybe` state and the "I don't know leaves it null" rule took real care in the extract prompt.
- myScheme.gov.in is JavaScript-rendered with an undocumented API; scraping it live on day one is a time sink. Curating a JSON with source URLs was faster and testable.
- Benefit amounts change with budgets; put them in data with a source link, never in prompts.
- Free-tier LLM APIs have per-day caps per model (Gemini 3.5 Flash: 20 requests/day). Build pacing and retry-on-429 into any batch check, keep the eval set small enough to fit, and prefer the lite model for evals. For the real project, get a paid key through the company (Vinayak/Arjun).
- Some providers return message content as a list of blocks, not a string. Flatten it before rendering, or the user sees raw Python.
- LangGraph's `add_messages` channel does not persist between `invoke()` calls unless you compile with a checkpointer. My first CLI passed only the new message each turn, so the extractor never saw the question it had just asked and "yes" / "no" replies went nowhere. Pass the full history (or use `MemorySaver` with a `thread_id`). A whole-branch review caught this before the demo; the unit tests had not, because they built the history correctly themselves.
- Strict structured output makes the model emit every field, which nudges it to fill unstated booleans with `false`. Put "must be null unless the citizen stated it" in every field's schema description, not only in the system prompt, and make free-text fields like occupation an enum so a value like "weaver" cannot silently fail a rule.
- Rich console markup eats square brackets in usage strings and raises on `[/...]` in model output. Render model text as Markdown, not raw strings.

## Where is the documentation / Repo

- Repo: https://github.com/pavithira-bharathi-m/rise-up-scheme-agent
- README with setup, commands and the demo script: `README.md`
- Design spec: `docs/superpowers/specs/2026-12-03-scheme-eligibility-agent-design.md`

## What I'll demo

1. `python -m scheme_agent persona murugan`: a farmer's story in, one round of questions, then 12 schemes out with a reason, documents and links.
2. Live chat: a pregnant woman from Bihar with a BPL card; the agent asks two or three short rounds (bank account, income, house, business plans), then answers.
3. `python -m scheme_agent check`: 11 personas compared to hand-written expectations (10/11 on the first full run, 11/11 after one prompt fix). Transcript of the murugan run: `docs/demo-murugan.txt`.

Week 2 plan: RAG over official pages for nuance, document-checklist tool, Tamil/Hindi output, session memory, hallucination guard. Week 3: 30+ persona golden set, LLM-judge on clarity, model-swap run.
