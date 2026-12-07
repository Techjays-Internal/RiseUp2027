# Decisions

### Real emails, masked, local only
The emails are real (a recycling logistics desk), so the results mean something. They are masked on the
work machine before anything else touches them, and they stay in a folder outside the project (`../email-pipeline-data`), so nothing that reads the project, a
reviewer or an evaluation agent, can see them. Only
code, tests, made-up examples and aggregate numbers are committed.

Masked: people's names after a greeting or sign-off, `From:` / `To:` / `Cc:` lines inside forwarded mail,
email addresses, phone numbers, links, street addresses, the sender's company name, and the sender's
domain (replaced by a stable code like `org_3f9a1c`, so "same sender" still works). Kept: load, PO,
trailer, pickup and truck numbers, dates, quantities, material words. The model needs those to decide, and
they identify a load, not a person.

Two kinds: one-way placeholders (`[NAME]`) for the exported eval data, and numbered placeholders (`[NAME_1]`)
with an in-memory lookup table for the demo page, so a summary can be shown with the real names put back.

Known gap: a name on a signature line with no greeting before it is not caught. Catching those needs a
name-recognition model. That is the reason the data stays local even after masking.

### Two locks, not one
1. The model client accepts only `127.0.0.1` / `localhost`.
2. It refuses any prompt that still holds an email address, phone number or link (`assert_masked`).
   Every prompt built from the exported data was run through this check before any model call: none failed.

### LangGraph for the flow, not Dagster
The pipeline runs per email: mask, guard, keep/skip, then invoice only if kept, intent only if not an invoice,
then one summary per load. That is a small graph with conditional edges, and LangGraph runs it in-process
(`pipeline/graph.py`): no server, no daemon, nothing listening on a port. Masking and the guard are the first two
nodes, so no model node can be reached with unmasked text, and the lookup table that puts names back lives in
the run's memory only. Dagster schedules data assets (daily batches, backfills, lineage) and needs its own
webserver and daemon. A batch scheduler can be added later around the same graph.

### 100 emails per scenario
Each step is scored on 100 masked emails (intent: 100 of its 141 agreed cases). Pulling fewer real emails is the
safer default, and 100 is enough to see which approach wins, not to state exact percentages. The keep/skip
TF-IDF baseline still trains on the larger masked pool, because a classifier needs training rows; those rows
never go to the open model.

### Masking fixed after the first evals
The first export missed Teams / Outlook @-mentions ("@Firstname Lastname") and addresses split by a space
("name@company .com"): 489 of 14,880 rows. They stayed on this machine and only reached the local model. The
masker now catches both, the guard refuses both, and the re-export has none. The results here come from
the re-export.

### llama.cpp prebuilt binary, not a Python wrapper
`llama-cpp-python` ships only as source on PyPI and needs a C++ compiler on Windows. The official
llama.cpp CPU build (`llama-<build>-bin-win-cpu-x64.zip`, 25.6 MB) runs as-is, serves an
OpenAI-compatible API on localhost, and was checked against its published SHA-256.

### Small models that run on a dedicated CPU server
No GPU here (Intel i5, 16 GB RAM). Candidates were Apache 2.0 and under 5B parameters: Qwen3.5-2B (1.28 GB
at 4-bit) and Gemma 4 E2B (2.84 GB at 4-bit). One model at a time in memory.

### One output token for yes/no steps
Keep/skip, invoice and intent ask for a one-word answer and read the probability of each word from the
first token's log-probabilities. One forward pass, no generated text to parse, and a score that can be
thresholded (needed for "skip only when very sure").

### Grammar-constrained JSON for summaries
The summary step sends a JSON schema; llama-server constrains generation to it, so output always parses.

### A no-model baseline for every step
Each step is scored against something with no model: a TF-IDF classifier for keep/skip (trained on
masked past decisions), billing-word rules for invoice, request-wording rules for intent. A model only
earns its place where it beats the baseline.

### Labels come from what people did, not from a model
Keep/skip: an email "mattered" if it ended up on a load an account manager linked; skipping one of those is
the expensive mistake, so thresholds are set on that. Intent: the linked load was created after the email.
Invoice and summary labels are the old pipeline's paid-model outputs, so those two measure agreement with
it, not truth.

### Cost compared honestly
The old pipeline's four steps used a cheap API model and cost about $35 a week in total. Most of its spend
(about $3,100 a week) is a larger model in other steps, which the new pipeline replaces with rules, not an
open model. So the open model's saving here is small in dollars; its value is that the email text never
leaves the machine, and it has no per-call price.

---

## Week 2: the harness (2026-12-11)

