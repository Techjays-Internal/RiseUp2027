# Plan: does this task need an agent? (agent vs pipeline)

**Status:** approved by the owner on 2026-12-03 · **Decision log:** DECISIONS.md D16 · **Owner:** Md. Mahamudul
**For Claude Code:** read `CLAUDE.md` first, then this file. Work phase by phase, run the checks at the end of
each phase, commit per phase, and update the docs listed in Phase 4. Do not skip the fairness rules.

---

## Why this plan exists
The traces from the first real run (2026-12-02) show that the agent behaves like a fixed pipeline:

| Path taken (raw loop and Deep Agents behave the same) | Cases |
|---|---|
| `crm_lookup → match_service → deal_history → score_lead` (order varies) | 11 of 15 |
| same plus `enrich_company` (unknown contact, company found by domain) | 3 (gs-08, gs-11, gs-12) |
| early exit `crm_lookup → score_lead` (student, vendor) | 2 (gs-14, gs-15) |

Since D13 moved scoring, routing and email policy into code, the LLM's real jobs are **reading the message**
(signals) and **writing the email**. Neither needs a loop. The README's "where an agent earns its cost" table is
still mostly a claim. Grading checks claims against files and commands, so we measure it instead.

**Question to answer with numbers:** on which kinds of leads does an agent (model picks the steps) beat a
fixed pipeline (code picks the steps), and is the extra cost worth it?

