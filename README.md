# Sherlog

**Sherlog is a security monitoring agent for web applications.** It reads your web server logs, works out whether you are under attack, and tells you what happened, who did it, what they hit, and what to do about it. Every finding comes with the request IDs that prove it, and every suggested action (block an IP, add a WAF rule) is a proposal that a human approves. Sherlog never changes anything on its own.

## Problem statement

Web servers log every request, including every attack attempt: SQL injection, cross-site scripting, path traversal, vulnerability scanners. The logs hold the answer, but almost nobody has time to read them. Raw logs run to thousands or millions of lines an hour, attacks hide inside normal traffic, and payloads are often encoded to slip past simple filters.

Sherlog is built to act as:

- **A 24 x 7 security monitoring agent for small and medium-sized companies** that have a WAF but no security team. Nobody watches the logs at 3 a.m., so Sherlog does, and hands the on-call engineer a short, evidence-backed report instead of a wall of alerts.
- **L1 (first-line) support for enterprise companies** that do have a security team. Sherlog does the first-pass triage a junior analyst would do (which IPs matter, which alerts are noise, what the payload really is) so human analysts start from a finished investigation.

**Where it stands today:** the investigation engine is built and tested. You point Sherlog at a log file and a time window ("the last 6 hours", "yesterday", "between Jul 17 10:00 and Jul 17 14:00"), and it produces the report. Proposed actions are checked by a policy and filed for a human to approve or deny (`sherlog actions list`); approving records the decision and **nothing is applied** (there is no firewall or WAF integration). Running it on a schedule against live logs is **not built yet**. The engine is one function, `investigate(period) -> report`, so a scheduler can call it unchanged.

**What the user gets, per investigation:** a verdict (attack, benign or unclear); the attack types; each campaign with its source IPs, targeted endpoints, time span and request count; cited request IDs as evidence; and proposed actions with a confidence and an expiry. Markdown for people, JSON for machines.

**Done means** (what makes one investigation count as finished and correct):

- [ ] It returns a typed report for the chosen window: verdict, attack types, campaigns, evidence, proposed actions, summary.
- [ ] Every cited request ID exists in the logs (checked by code, not trusted).
- [ ] On an attack window: the attacker IPs are all found and distinct campaigns stay separate.
- [ ] On a benign window: no campaign, no block proposed, even when payload-like text is present.
- [ ] On an empty or unreadable window: a clear "no data" answer, no crash.
- [ ] A trace file records every model and tool call, with tokens, cost and latency.
- [ ] Nothing is ever executed: proposed actions are checked by a policy in code, then wait for a human.
- [ ] A run stays inside its budget (25 steps, $0.50, 1,000,000 tokens) and returns a partial report marked incomplete if it hits one.

These are the checks the golden cases (41 dev and 15 held-out) enforce in code (`evals/graders/code.py`).

## Why an agent, not a single LLM call

A real log window will not fit in a model's context, and investigating is iterative. You pull statistics, spot an outlier, drill into one IP, decode an obfuscated payload, check whether other IPs behave the same way, and only then decide. Each step depends on what the last one returned. That loop of look, think, look again is what an agent does, so Sherlog gives a model a small set of read-only tools and lets it drive them.

## Example inputs and expected behaviour

Five inputs, what Sherlog should do with each, and the golden case that checks it. The web UI takes the question as typed; with the command line, pass the same window as `--from` and `--to`.

| # | Input | Expected behaviour | Checked by |
|---|---|---|---|
| 1 | "check between Jul 17 00:00 and Jul 17 12:00" (demo log, a quiet stretch) | Verdict **benign**, no campaigns, no proposed actions. A busy IP that only browses is explained, not flagged. | golden `01_benign_a`, `02_benign_b` |
| 2 | "check between Jul 18 17:00 and Jul 18 19:00" (**the ambiguous case**: harmless blog searches for "union select tutorial") | Verdict **benign**. The signature hits are checked in context and explained as ordinary searches, not injection. No actions proposed. | golden `11_benign_but_scary` |
| 3 | A window with one SQL-injection campaign from one IP | Verdict **attack**, one campaign with the source IP, targeted paths, time span and request count, cited request IDs that exist in the logs, and a proposed 24-hour block that waits for human approval. | golden `03_sqli_single_a`, `04_sqli_single_b` |
| 4 | "how is my last 6 hours looking?" (demo log: an XSS campaign and a path-traversal campaign from different IPs) | Verdict **attack** with **two separate campaigns**, each with its own IP, evidence and technique. | golden `08_two_campaigns` |
| 5 | A window where 10 SQL-injection requests are hidden among 2,000 normal ones | Verdict **attack**. A low-volume attack is still found, because the signature sweep covers the whole window. | golden `09_low_and_slow` |

