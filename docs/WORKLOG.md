# Work log and status

What has been done, what's left, and what only you can do. Update this as you go.

## Week 1: Frameworks (deadline Friday 6 PM IST, `bootcamp-submit`)

Built in one day: Friday 4 Dec 2026.

### Done

| Playbook item | Status | Where |
|---|---|---|
| Problem statement (user, task, what "done" looks like) | ✅ | README.md → The problem |
| Why an agent, not a single LLM call | ✅ | README.md |
| 5 example inputs with expected behaviour | ✅ | README.md → Example inputs |
| Model access from `.env` | ✅ subAPI (no real key) | `.env.example`, docs/SETUP.md |
| Raw agent loop, no framework, 1–2 real tools, max steps | ✅ 3 tools, 15-step cap | `src/offer_booklet_agent/raw_loop.py` |
| What was tedious to hand-roll | ✅ | DECISIONS.md |
| Shortlist 3 frameworks against the problem's needs | ✅ | DECISIONS.md |
| Spike top 2 (≤2 h each) | ⚠️ Pydantic AI spiked; LangGraph compared on paper only | DECISIONS.md |
| Framework decision with trade-offs | ✅ Pydantic AI | DECISIONS.md |
| Core loop rebuilt in the framework with 2–3 tools | ✅ | `src/offer_booklet_agent/agent.py` |
| Step-by-step trace every run (model calls, tool calls, results, tokens, latency) | ✅ | `traces/<run_id>.jsonl`, printed by the CLI |
| 10–15 eval cases | ✅ 13 | `evals/cases.json` |
| Pass/fail eval runner | ✅ | `evals/run.py` |
| README: how to run the agent and the evals | ✅ | README.md |
| Fix worst failures from own eval run | ✅ hallucinated "booklet created" → output validator | DECISIONS.md |
| Architecture sketch | ✅ | README.md → Architecture |
| Reflection: what the framework made easy / got in the way | ✅ | DECISIONS.md |
| Offline tests (parser, tool errors, validator replay) | ✅ 4 tests | `tests/test_offline.py` |
| Check it works from a fresh clone | ✅ 4 Dec: clone → `uv sync` → tests 4/4 → live Edappally run correct | see below |

### What management asked for (Rise Up email from Shun, 28 Nov)

Weekday build (about an hour a day), then each week:
- **Friday (pre-read due):** fill in the Saturday write-up template (a copy per week) and **submit it
  through the write-up form** (same form all three weeks; the link is in the email).
  Week 1 write-up: `Rise Up — Week 1 Write-up — Althaf Moideen.docx` (Downloads).
- **Saturday, full day, online (Dec 5 / 12 / 19):** morning show-and-tell (anyone may be called, so have
  the demo ready), afternoon open house.
- **Rules:** synthetic or public data only, no real customer data (this project uses mock stores ✅).
  Individual work. Not a contest.
- POCs: Shun, Arjun. The Rise Up FAQ (linked in the email) covers cloud/API/access questions.

`bootcamp-submit` (from the engineering playbook) isn't public anywhere. Ask Arjun whether it's in use
yet; the email only asks for the write-up form.

### Pending (as of 4 Dec 2026, evening)

**Today (Fri 4 Dec)**
- [x] Fill in **Team** in the write-up (Individual: the email says the work is individual)
- [ ] **Submit the write-up through the form** (link in Shun's email)
- [ ] Check that `althaf.vm@techjays.com` is verified in GitHub → Settings → Emails

**Before Saturday 5 Dec**
- [ ] Practise the demo once ([DEMO.md](DEMO.md)); subAPI running
- [ ] Decide how to share the private repo (add people, or screen-share)

**Ask Arjun / Shun**
- [ ] Is `bootcamp-submit` in use yet, or only the write-up form?
- [ ] Is this own-idea project OK? (The playbook asks for a lead's OK; the email doesn't.)
- [ ] Book office hours to talk through the framework choice (playbook, Wednesday item)

**Optional**
- [ ] LangGraph spike (the playbook asks for 2 spikes; only Pydantic AI was spiked)

**Done:** code, docs, evals, fresh-clone check, GitHub login (Althaf-Moideen), repo-local git identity
(`althaf.vm@techjays.com`), everything pushed to github.com/Althaf-Moideen/rise-up-2027-poc.

### Fresh-clone check (before submitting)

```sh
cd /tmp && rm -rf fresh && git clone <your repo> fresh && cd fresh
cp ~/Desktop/techjays/application/.env .
uv sync && uv run playwright install chromium
uv run offer-booklet "Offers near Kakkanad, Kochi"
uv run python -m evals.run --case kkd_all
```

## Eval history

| Date | Agent | Result | Notes |
|---|---|---|---|
| 2026-12-04 | framework (baseline) | 12/13, 21.4 s, 17.8k tok | `plv_injection` failed: claimed a booklet without calling `create_booklet` |
| 2026-12-04 | framework + output validator | 11/13, 24.1 s, 24.2k tok | 2× subAPI `502 invalid_provider_output` on the final structured answer |
| 2026-12-04 | framework + retry on 502 | **13/13**, 23.1 s, 23.9k tok | guards didn't fire; validator proven by offline test |
| 2026-12-04 | raw loop | **13/13**, 20.6 s, 17.0k tok | the golden set can't yet tell raw and framework apart |
| 2026-12-04 16:42 | framework (re-run, fresh clone) | **13/13**, 18.7 s, 19.4k tok | confirms the earlier result |
| 2026-12-04 16:44 | raw loop (re-run, fresh clone) | **13/13**, 18.8 s, 18.1k tok | token gap vs framework now 7%, not 41%: one run isn't enough |

## Ideas parked for later weeks

- **Week 2:** confirmation before `create_booklet` (it writes files; later it would publish or send),
  timeouts and retries on page fetches, cost per run, loop detection, context trimming, more prompt-injection
  cases, a malformed page, a slow site.
- **Week 3:** 50+ cases, dev/held-out split, LLM-as-judge for booklet quality, trajectory checks (no
  wasted fetches, all pages read), 3× runs for variance, "weakened agent" check.
- **Final demo:** one live source (JioMart or DMart via Playwright, after checking their terms).
- **Real flyers and offer pages (product direction).** Many retailers publish offer flyers (PDF/images) or
  offer pages. Two new tools, with `create_booklet` unchanged: `find_flyers(store)` downloads the current
  flyer, `read_flyer(file)` extracts product, price, old price, offer type and valid dates. Things to handle:
  flyers are often per chain or region, not per store; validity dates (drop expired flyers); copyright and
  terms (extract facts into our own booklet, don't reuse their images, link the source). For evals, save a
  few real flyers once and hand-label them as a fixed real-world set next to the mock stores.
  - **First step:** survey which Kochi retailers publish flyers, where, in what format, and their terms
    (record in docs/RESEARCH.md).
  - **Model access:** subAPI is text only (tested 4 Dec: an image gives `400 "Only text message content is
    supported."`). Options: (A) a separate vision API key used only by `read_flyer`, everything else stays on
    subAPI (preferred); (B) local OCR (Tesseract/PaddleOCR) then subAPI, free but less accurate on flyer
    layouts; (C) move everything to a paid API via `.env`. Ask Shun/Arjun (Rise Up FAQ) before using any key.
