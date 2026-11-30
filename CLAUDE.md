# CLAUDE.md: context for Claude Code sessions in this repo

This file brings a new Claude Code session up to speed. It summarises the planning done in a
Claude (Cowork) conversation on 30 Nov – 1 Dec 2026. Read it fully before making changes.

## Who / what
- **Owner:** Md. Mahamudul (Techjays). Individual project for **Rise Up**, Techjays' 3-week AI upskilling
  programme in December 2026 (it is upskilling, not a hackathon; no winners).
- **Project:** a **Sales Lead Qualifier agent** for a fictional IT services firm, *Larkfield Digital*, modelled on
  Techjays (changed on 2 Dec from the product vendor LedgerLoop; DECISIONS.md D12).
  For each inbound lead (email plus a free-text message) the agent looks the contact and company up in the CRM,
  checks past deals, matches a service, and extracts signals from the message. **Code** (`score_lead`) then scores
  the lead 0–100, assigns a tier (hot/warm/cold/disqualified), routes it to a rep and picks the email type; the
  agent drafts that email. Pitched as helping Techjays sales reps triage leads before the discovery call.
- **Approved by Arjun S** (POC). His feedback: *"For the agent framework, make sure you do proper research and add
  reasoning."* The framework rationale in DECISIONS.md (D9) must be solid.
- **POCs:** Shun, Arjun. **Rules:** no real customer data (synthetic or public only); show-and-tell, not a contest.

## Programme structure (from the RiseUp 2027 Engineering playbook)
| Week | Theme | Deliverable by Friday 6 PM IST (`bootcamp-submit`) | Show-and-tell |
|---|---|---|---|
| 1 | Frameworks | Working end-to-end agent on a framework chosen for stated reasons; golden set of 10–15; pass/fail runner | Sat Dec 5 |
| 2 | Harness | Robust tools (schema validation, timeouts/retries, actionable errors), context and state control, loop detection, step/cost caps, confirmation before write/send/delete, prompt-injection test via tool output, golden set 25+, harness diagram, avg cost/latency | Sat Dec 12 |
| 3 | Evals | 3–5 quality dimensions, 50+ cases with dev/held-out split, code graders + LLM-as-judge calibrated on 15–20 hand labels, trajectory checks, 3× runs for variance, baseline report, before/after table per change, EVALS.md, held-out run once, 10-min demo | Sat Dec 19 |

**How it is evaluated:** `bootcamp-submit` freezes the code on a locked branch, then **Claude Code runs headless on
the owner's machine** with hidden instructions. Every finding must cite a file quote or a command it ran, so the
**README must make the repo easy to navigate**. A lead's review of the repo and DECISIONS.md carries equal weight.
Required everywhere:
- README covers the problem, setup, how to run the agent and how to run the evals.
- DECISIONS.md is a dated decision log.
- Every run produces a step-by-step trace (model calls, tool calls, results, tokens, latency).
- Keys live only in `.env`.
- **Evals must catch a weakened agent**: a broken agent must score worse. Keep that property.

Week 1 daily plan: Mon problem statement + 5 examples + `bootcamp-submit check`; Tue raw loop with no framework
(1–2 tools, max steps, note what was tedious); Wed shortlist 3 frameworks, spike the top 2 (≤2h each), decide;
Thu rebuild in the chosen framework with 2–3 tools, traces, 10–15 eval cases, pass/fail runner; Fri fix the worst
failures, architecture sketch, fresh-clone check, reflection in DECISIONS.md, submit.

## Key decisions so far (details in DECISIONS.md)
- **Framework (decided 2026-12-04, D9): the OpenAI Agents SDK** (`qualifier/openai_agent.py`, `--agent openai`,
  now the CLI and eval default). Four builds compared on the same tools and checks: on 120 leads SDK 99, raw
  loop 92, Deep Agents 91, ADK 90; SDK had the fewest failed runs, costs ~10% more than the raw loop and a third
  of Deep Agents, and has hooks, guardrails and per-tool human approval for Week 2. The raw loop stays as the
  no-framework baseline. (Original plan was Deep Agents; replaced by the measurements.)
- **Models:** Anthropic only (that is the only key). Default `MODEL=claude-sonnet-5-5`, `WEAK_MODEL=claude-haiku-4-5`.
  The Week 3 model swap stays within Claude (Sonnet ↔ Haiku ↔ Opus). Pricing for the 5.5 models in
  `qualifier/config.py` is marked VERIFY.
- **Data:** LeadForge Lead Scoring v1 "intro" tier (synthetic B2B CRM, MIT) in `data/raw/`. Names, emails, companies
  and reps are invented deterministically by `scripts/build_data.py`. The leakage column `total_touches_all` is dropped.
  Past deals (`data/deals.csv`) and the service catalogue (`data/services.csv`) are also invented there; LeadForge
  spans only 30 days, so it has no usable deal history.
