# ITC Recovery Agent

An agent that does the monthly GST input-tax-credit (ITC) reconciliation that junior accountants at
Indian CA firms do by hand. It compares a client's purchase register against GSTR-2B and decides what
ITC is safe to claim, what is at risk and why. It also lists what to fix in the books, and drafts the
follow-up emails to suppliers.

RiseUp 2027 · Engineering track · Week 1 (Frameworks). Built on **LangGraph**. Models are reached
through **[SubAPI](https://github.com/arjun-techjays/subAPI)** (an OpenAI-compatible gateway on a
Claude subscription). **All data is synthetic.**

```text
$ uv run itc run case_00
▶ graph agent · case case_00 · model claude
         tool  reconcile_exact    0.1ms → {"books_rows": 7, "gstr2b_rows": 5, "exact_matches_cleared_by_code": 3, ...}   ← prepare node (code)
step  1 model   4.9s  4,878→143 tok → find_candidates({"row_ids": ["B02", "B03", "B04", "B06", "G03", "G05"]})
step  2 model   5.0s  7,200→456 tok → record_decisions({"decisions": [{"row_id": "B02", "category": "TYPO_MATCH", ...}]})
step  3 model   2.9s  7,798→99  tok → compute_itc_summary({})
step  4 model   3.7s  8,299→201 tok → draft_supplier_email(36AACCD5590R1ZY, [B03]), draft_supplier_email(33AAGFC2218M1ZM, [B04])
step  5 model   5.3s  8,750→388 tok → final answer
■ done (completed) · 5 model calls · 6 tool calls (0 rejected) · 36,925+1,287 tokens · 22.3s

Safe to claim now ₹40,050.00 · at risk ₹14,400.00 · next period ₹0.00 · not claimable ₹7,200.00
```

---

## 1. Problem statement

**Who the user is.** A junior accountant ("article assistant") at a small CA firm that files GST
returns for 20–200 small businesses. Every month, before GSTR-3B is due on the 20th, they reconcile
each client's books against GSTR-2B.

**The task.** Since January 2022, a business can claim ITC only on invoices its suppliers have
reported. Those invoices show up in the buyer's GSTR-2B (Section 16(2)(aa) of the CGST Act). Each
month the accountant must:

1. Line up the purchase register (exported from Tally or other accounting software) against GSTR-2B
   (downloaded from the GST portal).
2. Explain every row that doesn't match. The usual causes:
   - a typo in the invoice number or GSTIN
   - a supplier who hasn't filed yet
   - a supplier who filed late, so the invoice shows up in next month's 2B
   - a wrong rate or amount in the supplier's return
   - an invoice entered twice in the books
   - a bill that is missing from the books
3. Decide how much ITC to claim now, how much is at risk and how much moves to next month.
4. Chase the suppliers who are costing the client money.

Today this is VLOOKUPs in Excel plus judgement, about 1–3 hours per client per month. The two
classic failures are under-claiming, which loses the client money, and over-claiming, which brings
notices, interest and penalties.

**What "done" looks like.** For one client and one month, every row has exactly one of these
decisions:

| Decision | Meaning | Effect on ITC |
|---|---|---|
| `MATCHED` | exact match, cleared by code | claim now |
| `TYPO_MATCH` | same invoice; books have a typo in the invoice number, GSTIN or date | claim now; fix books |
| `VALUE_MISMATCH` | same invoice, different taxable value or rate | claim the lower amount; chase the supplier if books are higher |
| `FILED_LATE` | invoice appears only in next period's 2B | claim next period |
| `NOT_FILED` | supplier hasn't reported it | at risk; chase the supplier |
| `DUPLICATE_IN_BOOKS` | entered twice in books | not claimable; delete the extra entry |
| `MISSING_IN_BOOKS` | in 2B but not in books | collect the bill from the client |

On top of the decisions, code computes these ITC totals: claim now, at risk, next period, not
claimable and missing in books.

The run also leaves draft emails (never sent) for exactly the suppliers who cost the client ITC,
plus a report the accountant can review in a few minutes. A human approves everything; the agent
files nothing and sends nothing.

**Why an agent and not a single LLM call?**

- **Scale.** A real month has hundreds of rows on each side, too many to paste into one prompt, and
  the LLM would then have to do the arithmetic, which it should never do.
- **Varying steps.** The work differs row by row and depends on what earlier steps found. Code
  clears the exact matches first. Then, for each leftover, the agent looks for near matches in this
  month's and next month's 2B, and may check the supplier master or GSTIN checksum. It picks a
  category, and if the decision breaks a rule (for example, the 2B row is already paired), it reads
  the rejection and revises.
- **Ordered actions.** Totals must be computed only after every row is decided, and emails depend on
  the decisions.

