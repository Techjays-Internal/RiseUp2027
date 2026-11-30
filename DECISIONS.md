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