- **One final schema** (`qualifier/schema.py::Qualification`) for every build. The model writes only
  `AgentSubmission` (reasons + email draft); `qualifier/finalize.py` fills the rest from `score_lead`'s output.
- **Rubric:** explicit points (intent 30, service fit 25, relationship 20, authority 15, ability to pay 10;
  hot ≥65, warm 40–64, cold <40) in `qualifier/rubric.py`, mirrored for the agent's reference in
  `qualifier/skills/lead-qualification/SKILL.md`. **Keep the two in sync.**
  `rubric.py` is the scoring code: called by the `score_lead` tool at run time and by the evals.
- **The agent extracts, code scores** (D13). `score_lead` reads CRM facts itself and returns an error if the
  agent skipped a lookup. Never move scoring, routing or email policy back into the prompt.
- **Email for every genuine lead** (D14): the tier sets the email type; opted-out, vendor and spam get none.
- **Traces:** local JSONL in `traces/` is always written (the evaluator can read it). LangSmith is optional.
- Only one subagent (`outreach-writer`). A researcher subagent was dropped because enrichment is a single lookup.
- **Rubric back-test:** the CRM-side points of the current rubric get AUC **0.57** against real conversion labels
  (the old product-company rubric got 0.64; logistic regression gets ~0.88). Weak and expected, see EVALS.md.
  This motivates a Week 3 rubric vs ML (scikit-learn) vs hybrid comparison, which links to the Tech Radar blip
  "Classical ML still wins".

## Tech Radar mapping (Techjays Tech Radar 2026)
Primary blip: **Agent frameworks (LangGraph, ADK, Mastra)**, Theme 1 · Trial/Assess · Build-now.
Also touched: Context engineering; Agent Skills; Decision models (typed output); Evals (structured output,
LLM-as-judge); Testing classification & extraction AI; Golden sets & judge calibration; Synthetic data;
LLM & agentic security (OWASP); Red-teaming; Feedback sensors; Agent observability; Token-cost engineering;
Model routing; Classical ML still wins. The design deliberately avoids the Hold/Avoid blips
"Unsupervised agents in production" (human approval before outreach) and "Fine-tuning as a first move".

## Repo map and commands
See README.md, sections 2–3. Most used:
```bash
cp .env.example .env && uv sync           # setup (ANTHROPIC_API_KEY in .env)
uv run pytest -q                          # offline tests with fake models, no key needed
uv run python -m qualifier.cli --agent deep --case gs-01
uv run python -m evals.run_evals --agent deep [--weaken no-crm|no-score|weak-model] [--workers 4]
uv run python -m evals.build_golden       # after editing evals/golden_source.json
uv run python -m evals.backtest_rubric
```

## Conventions
- Tools are plain functions in `qualifier/tools.py`, shared by every build. Add new tools there first.
- Golden-set expectations are **computed** (`evals/build_golden.py`); never hand-edit `golden_set.jsonl`.
  Edit `golden_source.json` and rebuild.
  Annotate each case with the signals a careful human reads in the message; code computes the rest.
- Every non-disqualified golden case must depend on a CRM lookup and on `score_lead`, so the weakened agent fails.
- Log any meaningful choice in DECISIONS.md with a date, the options and the reason.
  Mark entries DRAFT until the owner confirms them.
- Commit selected traces to `traces/examples/` and eval outputs to `evals/results/` as evidence.
- Never commit `.env`. Never use real customer data.

## Active plan
**`docs/plans/agent-vs-pipeline.md`**: answer "does this task need an agent?" with numbers (pipeline baseline,
4 branching cases, 3-way comparison, pre-registered decision rule). Decision log entry: D16. Follow its phases,
fairness rules and priority note (Week 1 deliverables come first).

## Status (as of 2026-12-04, Week 1 submission day)
Done: five builds (pipeline, raw loop, OpenAI Agents SDK = chosen, ADK, Deep Agents) on shared tools and scoring
code; golden sets of 19 / 60 / 120; eval runner with weaken modes and a pass/fail exit (`--fail-under 0.8`);
traces with examples for every build; framework decision D9 with reasons; agent-vs-pipeline study (hybrid
recommended, not built); all decisions confirmed by the owner; Week 1 reflection written; fresh-clone check
passed; mock grading 73 → 78 / 100 (an approximation; the real rubric is hidden). `bootcamp-submit` is installed;
its check fails only on repo access to `Techjays-Internal/RiseUp2027` (owner must get write access and sign git in).
**Submission:** `bootcamp-submit` from this folder by Fri 4 Dec 23:59 IST; final, one per week; keep the subAPI
gateway running while it evaluates. Detailed history: the dated update paragraphs above and DECISIONS.md.