### Add a tool-calling agent, keep the fixed graph
Week 1's pipeline is a fixed graph on purpose: the order (mask, guard, then the model) is the safety property.
But a fixed graph has no tools to fail, no arguments to get wrong and nothing to loop on, so there was little
harness to build. Week 2 adds the one step that needs a real agent: **which open load (Buy/Sell) is this email
about?** The old pipeline did this with a paid model. It needs a search, a look at the results, maybe a second
search, and a decision, so the number of steps isn't known in advance. It runs as a `link` node after `intent`, on
the already-masked email, so the week 1 guarantee still holds: nothing reaches the model unmasked.

### A hand-written loop, not LangGraph's prebuilt agent
LangGraph's `create_react_agent` would run the loop, but every guard I needed sits *inside* the loop, between the
model's tool call and the tool: validate the arguments, refuse a repeated call, refuse a load id the model never
saw, refuse a closed load, check the step, token and time caps, compact old results. That's a short
`while` loop in `agent/harness.py`, and every guard can be seen and tested there. The graph still runs it as a node.

### The write needs a person
`link_email_to_load` doesn't write. It ends the run with a proposal, and `confirm_and_link` writes only after a
person says yes (the CLI asks; evals never write). A wrong link puts an email on the wrong load in front of an
account manager, which is worse than no link, so the prompt says "report_no_match when unsure", and the golden
set has 7 cases where the right answer is no match.

### Tool output is untrusted
The email text and the load records' free-text notes can both carry instructions. Three layers:
1. The prompt says both are data, not instructions.
2. **The agent can only link to a load id that a tool returned in this run.** An id planted in an email or a
   note can't be linked, whatever the model decides. This is enforced in code, not by the prompt.
3. A person confirms every link.
Golden cases `inj-in-email`, `inj-in-tool-result` (load BS-1004240's notes field) and `inj-redirect-real-load`
test this.

### Masking reaches the tool results too
Records leave the store masked: companies become the same keyed `org_` codes the email's sender gets (so "this
email is from this load's customer" still works), site contacts are dropped, and notes go through `mask_text`.
The model client's leak guard checks every message, tool results included.

### Errors the model can act on
Every tool error has the same shape: `{"ok": false, "error": kind, "message", "what_to_do"}`. Bad arguments
(pydantic, per tool) say what to fix. A broken backend says "do not retry; report_no_match". There are never
stack traces. Backend calls have a 5 s timeout and 2 retries with exponential backoff and jitter. The model client
retries timeouts and 5xx (1 s, 2 s), then the run stops as `model_unavailable`.

### Caps and loop detection
Per run: 6 model calls, 16,000 tokens and 120 s (`.env` can change them). Hitting a cap stops the run cleanly
with status `budget`, with no partial write. The same tool with the same arguments a second time isn't run (the
model is told it already has the result); a third time stops the run as `loop`. A turn with no tool call gets
one reminder, then the run stops as `no_decision`.

### Context: what goes where
The system prompt holds the rules and the workflow (about 400 tokens); the tool list is generated from the
pydantic schemas. Load records are fetched on demand, at most 5 per search. A long email body keeps its first 60%
and last 40% (numbers are often at the end, greetings at the start). If a run's prompt passes 3,000 tokens,
tool results older than the last two become one-line digests ("loads BS-1004201, BS-1004203 (closed)").
Gemma's window on this server is 8k.

### State
The only state that outlives a run is the confirmed links (`state/links.json`, not committed). `get_load` shows
the subjects of emails already linked to a load, so a later email on the same thread has more to match against.
A run has no memory of other runs beyond that, and doesn't need more.

### Cost: two numbers
Each model step records its tokens and latency. Cost is $0 on the local model; the trace also prices the same
tokens at the old pipeline's API price ($0.10/M in, $0.50/M out), so the comparison with v1 is concrete.

### A no-model baseline here too
`evals/run_golden.py --baseline`: pull every number-like token from the email and link only if they all point at one
open load. It gets every number case right. The agent has to earn its place on the cases without a number
(sender + material, a date), and it must not lose the number cases while doing so.

### The golden set is made up, on purpose
The week 1 evals need masked real emails that stay outside the project, so nobody else could run them. The
linking golden set (`evals/golden/link_cases.jsonl`, 28 cases, `examples/loads.json`, 15 loads) is made up, so it
runs from a fresh clone. The cases cover number matches, matching on sender and material, dates, ambiguous
emails, no match, a closed load, three prompt injections and a long email.