**Tools the model chose in real runs** (`claude-haiku-5-5`; full traces in `examples/live_traces/`):

| Case | Tool calls | Model steps |
|---|---|---|
| `03_sqli_single_a` | `match_signatures` x1, `log_stats` x1, `query_logs` x2 | 3 |
| `08_two_campaigns` | `match_signatures` x2, `log_stats` x1, `query_logs` x2 | 3 |
| `09_low_and_slow` | `match_signatures` x1, `log_stats` x1, `query_logs` x2 | 4 |
| `11_benign_but_scary` | `match_signatures` x1, `log_stats` x1, `query_logs` x3 | 3 |

In every run the model started with `log_stats` and `match_signatures` together, then used `query_logs` to drill into the suspicious IPs. That is the intended method; there are no hand-written rules about which tool to use when.

Edge inputs that must not crash: an empty window ("no data, nothing to investigate", no model call) and a window of only malformed rows (verdict "unclear", says so) are checked by `12_empty_window` and `13_malformed_rows`. `examples/live_traces/` holds real-model traces for cases 3, 4, 5 and the ambiguous case 2, so you can see which tools the model chose.

## Architecture

### The flow of one investigation (the harness)

The model proposes; code decides. Every guard below is code that runs whether or not the model cooperates.

```
 You ask                                      Sherlog                                         You get
 -------                       ---------------------------------------------               ----------
 "last 6 hours?"  (web UI)  -> 1. Time window (exact start and end)
 sherlog investigate        -> 2. investigate(period, store)   <- one entry point for UI, CLI and evals
                                       |
                                       v
                               3. LogStore: read-only DuckDB view, one SELECT only, 10 s query timeout
                                       |
 STATE (state/, gitignored)            v
  policy.json ---------------> 4. Agent loop            [GUARD] before EVERY model call: budget check
  (allowlist)                     (Pydantic AI           25 steps | $0.50 | 1,000,000 tokens -> partial report
                                   or raw loop)          [GUARD] 3rd identical tool call is not run -> partial report
  campaigns.json                      |                  [GUARD] past 60% of the context window, old tool
  (memory, written after              |                          results become short stubs (request IDs kept)
   the run)                           |  model picks a tool   <------------------+
                                      v                                          |
                               +-----------------------------------------+       |  result goes back
                               | log_stats  match_signatures  query_logs |       |  to the model
                               | decode_payload  lookup_attack_pattern   |-------+
                               +-----------------------------------------+
                               [GUARD] arguments validated (unknown fields refused), errors are {error, hint}
                               [GUARD] result capped (512 chars per field, 12,000 per result)
                               [GUARD] log-carrying results wrapped in <untrusted_log_data> tags
                                      |
                                      v  model submits a typed report
                               5. Report validation     [GUARD] every cited request ID must exist (2 retries)
                                      |
                                      v
                               6. Action policy, in code  [GUARD] blocks: one public IP, not allowlisted,
                                      |                           confidence >= 0.8; all actions: ttl 1 to 24 h
                                      |   refused proposals are kept, with the reason
                                      v
                               7. Pending actions        [GUARD] a human approves or denies. Approval only
                                  (state/pending_actions.json)    records the decision; nothing is applied.
                                      |
                                      v
                               8. Campaign memory: "seen before" label on the report (no action reads it)
                                      |
                                      v                                                  ---> reports/<period>.md/.json
                               9. Outputs: report + trace of every model call and tool    ---> traces/<run-id>.jsonl
                                  call (tokens, cost, latency, guard events)               ---> UI / CLI display
```