**Update 2026-12-03:** `.env` and git exist; first real runs are in EVALS.md (deep 13/15, raw 14/15, weakened
2/15, 0/15, 10/15). Plan Phase 1 is done: `qualifier/pipeline.py` (`--agent pipeline`) passes 15/15 at $0.036
per lead, 2/15 without the CRM lookup; choices in DECISIONS.md D17. 17 offline tests pass. The pipeline
is now **frozen** (fairness rule 2): any change to it must be logged and re-run on all cases.
Phase 2 is done too: gs-16 to gs-19 (D18), 19 cases, 19 offline tests. **Phase 3 is half done and
blocked: the Anthropic API credit ran out.** Pipeline (16/19) and raw loop (18/19) ran once on 19 cases; Deep
Agents, the 3× repeat runs and the weakened pipeline on 19 cases are still to run. No build may change before
they do. Then Phase 4 (decision by the D16 rule, README table, D16 final).

**LLM backend (2026-12-03, D19): no personal API key any more.** Model calls go through **subAPI**
(`github.com/arjun-techjays/subAPI`, cloned at `../subAPI`), a local gateway on the signed-in Claude Code CLI.
Start it before any real run: `cd ../subAPI && PATH=~/.nvm/versions/node/v22.22.1/bin:$PATH npm start` (needs
Node 22+; the default shell Node is v20). `qualifier/llm.py` selects the backend (`LLM_BACKEND`, default
`subapi`). Tool calling there is emulated and flaky, so every build retries a 502 twice, and the local subAPI
copy has one uncommitted prompt sentence. Token counts are about double the API's and dollar cost is only an
API-equivalent estimate. Single runs and the 19-case gate are fine to run at any time (about 2 minutes with
`--workers 4`); the 60- and 120-lead sets take much longer and use more of the owner's subscription allowance.

**Agent-vs-pipeline plan: complete (2026-12-03), D16 FINAL.** All via subAPI, 19 cases: pipeline 16, raw loop
18, Deep Agents 18; branching cases (mean of 3 runs) 2.0 / 4.0 / 4.0; weakened pipeline 2/19. By the
pre-registered rule the agent is justified, at exactly the threshold. The agents win only on gs-17 and gs-18
(company named only in the message). Deep Agents equals the raw loop in accuracy at 4× the tokens, which
D9 (framework choice) still has to answer. gs-04 is resolved by D20: the annotation is now `pain` true, so a named project counts as pain. The hybrid design (pipeline first, agent on unknown contact + unknown domain) is untested.
The "Active plan" section above is done; D17-D25 were confirmed by the owner on 2026-12-04.

**Round 2 complete (2026-12-03), D21-D23, plan `docs/plans/agent-vs-pipeline-v2.md`.** Richer CRM
(`scripts/build_enrichment.py`: projects, company links, duplicates, notes, contact moves), three new tools for
every build (`search_crm`, `find_similar_projects`, `account_notes`), pipeline v2 (name and website from the
message, 6 branches), new checks (`company`, `lead`, `email_content`; email grader switch in
`evals/graders.py`, a `jev` slot awaiting the owner's "Jev decision model" interface). 60-lead set
`evals/golden_v2.jsonl` (`build_golden v2`). Results: pipeline 36.5, raw loop 47.25, Deep Agents 45 of 60.
Rule outcome: **hybrid** (pipeline first, agent for forwarded / look-alike names / merged records), and
**Deep Agents not needed**. Next: build and measure the hybrid; harness fix for the agent stopping without
a submission; framework write-up (D9) with these numbers.

**Framework comparison done (2026-12-03), D9 decided and confirmed 2026-12-04.** New builds
`qualifier/openai_agent.py` (`--agent openai`) and `qualifier/adk_agent.py` (`--agent adk`), same tools and
checks. 60 leads: raw loop 48, OpenAI Agents SDK 47, ADK 46, Deep Agents 45; Deep Agents 3× the tokens.
On 60 leads the raw loop led narrowly; after the 120-lead run the final choice is the OpenAI Agents SDK (99 of
120, see D9 and "Key decisions" above), with the raw loop as the no-framework baseline. ADK needed a one-line fix in the local subAPI copy
(missing `content` on tool-calling assistant messages); with the earlier prompt sentence that makes two local
subAPI changes to propose to Arjun. After the 1:1 with Arjun: plan `docs/plans/week1-finish.md` (Phase A done;
Phase B submission next; sales frameworks BANT + a modern one next week).

## Saturday write-up (Google Doc template)
Sections: What I tried / What worked (with how it was checked) / What I'd reuse / What I'd warn others about /
Docs-repo links / What I'll demo. Topic/blip: "Agent frameworks (LangGraph / Deep Agents), Theme 1".
Include the framework comparison and reasoning, the raw loop vs framework comparison, eval pass rates
(normal and weakened) and the rubric AUC.