Tools keep the facts and the maths exact. The model supplies the judgement a VLOOKUP can't, such as:

- `INV-0042` vs `INV-042` is the same invoice, but `INV-0551` vs `INV-0552` is not;
- a November invoice in next month's 2B is not a late October one;
- the same number from a different PAN is a different supplier.

### Five example inputs and the expected behaviour

| Input (planted in the books / 2B) | Expected behaviour |
|---|---|
| Books `INV-0042`, 2B `INV-042`, same supplier and amount | `TYPO_MATCH` → claim; flag the books entry |
| Books invoice absent from both this and next month's 2B | `NOT_FILED` → ITC at risk; one draft email to that supplier |
| Books invoice absent from October 2B but present in November 2B | `FILED_LATE` → claim next month; no email |
| Same invoice entered twice in books, once in 2B | first `MATCHED`, second `DUPLICATE_IN_BOOKS` → not claimable |
| Supplier's 2B shows 5% where our invoice says 18% | `VALUE_MISMATCH` → claim the 5% amount, chase the difference |

These five, plus traps and mixed months, form the 13-case golden set (section 5).

---

## 2. Setup

Prerequisites: [uv](https://docs.astral.sh/uv/) (it installs Python 3.12 itself), Node 22+, and
Claude Code signed in on your machine (`claude` on PATH). SubAPI uses that sign-in.

```bash
# 1. Model gateway (once). SubAPI turns your Claude subscription into an OpenAI-compatible endpoint.
git clone https://github.com/arjun-techjays/subAPI.git ../subAPI
cd ../subAPI && cp .env.example .env
#    In ../subAPI/.env set: SUBAPI_DEFAULT_PROVIDER=claude and SUBAPI_IGNORE_UNSUPPORTED_PARAMS=true
npm run doctor && npm start          # leave it running: http://127.0.0.1:8787/v1
#    (if `node -v` is below 22 but Homebrew's node@22 is installed:
#     PATH=/opt/homebrew/opt/node@22/bin:$PATH npm start)

# 2. This project
cd ../riseup-itc-agent
cp .env.example .env                 # defaults point at SubAPI; no real key needed
uv sync
uv run itc check                     # one tiny model call to prove .env + gateway work
```

Any OpenAI-compatible Chat Completions endpoint works, such as OpenAI, Gemini's OpenAI endpoint or
Ollama. Set `LLM_BASE_URL`, `LLM_API_KEY` and `AGENT_MODEL` in `.env`. Keys live only in `.env`,
which is git-ignored.

## 3. Run the agent

```bash
uv run itc run case_00                       # LangGraph agent, live trace on the console
uv run itc run case_05 --engine raw          # the hand-written loop (no framework)
uv run itc run case_05 --engine rules        # no-model baseline (exact match only)
uv run itc run case_10 --model claude/haiku  # another model
uv run itc run path/to/your/case_folder      # your own data in the same file format
```

### Web UI (optional)

A local React page gives the same runs a visual front end. You pick a month and press **Run agent**,
then watch each step stream in live (code, AI, tool, guard). It then shows:

- the ITC summary cards
- a colour-coded decision for every invoice, with the agent's evidence
- the email drafts
- an answer-key check

The **Input data** tab shows the raw books and GSTR-2B. The **Test results** tab shows the eval table.

```bash
cd ui && npm install && npm run build && cd ..   # once (Node 20+)
uv run itc serve                                 # → http://127.0.0.1:8790
```

The UI calls the same `run_case()` as the CLI, so every UI run also writes a trace, a result and a
report to `runs/`. For UI development, run `cd ui && npm run dev` (port 5180, proxies `/api` to the
server).

Each run writes `runs/<run_id>/`:

- `trace.jsonl`: one line per event, in order. The event types are `run_start`, `llm_call`
  (latency, prompt/completion tokens, requested tool calls, text), `tool_call` (validated args,
  result, latency, error type), `guard`/`tool_error` notes and `run_end` (totals: model calls, tool
  calls, rejected calls, tokens, wall time, final ITC summary).
- `result.json`: decisions, ITC summary, email drafts and metrics, used by the evals.
- `report.md`: the accountant's report (ITC position, rows needing attention with evidence,
  drafts). See `examples/` for a committed sample run.