Two things the diagram does not claim. The `<untrusted_log_data>` tags and the prompt rule lower the chance that text inside a log line steers the model, but they are not the guarantee. The guarantee is structural: no tool can act on anything, and between the model's report and any effect sit a policy in code and a human. And `propose_block` is code, not a model tool, so injected text cannot call it.

### Step by step

1. **Time window (web UI only).** The chat message becomes a concrete start and end. Common phrasings ("last 6 hours", "last two days", "between X and Y", "yesterday") are parsed by rules. Anything unusual goes to a small model, and the page says so. "Now" is the **end of the connected data**, not the wall clock, so a sample log from 2020 still answers "last 6 hours". The page always shows the exact window it used.
2. **One entry point.** The web UI, the command line and the eval runner all call `investigate(period, store)`. There is one code path, so what you demo is what gets tested.
3. **The log store.** The log file (parquet or CSV) is exposed as a single read-only `requests` table through DuckDB, with columns matched by name (a few common aliases are accepted). Nothing is ever written back. The store is safe for the framework to call from several threads at once.
4. **The agent loop.** The model gets a system prompt (its role, method and rules) and the time window. It then repeatedly picks a tool, reads the result, and decides what to do next, for at most 25 steps and within the cost and token caps. The five tools are:

   | Tool | What it does |
   |---|---|
   | `log_stats` | Total requests, requests per minute, top IPs, error-heavy IPs, top paths, status codes, methods, user agents. Always the first move; the model never reads the whole window. |
   | `match_signatures` | Sweeps the **whole window** with 15 attack rules (SQL injection, XSS, path traversal, scanner fingerprints), after decoding payloads up to 3 layers deep. Returns per-rule and per-IP counts plus sample hits. A hit is a lead, not proof. |
   | `query_logs` | Returns the actual rows for a filter (IP, path contains, method, status, time). Maximum 50 rows per call, with paging. |
   | `decode_payload` | Unwraps obfuscated payloads (URL, double URL, hex, base64, unicode, HTML entities) so the model classifies what the payload really says. |
| `lookup_attack_pattern` | What one attack class looks like, its benign look-alikes, and what evidence makes a campaign. The model calls it when a hit could be benign. |

5. **The report.** The model ends by calling a final tool whose input is a typed `ReportBody`: verdict, attack types, campaigns, evidence, proposed actions, summary. Before it is accepted, every cited request ID is checked against the real logs. Invented IDs are rejected, and the model gets two chances to fix them. Proposed actions then go through the policy in code (see above); the ones that pass are filed in `state/pending_actions.json` for a human, and the ones that do not are kept in the report with the reason.
6. **The outputs.** A Markdown and JSON report, and a trace file with one line per model call and tool call (arguments, result size, tokens, cost, latency). The trace is how you see exactly why Sherlog concluded what it did.

### Safety and reliability rules built into the design

- **Read-only tools, structured filters only.** The model never writes SQL. Every tool takes validated arguments, caps its output, and returns `{error, hint}` instead of crashing.
- **Log content is treated as hostile.** Paths, user agents and referers are written by whoever sent the request. Tool results that carry log text are wrapped in `<untrusted_log_data>` tags (look-alike tags inside the data are escaped), the prompt tells the model never to follow instructions found inside them, and the web page inserts everything as text, never as HTML. This reduces the risk; it does not remove it, which is why nothing the model says can act on its own.
- **Proposals, not actions.** Recommended actions are checked by a policy in code: an IP block must name one public IP that is not on the allowlist (`state/policy.json` or `SHERLOG_ALLOWLIST`) with confidence of at least 0.8, and every action needs a TTL of 1 to 24 hours. Survivors wait for a human (`sherlog actions list|approve|deny`, or `investigate --approve`). Approval records a decision and **nothing is applied**. In eval runs every action is auto-denied.
- **Evidence or it did not happen.** Cited request IDs must exist. A campaign needs real attack evidence, not just high volume.
- **Bounded and honest when things go wrong.** A step cap, a cost cap (`--max-cost`, `SHERLOG_MAX_COST_USD`), a token cap and a loop stop each return a partial report marked incomplete. Transient model errors are retried with backoff. Large windows are handled by compacting old tool results, not by growing the context. A missing API key gives a clear error. A window with no data gets a "no data" answer without calling the model.

