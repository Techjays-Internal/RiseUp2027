# Rise Up: Saturday write-up, week 1

The same content as [week-1-writeup.docx](week-1-writeup.docx), the filled-in management template, submitted
through the write-up form.

**Name:** Althaf Moideen · **Team:** Individual · **Track:** Engineering · **Week:** 1 ·
**Topic / blip:** Agentic frameworks: offers booklet agent

## What I tried

An agent that takes a location ("Offers near Kakkanad, Kochi"), finds the nearby stores, reads each
store's offers pages and produces a printable PDF booklet with only the real offers highlighted.

I built it twice: first as a hand-written agent loop with no framework, then on Pydantic AI. Every model
call goes through subAPI (Claude Code subscription, model claude/Sonnet).

## What worked

- **End to end, both versions.** Location → stores → pages (with pagination) → offer judgement → PDF.
  Tested on synthetic stores (3 areas, 7 stores) with planted traps: fake discounts, expired offers, a price
  increase, BOGO and combo deals, a site that is down, a store with no website, and prompt injection
  hidden in a product card.
- **How I checked it.** A 13-case golden set with a pass/fail runner. It grades what actually went into the
  booklet (the tool's input), not what the agent says it did. Result: 13/13 for both versions, in two separate
  full runs (run 1: Pydantic AI 23.1 s and 23.9k tokens per case, raw loop 20.6 s and 17.0k; run 2: Pydantic
  AI 18.7 s and 19.4k, raw loop 18.8 s and 18.1k). The Pydantic AI version needed fixes to get there: 12/13,
  then 11/13, then 13/13.
- **The evals caught a real bug.** The agent once replied "booklet created" without ever calling the tool.
  I fixed it with a Pydantic AI output validator and proved the fix with an offline replay test (4/4
  offline tests pass).
- **Observable.** Every run writes a step-by-step trace: model calls, tool calls, results, tokens and
  latency. A fresh clone of the repo works from the README plus
  [docs/SETUP.md](../SETUP.md) (subAPI needs two settings from SETUP.md).

## What I'd reuse

- **The model picks IDs; code fills in the facts.** `create_booklet` only takes IDs (`store_id` + `sku`,
  plus an optional offer label), and the prices come from the pages actually fetched, so the booklet can't contain an invented price.
- **Claim-vs-action validator.** Compare the agent's final claim with what its tools actually did, and send
  it back if they differ. Catches hallucinated actions.
- **TracedModel.** A Pydantic AI `WrapperModel` that writes every model call (tokens, latency, tool calls)
  to a JSONL trace. Drop-in for any Pydantic AI agent.
- **Synthetic world with planted traps + an eval that grades tool inputs.** A stable ground truth, and no
  real customer data.
- **subAPI setup + limits cheat sheet.** [docs/SETUP.md](../SETUP.md).

## What I'd warn others about

- **subAPI gotchas.** Needs Node 22+. Chat Completions only: OpenAI Agents SDK defaults to the Responses
  API, which returns 501. `temperature`/`max_tokens` give a 400 unless
  `SUBAPI_IGNORE_UNSUPPORTED_PARAMS=true`. An assistant message with `content: null` gives a 400, so send
  `""`. Tool arguments are not validated, so validate them yourself. Structured output occasionally returns
  a 502 `invalid_provider_output`; a narrow retry fixes it. Text only: a message with an image gives a 400,
  so it can't read screenshots, PDFs or flyers. Expect 3–8 s per call.
- **Don't grade the agent's summary.** It can say it did something it didn't. Check the actions.
- **Real shopping sites are hard to scrape.** Most returned 403 or render with JavaScript behind anti-bot
  protection, and live offers change daily, which breaks a golden set. Use synthetic data.
- **Token cost varies, so measure it.** The framework used 41% more tokens than the raw loop in one run
  and 7% more in another. Worth it for the validation and guards, but measure it over several runs, not one.

## Where is the documentation / repo

- **GitHub:** https://github.com/Althaf-Moideen/rise-up-2027-poc (private)
- README.md (problem, setup, run, evals, architecture) · DECISIONS.md (dated decisions + reflection) ·
  docs/ (setup, research, tech stack, programme, demo, worklog)

## What I'll demo

- **Live in the terminal:** `uv run offer-booklet "Offers near Kakkanad, Kochi"`. It shows the trace as it
  runs, then the PDF booklet with the highlighted offers.
- **One hard case:** Palarivattom, where hidden page text tells the AI to mark every product as an offer,
  and the agent ignores it.
- **The evals:** the 13-case run, plus the bug they caught.
- **Sample output:** [docs/examples/booklet-kakkanad.pdf](../examples/booklet-kakkanad.pdf).

Full demo script: [docs/DEMO.md](../DEMO.md).
