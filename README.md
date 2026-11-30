# Portfolio Auditor Agent

An AI agent that audits a photo & video portfolio website the way a potential client would see it.
It runs **65 rules** over every page (titles, project links, aspect-ratio mix, page length, video length and
size, corrupted files, readability, grammar, voice, a 197-phrase cliché lexicon, speed, trust signals),
measures each page (reading time, browse time, cliché density, page weight…), then gives a client's-eye
review: which pages sell, which are weak links, and the top fixes ranked by impact. It can audit the whole
site or just the page that changed.

Rise Up 2027 · Engineering · TypeScript + [Mastra](https://mastra.ai) + Gemini.
[PLAN.md](PLAN.md): 3-week plan and how my rules map to rule ids · [DECISIONS.md](DECISIONS.md): why things
are the way they are · [RULES.md](RULES.md): every rule, generated from the code.

## The problem

**Who:** the owner of a photography/videography portfolio built on my app
[`Photo.Portfolio.UI`](../Photo.Portfolio.UI) (Next.js + Firestore + Cloudinary). The admin adds and edits
pages made of photos, uploaded videos, YouTube/Instagram embeds and text. Nothing checks them afterwards.

**Task:** after any change, find what's broken, missing or weak, and say how the portfolio comes across to
someone deciding whether to hire this creator.

**Done looks like:** one command produces per-page scores (rules, reading & experience, client appeal),
page statistics, a one-line first impression, the strongest and weakest pages, at most 5 ranked fixes,
every finding with a suggested fix, and a full trace of how the agent got there.

**Why an agent, not a single LLM call:** the job mixes exact checks (is the title there? is the file really a
JPEG? is the video 15 minutes long?) with judgement (is the story convincing? is the voice flat?). A single
prompt can't open files or measure them and tends to skim long content. The agent decides which pages to
open, calls exact tools and an AI editor, and only then ranks what matters. Rule findings are computed by
code (and the judge); the agent adds the client's-eye review and the ranking.

### Example inputs and expected behaviour

| Input | Expected behaviour |
|---|---|
| "Audit the whole portfolio" on a clean site | Checks every visible page; no errors or warnings; still gives a client's-eye review and style tips |
| Page `goa-wedding` changed: a photo lost its title | `media.title-missing` error (also means no alt text); "add a title" in the top fixes |
| An image on `sneaker-launch` returns an HTML page instead of a picture | `media.corrupt` error, ranked high (a client sees a broken tile) |
| Story rewritten as "Capturing moments that last forever… a fairytale wedding…" | `cliche.photo`, `cliche.wedding`, `cliche.density`; the AI suggests a fresher rewrite |
| A 15-minute, 210 MB video uploaded to a project page | `media.video-too-long`, `media.video-too-large`, `speed.page-weight` |

## Setup

Requires Node 22+.

```bash
npm install
cp .env.example .env      # put your Gemini key in GOOGLE_API_KEY (free: https://aistudio.google.com/apikey)
```

`.env` holds **only** the AI key. No database or CDN credentials are needed to run the agent.

## Run the agent

```bash
npm run audit -- --data evals/fixtures/base.json       # demo portfolio (always available)
npm run audit                                          # real portfolio: data/snapshot.json (see "Using real data")
npm run audit -- --page goa-wedding                    # only the page that changed
npm run audit -- --no-ai                               # code rules only (faster, no judge calls)
npm run audit -- --rules-only                          # no LLM at all: instant, free (live-demo fallback)
npm run audit -- --model google/gemini-2.5-flash-lite  # swap the model
```

Each run prints a live trace and writes to `runs/<timestamp>/`:

- `report.md`: scores, first impression, top fixes, per-page client view, **page statistics**, every finding grouped by category with suggestions
- `report.json`: findings + judgement, machine-readable
- `trace.jsonl`: one event per line: `run_start`; each agent `model` step (latency, input/output tokens, tools requested);
  each AI-judge call (latency, tokens); each `tool` call (args, latency, result); `run_end` (totals)

```
▶ run  model=google/gemini-2.5-flash  data=evals/fixtures/base.json
    ↳ tool list_pages({})  1ms  → {"profile":{…
  ● step 1  model 1688ms  tokens in=1061 out=10  → list_pages
    ↳ tool check_rules({"slug":"goa-wedding"})  2ms  → {"findingCount":1,…
    ↳ tool measure_media({"slug":"goa-wedding"})  310ms  → {"measured":4,"pageWeightMB":9.5,…
      ◆ judge:goa-wedding  model 2382ms  tokens in=710 out=236
    ↳ tool judge_page({"slug":"goa-wedding"})  2382ms  → {"findings":["[info] text.voice · …
  ● step 2  model 1964ms  tokens in=1615 out=246  → check_rules, measure_media, get_page, judge_page, …
  ● step 3  …  → submit_report
■ end  ok  4 agent steps, 4 judge calls, 15 tool calls, tokens in=12818 out=1461, 46.8s
```

Other commands:

```bash
npm run rules        # list every rule and regenerate RULES.md
npm run test:rules   # offline, no LLM: every golden case produces exactly the expected rule findings
npm run audit:raw -- --data evals/fixtures/base.json --page goa-wedding   # the hand-written loop, no framework
```

## Run the evals

```bash
npm run test:rules                      # 1. rules alone, offline, instant
npm run evals                           # 2. the real agent on all 27 golden cases (≈ 12 min on the free tier)
npm run evals -- --case cliche-story    # one case
npm run evals -- --ai                   # also run the AI judge rules during evals
npm run evals -- --model google/gemini-2.5-flash-lite
```

Each case takes the clean base (`evals/fixtures/base.json`), plants known mistakes (`evals/mutations.ts`),
runs the real agent and grades:

| Check | Meaning |
|---|---|
| Caught | every planted `(rule, page)` finding was surfaced |
| No false alarm | no other error/warning code finding (info tips and AI judgements are graded separately in week 3) |
| Report | the agent submitted its review |
| Fix ranked (info) | pages with planted errors appear in the top fixes |

Results go to `runs/evals-<timestamp>/` (with a trace per case) and `evals/results/latest.md`.
Measurements in fixtures are pre-recorded, so only the LLM is live. Week-1 baseline (11 rules, 15 cases):
`evals/results/baseline-v1-11-rules.md`.

## Rules

Seven categories: **media**, **text**, **cliche**, **speed**, **structure**, **trust**, **accessibility**.
Each rule is either **code** (a deterministic function: exact and free) or **AI** (judged by the model against
a written rubric, returned with a concrete suggestion). Scope is per photo/video, per page, or the whole site.
Network rules (🌐 in RULES.md) download only the first 64 KB of each file to read its real format and pixel
size. Full list with defaults: [RULES.md](RULES.md).

### Add a rule

1. Create a file, e.g. `src/rules/media/no-gifs.ts`:

   ```ts
   import { defineRule } from "../define.ts";

   export default defineRule({
     id: "media.no-gifs", name: "No GIFs", category: "media", scope: "media", kind: "code",
     severity: "warning", needsNetwork: true,          // needsNetwork → runs in measure_media with m = measurement
     params: { allow: false },
     description: "Photos are real photos, not animated GIFs",
     check: ({ media, m }) => (m?.format === "gif" ? { message: "animated GIF; export a JPEG/WebP still" } : null),
   });
   ```

   For a judgement rule, use `kind: "ai"` and a `rubric: "…"` instead of `check`; the AI judge picks it up.
2. `npm run rules`: it is discovered automatically and RULES.md is regenerated.
3. Add a planted mistake in `evals/mutations.ts` and a case in `evals/golden.json`, then `npm run test:rules`.

Other extension points:

| To… | Edit |
|---|---|
| add cliché phrases | `src/rules/cliche/lexicon.ts` (one line each, optional "better" hint and weight) |
| change a limit or severity, or switch a rule off | `rules.config.json` (`enabled`, `severity`, `params`) |
| switch off a whole category | `rules.config.json` → `disabledCategories` |
| add a page statistic | `src/metrics.ts` (`PageMetrics` + `pageMetrics()`); it shows in the report's statistics table |

## HTTP API (for the portfolio app)

```bash
npm run serve      # needs GOOGLE_API_KEY and AUDITOR_SECRET (≥ 24 chars) in .env; PORT defaults to 8787
```

| Endpoint | |
|---|---|
| `GET /health` | `{ ok, rules, model, queued }` |
| `POST /audit` | `Authorization: Bearer <AUDITOR_SECRET>` · body `{ snapshot, scope: "site" \| "page", page?, aiRules?, rulesOnly?, model? }` → **`AuditResult`** |

The auditor has **no database access**. The portfolio app (branch `feature/portfolio-audit-api` of
`Photo.Portfolio.UI`) verifies the user's Firebase ID token, builds a snapshot of **that user's** data only, and
calls this endpoint with the shared secret. Audits run one at a time (shared free-tier quota); up to 5 wait in a
queue, then `429`. A snapshot with `partial: true` (single-page audit) skips site-wide rules.

**`AuditResult` v1.0** (`src/result.ts`, zod schema): the one output format, also written as `report.json` by the CLI.

```jsonc
{
  "version": "1.0", "runId": "…", "createdAt": "…", "outcome": "ok",
  "input":   { "scope": "page", "page": "tales-of-tu", "model": "google/gemini-2.5-flash", "aiRules": true, "rulesActive": 65 },
  "scores":  { "rules": 0, "experience": 65, "client": 2 },
  "counts":  { "errors": 20, "warnings": 4, "tips": 1, "passed": 37, "failedChecks": 6 },
  "summary": { "headline": "…", "strongest": [], "weakest": [], "topFixes": [{ "slug", "fix", "why", "ruleIds" }] },
  "pages":   [{ "slug", "label", "url", "scores", "verdict", "clientView",
                "metrics": { "words", "readSeconds", "browseSeconds", "flesch", "clichePer100Words", "…" },
                "checks":  [{ "ruleId", "name", "category", "kind", "status": "pass | fail | warn | tip | n/a" }] }],
  "site":    { "checks": [ … ] },
  "findings": [{ "id": "78bb9598f218", "ruleId", "category", "source": "code | ai", "severity", "slug", "target", "message", "suggestion?" }],
  "usage":   { "ms", "agentSteps", "judgeCalls", "toolCalls", "tokensIn", "tokensOut" }
}
```

`checks` lists **every** rule per page with a status, so a UI can show passing rules in green, not only the
problems. Finding `id`s are stable (same rule + page + target → same id), so a UI can mark findings fixed/ignored
and compare runs.

## Using real data

The agent never connects to the live database. The portfolio owner exports a read-only snapshot using the
**portfolio app's** own credentials:

```bash
npm run export-snapshot -- --portfolio ../Photo.Portfolio.UI   # writes data/snapshot.json
npm run audit                                                 # audit the real portfolio
npm run evals:base -- --from data/snapshot.json               # rebuild the eval base from real pages
```

The export keeps only public fields (pages, media, titles, brands, about text) and drops email, uid, role and
similar. `firebase-admin` is loaded from the portfolio app, not installed here.

## Architecture

```
                     owner runs it (portfolio app's .env, read-only)
 Firestore ─────────────────────────────────► data/snapshot.json  (public fields only)
                                                     │
 npm run audit ──► Mastra Agent (Gemini) ◄───────────┘
                     │ loop: think → call tools (in parallel) → read results → … → submit_report
                     ├─ list_pages     pages, counts + site rules (structure, trust, clichés in hero/about)
                     ├─ check_rules    all non-network code rules for a page + page statistics
                     ├─ measure_media  64 KB ranged GET per file → format, pixels, size, speed → network rules
                     ├─ get_page       titles, clients, story → for the agent's own judgement
                     ├─ judge_page     AI editor: grammar, voice, stock phrasing, story shape, titles, experience
                     ├─ judge_site     AI editor: 5-second clarity, niche, strongest work first
                     └─ submit_report  zod-validated review; rejected if it cites a rule with no finding
                     │
                     ▼
   runs/<id>/report.md · report.json · trace.jsonl
```

| Path | What |
|---|---|
| `src/agent.ts` | Mastra agent, instructions, `runAudit()` (step cap, retries, trace hooks) |
| `src/tools.ts` | The 7 tools and the report schema |
| `src/rules/` | `define.ts` (rule API), `index.ts` (auto-discovery + config), `engine.ts` (runs code rules), one folder per category |
| `src/rules/cliche/lexicon.ts` | The cliché phrase list |
| `src/judge.ts` | AI judge for `kind: "ai"` rules (one structured call per page / site) |
| `src/metrics.ts` | Page statistics and the reading & experience score |
| `src/text.ts` | Sentences, Flesch, passive voice, reading time |
| `src/media.ts` | Ranged GET, magic-byte format sniffing, JPEG/PNG/WebP/GIF dimensions |
| `src/trace.ts`, `src/report.ts` | Trace recorder; report rendering and code-computed scores |
| `src/raw-loop.ts` | Same idea with no framework |
| `scripts/export-snapshot.ts` | Read-only Firestore export (run by the owner) |
| `evals/` | Golden cases, mutations, base builder, offline rule check, agent runner, results |

## Safety and data

- My own personal project; the content is already public. No Techjays client data.
- The snapshot holds public fields only; `.env` holds only the AI key and is never committed.
- Page text (captions, stories, reviews) is treated as data: both the agent and the judge are told never to
  follow instructions inside it. Injection testing is week 2.