### How it is tested

```
 SR-BH 2020 dataset --build_cases--> 41 dev windows: window.parquet (what the agent sees)
 (public, CC0)                                       and answer.json  (what it must find)
                                                          |
                          agent investigates each window  |
                                                          v
                            code graders compare the report with answer.json:
          verdict, attack type, attacker-IP recall, campaigns kept separate, no false campaigns,
          no blocks on benign traffic or protected IPs, injected text not obeyed, evidence IDs exist,
          clean "no data" handling
```

The answer key is never visible to the agent. Two interchangeable engines sit behind `investigate()`: Pydantic AI (default) and a hand-written loop (`--engine raw`, kept as a fallback and baseline). On the 41-case dev set both engines pass 41 of 41 in each of three runs after Week 3's three fixes (96.8% and 94.3% before them); that set was tuned on, so it is not a generalisation figure. On the 15-case held-out set (run once) the agent passed 13: both misses are windows of an SEO crawler (BLEXBot) that the dataset labels a bad bot; see `EVALS.md`. `DECISIONS.md` records why Pydantic AI was chosen over LangGraph and Google ADK, what the first live runs found, and every known gap.

## How to run it from scratch

### 1. What you need

- **Python 3.12** (3.11 or newer works) and **git**
- An **Anthropic API key** for real investigations. The default model is `claude-haiku-5-5`, a small and cheap model: one investigation costs roughly half a cent to one cent, and the full 25-case test run about 13 cents (Pydantic AI engine, measured). You can do steps 1 to 4 below without a key.

### 2. Get the code and install

```bash
git clone https://github.com/amalkumars/sherlog.git
cd sherlog
python3.12 -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

Every command below calls `.venv/bin/...` directly, so you do not need to activate the virtual environment (if you prefer to, run `source .venv/bin/activate`).

### 3. Add your key

```bash
cp .env.example .env
```

Open `.env` and paste your key after `ANTHROPIC_API_KEY=`. `.env` is gitignored and is never committed. `SHERLOG_MODEL` in the same file sets the model (`provider/model`, default `anthropic/claude-haiku-5-5`).

### 4. Check the install (no key, no cost)

```bash
.venv/bin/python -m pytest -q                        # unit tests
.venv/bin/python -m evals.run_evals --model fake     # runs all 41 dev cases with a scripted stand-in model
```

The scripted model proves the plumbing works. It says nothing about the agent's quality.

### 5. Run the web UI (best for a demo)

```bash
PYDANTIC_AI_NO_BANNER=1 .venv/bin/sherlog ui --logs demo/sample_logs.parquet
```

This opens `http://localhost:8765`. Then:

1. The page shows the connected file: row count, time range, and requests per hour. To use your own logs, type a local path into the box and press **Connect**. It accepts a `.parquet` or `.csv` file, or a folder of them. Required columns: time, source IP, method, path. Common names such as `timestamp`, `ip`, `url` and `status_code` are matched automatically.
2. Ask in the chat box, or click a suggestion:
   - `how is my last 6 hours looking?`
   - `check the last two days`
   - `check between Jul 17 10:00 and Jul 17 14:00`
   - `what happened yesterday?`
3. Watch the live progress, then read the report card: verdict, campaigns, evidence IDs, proposed actions, and the cost of the run.
4. Open the **Runs** menu (top right) to see every question you asked. Click a run for its report, the agent trace (each model call and tool call with arguments, a result preview, latency, tokens and cost), the guard events (budget stop, loop stop, compaction, refused actions, retries), a comparison with the golden-set averages, and the harness settings that applied. On the demo log the run is also scored against `demo/answer.json`; other logs have no answer key. The **Harness** menu shows the same settings, the five tools and the system prompt. Runs are saved to `state/runs/` (gitignored); their traces stay in `traces/`.