A case folder contains `case.json`, `books.csv` (Tally-like register), `gstr2b.json` and
`gstr2b_next.json` (trimmed copies of the portal's JSON shape: `docdata.b2b[].inv[].items[]`) and
`suppliers.json`. `answer.json` holds the ground truth, read only by the evals.

## 4. Architecture

```mermaid
graph TD
  subgraph Inputs
    B[books.csv<br/>purchase register]
    G[gstr2b.json<br/>this period]
    N[gstr2b_next.json<br/>next period]
    S[suppliers.json]
  end
  Inputs --> L[loader: flatten portal JSON,<br/>GSTIN checksum, ids B.. G.. N..]
  L --> WS[(Workspace<br/>decisions · drafts)]

  subgraph LangGraph StateGraph
    START((start)) --> P[prepare<br/>exact matches in code]
    P --> A[agent node<br/>ChatOpenAI → SubAPI]
    A -- tool calls --> T[ToolNode]
    T --> A
    A -- answer but work pending<br/>(max 2) --> NU[nudge] --> A
    A -- step cap --> ST[stop] --> E((end))
    A -- answer, nothing pending --> E
  end

  T -->|validated by pydantic| WS
  WS --> R[report.md · result.json]
  A -. every call .-> TR[trace.jsonl]
  T -. every call .-> TR
```

**The model decides, code calculates.** The six tools do all matching arithmetic and all money
maths. The model only picks a category per open row and decides whom to chase.

| Tool | What it does | Who decides |
|---|---|---|
| `reconcile_exact` | clears exact matches (GSTIN + invoice no. + value + rate) and lists open rows | code |
| `find_candidates` | for each open row, the 3 closest rows in this and next period's 2B, with evidence. Evidence: GSTIN relation, invoice-number similarity, same after format/OCR cleanup, same serial, value/rate/date differences, "already linked to", repeated numbers in books, GSTIN checksum | code gives evidence |
| `get_supplier` | supplier master lookup; unknown GSTINs return near matches | code |
| `record_decisions` | records categories in a batch and rejects invalid ones with a reason the model can act on. Examples: a 2B row is already paired; a link points at the wrong kind of row; code-cleared rows can't be overridden | **model** decides, code validates |
| `compute_itc_summary` | ITC totals from decisions; suppliers needing follow-up | code |
| `draft_supplier_email` | saves an email draft (never sent). It refuses rows that aren't `NOT_FILED`/`VALUE_MISMATCH` | **model** picks whom; code writes amounts |

**Guards already in place (Week 1):**

- a step cap (`AGENT_MAX_STEPS`, default 16, with LangGraph's recursion limit as a backstop)
- pydantic validation of every tool argument
- tool errors returned as plain sentences, never stack traces
- tools refuse to run out of order (nothing before the exact pass)
- a `prepare` node that does the deterministic step in code
- a finish guard: if the model stops while rows are open or a costly supplier has no draft, it is
  nudged with the exact calls still needed (at most 2 nudges)
- emails are drafts only

DECISIONS.md D11 explains how the eval found the failures these guards fix.

Three engines share the same tools, prompt, tracer and report, so their results can be compared
directly:

| Engine | File | Purpose |
|---|---|---|
| `graph` | `src/itc_agent/engines/graph.py` | the agent: LangGraph `StateGraph` with prepare / agent / tools / nudge / stop nodes |
| `raw` | `src/itc_agent/engines/raw_loop.py` | Tuesday's hand-written loop on the plain OpenAI SDK |
| `rules` | `src/itc_agent/engines/rules.py` | baseline with no model: exact match, everything else `NOT_FILED`. Shows what the judgement is worth |

## 5. Evals

```bash
uv run itc eval                       # LangGraph agent on all 13 cases (2 in parallel, ~3 min via SubAPI)
uv run itc eval --engine rules        # no-model baseline, instant
uv run itc eval --engine raw          # hand-written loop
uv run itc eval --cases case_05,case_12 --model claude/haiku
uv run itc eval --disable-tool find_candidates   # ablation: a weakened agent must score lower
uv run itc gen                        # regenerate data/cases from src/itc_agent/synth.py
uv run pytest -q                      # fast unit tests of the deterministic tools (no model calls)
```

The golden set (`data/cases/case_00..case_12`) is generated with a fixed seed, so ground truth is
known by construction. Each case plants specific problems:

| Case | What it tests |
|---|---|
| case_00 | the demo month: match, format typo, non-filer, value mismatch, duplicate (₹61,650 → claim ₹40,050) |
| case_01 | clean month: the agent must not invent problems or emails |
| case_02 | two late filers, plus a supplier who filed November invoices but not the October one (trap) |
| case_03 | GSTIN mistyped by one digit (fails checksum); financial-year format variant in the invoice number |
| case_04 | value mismatches both ways (5% vs 18% → chase; 2B higher than books → no chase) |
| case_05 | `INV-0551` matched but `INV-0552` (same supplier and amount) is genuinely unfiled (trap); a real duplicate |
| case_06 | bills in 2B that are missing from books; one non-filer |
| case_07 | same invoice number and amount from two different suppliers: must not be paired (trap) |
| case_08 | OCR / data-entry typos: letter O for zero, I for one, missing zeros |
| case_09 | supplier stopped filing: three invoices → one email covering all three |
| case_10 | mixed: duplicate, late filer, wrong rate, missing zero |
| case_11 | bigger month (20 rows): two non-filers, a missing bill, a GSTIN typo, a late filer |
| case_12 | a duplicate typed with a different number format (looks like a typo match, but the 2B row is taken) |

**A case passes only if all four checks pass:**

- **rows:** every graded row has the right category and link
- **totals:** all five ITC numbers match
- **emails:** drafts go to exactly the right suppliers, covering exactly their rows
- **finished:** no step cap hit, no crash, nothing left open

The runner also reports row accuracy, model calls, tokens and seconds per case, and writes
`evals/results/<timestamp>_<engine>.json` and `latest_<engine>.json`.

### Latest results

<!-- RESULTS:START -->
Run on 2026-12-04 through SubAPI. Each row is one run of all 13 cases, 2 in parallel. The raw JSON
is in `evals/results/`.

| Engine / model | Cases passed | Row accuracy | Model calls / case | Tokens / case | Seconds / case |
|---|---:|---:|---:|---:|---:|
| `rules` (no model, exact match only) | 3/13 | 76% | 0 | 0 | 0 |
| `raw` loop · Sonnet (`claude`) | 13/13 | 100% | 5.5 | 45,140 | 24.6 |
| `graph` · Haiku, **before** the D11 fixes | 10/13 | 92% | 5.4 | 49,370 | 28.6 |
| `graph` · Haiku, after the fixes | 13/13 | 100% | 4.6 | 36,677 | 22.3 |
| **`graph` · Sonnet, after the fixes** | **13/13** | **100%** | **4.5** | **38,910** | **22.3** |
| `graph` · Sonnet with `find_candidates` disabled (ablation) | 5/13 | 86% | 4.0 | 32,101 | 33.6 |

What the table shows:

- **The judgement is worth something.** Exact matching alone passes 3/13. It only gets right the
  months where "pair nothing" happens to be correct.
- **The evals notice a weakened agent.**
  - Without its evidence tool the agent drops to 5/13. It leaves rows open rather than guessing,
    which the finish check fails.
  - Haiku before the harness fixes scored 10/13.
- **Haiku's failures led to the harness fixes** (DECISIONS.md D11):
  - it claimed a tool "isn't available"
  - it skipped the exact pass
  - it forgot an email draft

  After the fixes, both models pass, with fewer model calls.
- **Known gaps:**
  - one run per configuration, so variance is not measured yet
  - 13 cases with 1–5 planted problems each
  - Week 2/3 will add adversarial and larger months
<!-- RESULTS:END -->

## 6. Repo layout

```text
src/itc_agent/
  cli.py            itc check | run | eval | gen | graph | serve
  data.py           case loader (CSV + portal-style JSON → Invoice rows)
  domain.py         GSTIN checksum, invoice-number normalisation, similarity features, ₹ formatting
  tools.py          Workspace + the 6 tools + one validated, traced dispatch path
  prompts.py        system prompt
  engines/          graph.py (LangGraph) · raw_loop.py (no framework) · rules.py (baseline)
  runner.py         one case → trace.jsonl, result.json, report.md
  report.py         accountant's report
  evals.py          golden-set runner and grader
  synth.py          synthetic case generator (ground truth by construction)
  trace.py          JSONL + live console tracer (+ live listener for the UI)
  server.py         FastAPI: /api/cases, /api/runs (+ SSE event stream), /api/evals; serves ui/dist
ui/                 React + Vite + TypeScript front end (optional; `itc serve` serves the build)
data/cases/         13 golden cases
evals/results/      eval outputs (committed as evidence)
examples/           a committed sample run (trace + report)
DECISIONS.md        dated decisions and the Week 1 reflection
```

## 7. Known limitations

These are the plan for Weeks 2–3:

- Rows are invoice-level, with one rate per invoice. Not yet handled: credit and debit notes,
  amendments (B2BA), import of goods (IMPG), reverse charge, and Rule 37A reversals.
- QRMP suppliers who don't use IFF legitimately show up only in the quarter's last 2B. The data
  avoids this case for now, because the right answer needs a policy choice.
- `find_candidates` output grows with the open rows. A 500-row month needs paging or summarising
  (Week 2: context management).
- SubAPI calls are slow (3–9 s each), so the agent is designed to need about 6 model calls per
  month regardless of size, by batching.
- All data is synthetic. The company, supplier names, GSTINs and people are invented, and emails use
  the reserved `.example` domain.