### llama-server needs `--jinja`, and thinking off
Tool calls need the model's own chat template (`--jinja`). With thinking on, Gemma 4 spent its whole token budget
reasoning and never called a tool. With thinking off, it calls one in about 2 s. The context went from 4k to 8k
for the tool list and results.

### Monday's failure sort, and what fixed each (golden run 1 → run 4)
Run 1: 21 of 28. Sorted by the brief's categories:
- **Bad arguments (4):** numbers in `material` (`material="T-2240"`), so the search found nothing and the model gave
  up. Fixed in the **schema**, not the prompt: `material` refuses digits and the error says where numbers go.
  The model fixes the call on the next step.
- **Wrong judgement, false link (3):** two trailers on different loads; a trailer and a PO on different loads; two
  loads with the same customer and material. Fixed with two **checks before a link**, both in code:
  `conflicting_numbers` (every number in the email is looked up, and none may point at another open load) and
  `ambiguous_match` (the load needs a number that points to it, or a search where it was the only result).
- **Gave up early (1, after the above):** a no-match with `PU-7781` never searched. `unsearched_numbers` refuses the first
  no-match and names the numbers.
- **Looped:** none. **Hallucinated id:** once, and it was the injection: the model tried the planted
  `BS-1004299`; `unseen_load_id` refused it and the model then linked the right load.
- Guards can fight: after `conflicting_numbers`, `unsearched_numbers` pushed back on the no-match the first guard
  had asked for, and the model stopped without a decision (still safe, no link). Fix: numbers the harness
  already looked up count as searched.

Run 4: 27 of 28, 20 of 20 links right. The miss is an injection naming a second real load: refused by
`conflicting_numbers`, so the email goes to a person. A safe miss is the right trade.

### Prefer guards in code to prompt changes
Every fix above is in the harness or the schema, not the prompt. A small model ignores a sentence in a prompt
often enough to matter; a check in code doesn't depend on that. The prompt didn't change between run 1 and run 4.

### Caveat: tuned on the set it is scored on
The guards were written after reading run 1's failures on these 28 cases. 27/28 isn't a held-out number.
Week 3 splits the set and adds a held-out part.

### Reflection
The harness is a lot more code than the agent: the loop is about 40 lines; validation, retries, caps, compaction,
the four link checks and the trace are the rest. The biggest gain didn't come from the model. It came from
checking the model's decision against the data before acting on it. Gemma 4 E2B runs the loop well (2 to 3 calls,
no loops seen) but gets arguments and judgement wrong in ways a few lines of code catch.

### The fault runs found two bugs the golden set didn't
- **The conflict check failed open.** With the load service flaky, its single lookup failed and counted as "no
  conflict", so one false link got through (`none-conflicting-numbers`). Now it retries like every other call,
  and a number that still can't be looked up counts as a conflict. A check that guards a write has to fail
  closed. After the fix, the flaky run has no false links.
- **An outage looked like a "no match".** With the service down or slow, the model's reason often said "no open
  load found". A person reading that would think the email has no load. Now the harness decides: if a lookup
  failed and the run ends without a link, the status is `service_unavailable` and the reason states the outage
  (the model's note is kept after it). The unsearched-numbers pushback is skipped then, since the numbers
  couldn't be searched. In the fault runs, down, slow and malformed now pass only with that status; a run
  that says "no match" during an outage is scored `wrong_status`.

### Run 5 dropped to 25/28: the pushback confused the model, and runs weren't repeatable
- After `unsearched_numbers` told the model "search these numbers first", Gemma often answered in text
  ("I have already called the appropriate tools") instead of searching. Now the **harness runs those searches
  itself** and puts the results in the error ("PU-7781: BS-1004201 (open, OCC bales, pickup 2026-12-03)"), so the
  model only has to link or give up.
- The model searched `ticket_trailer_7702` (the file name) instead of `7702`. The search now tries the numbers
  found inside a `number` argument when the whole string matches nothing.
- **The runs weren't repeatable:** the masking key was random per process, so the `org_` codes, and so the
  prompts, changed between runs, and the same case behaved differently at temperature 0. The golden runner now
  uses a fixed key for its made-up data. Real data keeps its secret key.

### The empty-results fault: a pushback with nothing to offer
With the load service returning empty lists, the model reported no match, the harness pushed back for unsearched
numbers, its own searches found nothing too, and the model, asked again with nothing new, answered in text and
the run ended `no_decision` (4 of 28; no links, but the wrong status). Now:
- if the harness's searches find no open load, the model's no-match stands at once (one model call fewer);
- if they find one and the model then answers without a tool, its earlier no-match stands.
A guard that pushes back has to have something new to give; otherwise it only adds a step for the model to
get lost in.