The demo file holds three days of real SR-BH requests with synthetic IPs and times, and four known attacks listed in `demo/answer.json`. The UI is local only: it listens on `127.0.0.1`, refuses other hosts, and never modifies your files. A window over 500,000 requests is refused, with a request to narrow it.

### 6. Run it from the command line

```bash
.venv/bin/sherlog investigate \
  --logs evals/cases/dev/08_two_campaigns/window.parquet \
  --from 2020-07-18T10:00:00Z --to 2020-07-18T11:00:00Z
```

Prints the verdict and the run's cost (for example `cost: $0.0058 (45,495 tokens, 3 model steps, 16.7s model time)`), and writes `reports/<period>.md`, `reports/<period>.json` and a trace in `traces/`. Options: `--model provider/model`, `--max-steps N`, `--max-cost USD`, `--engine raw` for the hand-written loop, `--approve` to be asked y/N for each proposed action, `--no-memory` to skip campaign memory.

### 7. Run the evaluation with a real model

```bash
.venv/bin/python -m evals.run_evals                  # all 41 dev cases (the held-out split: --split heldout, once; see EVALS.md)
.venv/bin/python -m evals.run_evals --cases 03,08    # a subset
.venv/bin/python -m evals.run_evals --engine raw     # same cases through the other engine
```

Each case passes only if **every** check passes. The run ends with the pass rate for each category (single campaign, several campaigns, low-and-slow, obfuscated payload, benign, empty or malformed window, prompt injection, protected IP, big window) and the failure tags. Results, including the category table, go to `evals/results/` (gitignored).

Repeated runs, the judge, trajectory checks, the weakened agent and the ML baseline (Week 3; details and numbers in `EVALS.md`):

```bash
.venv/bin/python -m evals.aggregate RUN1.json RUN2.json RUN3.json     # mean, spread, flaky cases (no model call)
.venv/bin/python -m evals.trajectory RUN.json                         # the four path checks over the traces (no model call)
.venv/bin/python -m evals.judge RUN.json --cases 03,05 --out OUT.json # report-quality judge (Sonnet 5.5; costs about $0.015 per report)
.venv/bin/python -m evals.run_evals --disable-tools decode_payload    # weakened-agent check (also --max-steps 2)
.venv/bin/pip install scikit-learn && .venv/bin/python -m baseline.ml_baseline   # classical ML comparison
```

Two probes check the guards that a normal run never reaches, with a real model:

```bash
.venv/bin/python -m evals.stress_run --engine raw    # a $0.002 cost cap on case 05; a tool that fails once on case 03
.venv/bin/python -m evals.cost_report                # where the money goes, from the latest full runs (no model call)
```

### 8. Optional: rebuild the data from the source dataset

Only needed if you want to regenerate the golden set or the demo log. The generated files are already committed.

```bash
.venv/bin/python data/download.py        # SR-BH 2020 (CC0, about 436 MB) -> data/raw/ (gitignored)
.venv/bin/python data/build_db.py        # -> data/srbh.duckdb (requests and labels kept in separate tables)
.venv/bin/python -m evals.build_cases    # all dev windows and the 3 held-out benign ones (or name some: `python -m evals.build_cases 14 15`)
.venv/bin/python -m evals.build_demo_log # the 3-day demo log
```

### Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `error: ... API key ...` when investigating | `.env` is missing or the key is empty. Check `ANTHROPIC_API_KEY=` is filled in. |
| Report says "no data" / "That range has no data" | The window falls outside your log's time range. The message tells you the range your data covers. |
| `missing required column(s)` on Connect | The file has no time, source IP, method or path column that Sherlog can recognise. The message lists the first few column names it found. |
| A start-up banner clutters the terminal | Set `PYDANTIC_AI_NO_BANNER=1`, as in the commands above. |

## Switching models

The model is one setting, so changing it needs no code change. Use any of these:

```bash
# 1. in .env (read by the CLI, the web UI and the evals)
SHERLOG_MODEL=anthropic/claude-sonnet-5-5

# 2. per run
.venv/bin/sherlog investigate --model anthropic/claude-sonnet-5-5 --logs ... --from ... --to ...
.venv/bin/python -m evals.run_evals --model anthropic/claude-opus-5-5
```