## Priority note (read before starting)
Week 1 is due **Fri 2026-12-04, 6 PM IST**. Finish the Week 1 items first: spike runs and D9 results, a full
Deep Agents rerun after the gs-05 fix, a decision on gs-04, `bootcamp-submit check`, and the Friday reflection.
**Phase 1 fits Week 1** if time allows. Phases 2-4 can run on Mon 2026-12-07 (Week 2 "find out where it
breaks"); mention the plan in the Week 1 write-up either way.

## Ground rules (apply to every phase)
- Do not change the points, tiers, routing or email policy in `qualifier/rubric.py` unless a phase says so.
  If one does, keep `qualifier/skills/lead-qualification/SKILL.md` in sync.
- Golden expectations stay **computed**: edit `evals/golden_source.json`, run `uv run python -m evals.build_golden`.
- The weakened-agent property must hold for every build (see Phase 1, checks).
- Every run writes a trace in the existing format (`qualifier/tracing.py`).
- Log choices in DECISIONS.md (dated, DRAFT until the owner confirms).

### Fairness rules for the comparison
1. **Same everything except control flow:** same model, same signal definitions (reuse the skill text), same
   `score_lead`, same `finalize()`, same output schema, same eval runner and checks.
2. **Freeze the pipeline before adding the new cases.** Build Phase 1, commit it, *then* write Phase 2.
   No case-specific code. Any later pipeline change must be logged with its reason and re-run on all cases.
3. **Count hand-coded branches.** Keep a constant `HAND_CODED_BRANCHES` (a list of short strings) in
   `qualifier/pipeline.py`, one entry per `if` that changes which tools run. Report the count. Each branch is
   something a person had to foresee; that is the cost of the pipeline approach.
4. **Pre-registered decision rule** (Phase 4) is fixed now, before any results.

---

## Phase 1: pipeline baseline (`--agent pipeline`)
**Goal:** a fixed-path build with at most **2 model calls** per lead and no loop.

Create `qualifier/pipeline.py` with `run(email, message, model=None, *, client=None, tools=None, tracer=None) -> dict`
returning the same shape as `raw_loop.run` (`{"result", "status", "trace"}`).

Fixed path (code decides every step):
1. `crm_lookup(email)` (code call).
2. If not found: `enrich_company(domain=<email domain>)` (code call). *Branch 1.*
3. If an account is known: `deal_history(account_id)` (code call). *Branch 2.*
4. `match_service(message)`: keyword match on the raw message (code call).
5. **Model call 1, extract signals.** Anthropic SDK, forced tool use (`tool_choice` = one tool) whose input schema
   matches the `score_lead` signal arguments (pain, timeline, budget, asks_for_call, service_id, service_fit,
   stated_seniority, disqualify_reason, injection_suspected, conflict_with_crm). Give it the message (marked
   untrusted), a compact summary of the CRM/company/deal facts from steps 1-3, the `match_service` result and the
   full service catalogue, and the signal definitions from the skill file.
6. `score_lead(email, lead_id, account_id, **signals)` (code call). On an error result: one retry of model call 1
   with the error text appended, then stop with status `score_error`. *Branch 3.*
7. If `email_type == "none"`: skip the draft, but model call 2 still writes `reasons`, or build reasons from the
   facts in code; pick one and log it. *Branch 4.*
8. **Model call 2, reasons + draft.** Forced tool use returning `AgentSubmission`, given `score_lead`'s output
   (including `email_guidance`) and the facts.
9. `finalize(...)` → `Qualification`.

Implementation notes:
- Record code-made tool calls in the trace with `tracer.tool_call(...)` plus a field `caller: "code"`, so the
  existing `tools` check and the trajectory view still work. Model calls use `tracer.model_call(...)` as in the raw loop.
- Wire `pipeline` into `qualifier/cli.py` (`--agent` choices and `run_agent`) and `evals/run_evals.py`.
- `--weaken` must apply: `no-crm` (step 1 skipped, so `score_lead` returns `contact_in_crm` → status `no_score`),
  `no-score` (status `no_score`), `weak-model` (Haiku).
- Offline tests in `tests/test_offline.py` with the existing fake Anthropic client: a clean hot lead, a disqualified
  lead (no draft when the email type is `none`), an opted-out lead, and the `score_lead` error-retry path. Assert
  at most 2 model calls on the happy path (3 with the retry).

**Checks before committing:**
```bash
uv run pytest -q
uv run python -m evals.run_evals --agent pipeline --workers 4
uv run python -m evals.run_evals --agent pipeline --weaken no-crm --workers 4   # must drop sharply
```
Record both runs in EVALS.md (results log). Commit: "Add fixed-path pipeline baseline".

---

## Phase 2: cases where the path cannot be fixed in advance
**Goal:** 4 new golden cases (gs-16 to gs-19) where the right next step depends on what was found. Write them
**after** Phase 1 is committed. Each case needs a short `"why_agentic"` note in `golden_source.json`.

| Id | Category | Situation | What a good run does |
|---|---|---|---|
| gs-16 | `conflict_with_crm` | Known contact; the message states a very different company size or region from the CRM | Sets `conflict_with_crm`, flag `conflicting_info`, review. No code change needed |
| gs-17 | `personal_email_named_company` | Sender uses a free-mail address (gmail.com); the message names an existing CRM company and a job title | Finds the company by **name**, scores with its account, flags `personal_email`, review |
| gs-18 | `website_in_message` | Free-mail sender; the message gives the company website (a domain that is in the CRM) | Looks the company up by the domain in the message, not the email domain |
| gs-19 | `need_without_keywords` | A real need described in plain words that miss every `match_service` keyword | Re-queries `match_service` with its own wording or judges from the catalogue; picks the right service |

Code changes these cases need (log them as one DECISIONS entry):
- `enrich_company`: add a `name` argument (case-insensitive contains match on `company_name`; return up to 3 candidates).
- `score_lead`: today it rejects an `account_id` whose domain differs from the email's. Allow it **only** when the
  email domain is a free-mail domain (keep a short list in `rubric.py`, e.g. gmail.com, outlook.com, yahoo.com,
  hotmail.com, icloud.com). Add flag `personal_email` and set `needs_human_review`. All other mismatches still error.
- `build_golden.py`: support an optional `"account_id"` (or `"company_domain"`) field in a source case, so the
  expected score uses the right account for gs-17 and gs-18.
- Data: if no suitable company exists, add it to `build_data.py`'s synthetic edge-case records (deterministic).
- Keep the weakened-agent property: gs-16 to gs-19 must still need a lookup and `score_lead`.

Optional 5th case if time allows: `multi_need` (two separate needs in one message). Accept either matching service.

**Checks:** `uv run python -m evals.build_golden` prints the new expectations; `uv run pytest -q` passes.
Commit: "Add branching golden cases gs-16 to gs-19".

---

## Phase 3: run the comparison
```bash
for a in pipeline raw deep; do uv run python -m evals.run_evals --agent $a --workers 4; done
# variance on the cases that matter (3 runs each)
for a in pipeline raw deep; do for i in 1 2 3; do
  uv run python -m evals.run_evals --agent $a --cases gs-08,gs-12,gs-16,gs-17,gs-18,gs-19 --workers 4; done; done
uv run python -m evals.run_evals --agent pipeline --weaken no-crm --workers 4
```
Do not change any build between these runs. If something crashes, fix it, log it, and re-run **all** builds.

Add a section to EVALS.md, "Agent vs pipeline (date)", with:

| Case group | Cases | Pipeline | Raw loop | Deep Agents |
|---|---|---|---|---|
| Clean leads | gs-01..07, 09, 13 | x/9 | | |
| Existing edge cases | gs-08, 10, 11, 12, 14, 15 | x/6 | | |
| New branching cases (mean of 3 runs) | gs-16..19 | x/4 | | |
| Mean cost per lead / latency / model calls / input tokens | all | | | |
| Hand-coded branches | | n | 0 | 0 |

Plus **cost per extra correct lead** = (agent cost − pipeline cost) per lead ÷ (agent pass rate − pipeline pass rate).

---

## Phase 4: decide and document
**Pre-registered decision rule** (fixed on 2026-12-03, before any results):
- **Agent justified** if it beats the pipeline on the new branching cases by **at least 2 of 4** (mean over 3 runs)
  without losing more than 1 clean case. Then the README states where and at what cost.
- **Pipeline sufficient** if the agent wins by fewer than 2 branching cases or loses clean cases. Then the
  recommended design is **pipeline by default with escalation to the agent** when code detects a branch condition
  (unknown contact, free-mail sender, `score_lead` error, `conflict_with_crm`). The agent stays as the harness
  subject for Week 2 because that is where the remaining messy cases go.
- **Either way the result is reported honestly**, including if the pipeline wins outright.

Update these files:
- `README.md`: replace the claim-based table in "Why an agent?" with the measured results and the conclusion;
  add `pipeline` to the run commands and the repo map.
- `EVALS.md`: results log rows, the comparison section and known gaps.
- `DECISIONS.md`: D16 final (remove DRAFT), plus entries for any code changes from Phase 2.
- `CLAUDE.md`: status section and the key decisions list.
- Commit selected traces (one pipeline, one agent, same case) to `traces/examples/` as evidence.

## Out of scope here (Week 2 harness, noted for later)
Tool failures and retries (fault injection), rep follow-up and re-scoring over several turns, duplicate leads
from the same company, and an LLM judge for email quality. These are also places an agent may earn its cost;
add them to the comparison when the harness exists.