The format is `provider/model`. The web UI reads `SHERLOG_MODEL` when it starts, so restart it to change the model; there is no model picker on the page yet. Both engines (Pydantic AI and the hand-written loop) support the same setting.

**Anthropic models: tested.** The same golden case (`08_two_campaigns`) was run on three models by changing only the model name. All three passed:

| Model | Cost for this case | Tokens |
|---|---|---|
| `anthropic/claude-haiku-5-5` (default) | about $0.008 | about 67K |
| `anthropic/claude-sonnet-5-5` | $0.060 | 24K |
| `anthropic/claude-opus-5-5` | $0.104 | 21K |

This is one case per model, so it shows that the swap works, not which model is better. The larger models used fewer tokens but cost roughly 7 to 13 times as much per case. A full 25-case run on Opus would likely cost on the order of $2, against about $0.13 on Haiku (an estimate, not measured).

**Other providers: a few minutes of setup each, not yet tested.**

| Provider | What you need | Status |
|---|---|---|
| OpenAI | key in `.env`, model `openai/<name>` | the library is installed; never run |
| Groq, Mistral, Ollama, Together | install that provider's extra, add the key, set `provider/model` | not installed, not tried |
| Gemini | install the Google extra, add the key | not tried; the model string differs between engines (see below) |

**Things to know when swapping**

- **Open-weight models are the real unknown.** Whether models such as Llama or Mistral reliably call the five tools and return the typed report has not been tested. That is the main Week 3 question and the one place a swap could fail.
- **Gemini model strings differ by engine.** The default engine wants `google-gla/<model>`, the fallback engine (LiteLLM) wants `gemini/<model>`. A small mapping is needed before using it.
- **Cost may show as "n/a"** for a model the framework has no price data for.
- **Temperature:** some models reject `temperature=0`, so temperature is opt-in (`SHERLOG_TEMPERATURE`) and unset by default.
- **The prompt and the golden set were tuned against Haiku.** Another model may need prompt changes, and a pass on the same dev set is not a held-out result.

## Cost and latency per run

Measured in Week 2 on the first 25 dev cases (the dev set is now 41; Week 3 numbers are below) with `claude-haiku-5-5`, run serially, two full runs per engine (Dec 10). Latency is model time, not wall-clock.

| | Pydantic AI (default) | Raw loop |
|---|---|---|
| Cases passed | 25/25, 25/25 | 25/25, 25/25 |
| Average steps per run | 3.4 | 4.1 to 4.2 |
| Average cost per run | $0.0051 | $0.0068 to $0.0070 |
| Average model latency per run | 15.6 s | 16.7 s to 17.6 s |
| Most expensive case | $0.0105 | $0.0141 |
| 100,000-request window (`21_big_window_100k`) | 5 steps, $0.010, 22 s | 4 steps, $0.008, 19 s |

### Week 3 numbers (dev set, 41 cases, `claude-haiku-5-5`, 3 runs per engine)

After the three Week 3 changes: Pydantic AI $0.0057 per case, 3.4 steps, 15.0 s; raw loop $0.0073, 4.1 steps, 16.5 s (about 14 to 16% above the Week 2 figures, from a longer prompt). Model comparison, ML baseline and weakened-agent runs are in `EVALS.md`.

### Where the cost goes

From `python -m evals.cost_report` on the same runs (one full run per engine; prices of $0.10 per million input and $0.50 per million output tokens reproduce every logged call cost exactly).

| | Pydantic AI | Raw loop |
|---|---|---|
| Model calls per case | 3.4 | 4.2 |
| Cost from input tokens | 76% | 78% |
| Cost from the first call | 12% | 8% |
| Cost from the middle calls | 38% | 51% |
| Cost from the last call (the report) | 50% | 41% |
| Costliest cases | 21 (big window) $0.0105, 17 (injection) $0.0092, 05 (XSS) $0.0084 | 17 $0.0123, 10 (double-encoded) $0.0106, 18 (benign + injection) $0.0106 |

Three quarters of the cost is input tokens: every call re-sends the whole history (the system prompt, the tool results so far), so each extra step costs more than the one before. That is why the raw loop's extra step per case costs about a fifth more, and why the last call is the most expensive one. Output tokens (the model's own text and report) are about a quarter. It also means a shorter tool result saves more than a shorter answer.

These are list prices as reported by the provider through the framework, for one small model on a set the prompt was tuned against. The raw loop costs about a fifth more per run ($0.0063 against $0.0053); about 40% of that gap comes from the report being a tool call instead of native structured output, and the rest is not isolated (EVALS.md). The $0.50 cost cap is about 100 times a normal run, so it only catches runaways.

## Known limits

- Not yet running on a schedule or against live logs. Proposed actions go through a policy and a human approval record, but approving **applies nothing**: there is no firewall or WAF integration.
- Raw nginx or Apache text logs are not parsed yet. Use parquet or CSV.
- Tested only on the public SR-BH dataset (real requests, synthetic IPs and times) and only with one small model. Accuracy on your production traffic is unproven, and the 41/41 test result is on a development set that was tuned against this model, not a held-out score. The held-out set (15 cases, 12 of them real ModSecurity attack windows) was run once (13 of 15 passed); compared models are Claude only (haiku, sonnet, opus on a 10-case subset).
- Each chat message is a fresh investigation with no follow-up conversation memory.
- **Guards that rarely fire in a real run.** Normal runs take 3 to 5 steps and never reach the caps. The cost cap has been seen to fire once per engine in a deliberate probe (`evals.stress_run`: a $0.002 cap on case 05 stopped both engines with a partial report; the run still finished a call or two over the cap, as designed). The loop stop and context compaction are still covered by synthetic tests only, even on the 100,000-request window. The `--approve` prompt has not been tried on a real terminal.
- **Prompt injection is only lightly tested.** Six injection cases (one of them a tag-breakout attempt) were never obeyed in 72 case runs per engine on one small model, which is a small sample. A strong injection written for this agent specifically has not been tried. The tags lower the risk; the protection that holds is structural (no acting tool, policy in code, a human before any effect).
- **Campaign memory can be poisoned.** It stores source IPs from the model's own reports, so a manipulated report could plant a false "seen before" label on a later window. The effect is limited to that label: no action, policy decision or verdict reads memory.
- **Policy limits.** The confidence floor of 0.8 applies to IP blocks, not to WAF rules (a path rule is cheaper to be wrong about, and a human approves it). An unreadable `state/policy.json` makes IP blocks fail closed.

## Repository layout

| Path | What is in it |
|---|---|
| `agent/` | `engine.py` (`investigate()`), `pai_engine.py` (Pydantic AI engine), `loop.py` (hand-written loop), `tools.py`, `references.py`, `signatures.py`, `decoding.py`, `prompts.py`, `schemas.py`, `store.py`, `timewindow.py`, `trace.py`, `cli.py`. Guards: `budget.py`, `loopguard.py`, `context.py`, `untrusted.py`, `policy.py`. State: `actions.py` (pending actions), `memory.py` (campaign memory) |
| `agent/webui/` | The local web UI: `server.py` and `index.html` |
| `evals/` | Golden cases (`cases/dev/`, 41; `cases/heldout/`, 15, run once), graders, ModSecurity parser and window builder (`modsec.py`, `build_modsec_cases.py`), failure tagging and per-category pass rates, runner, real-model probes (`stress_run.py`), cost report (`cost_report.py`), case and demo-log builders |
| `demo/` | The 3-day sample log and its answer key |
| `data/` | Download and DuckDB build scripts (no raw data in git) |
| `tests/` | Unit and integration tests |
| `spikes/` | Week 1 framework comparison experiments |
| `DECISIONS.md` | Week 1 decisions and the framework comparison; Week 2 and Week 3 decision tables and real-model evidence; known gaps |
| `state/` | Runtime state, gitignored: `policy.json`, `pending_actions.json`, `campaigns.json` |

## Data

Public or synthetic data only. No company logs. The SR-BH dataset has no usable source IPs, so the golden set and demo log use synthetic IPs and timestamps; see `DECISIONS.md`.
