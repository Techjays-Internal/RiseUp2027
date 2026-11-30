# Decision log

Dated choices and the reasons behind them. Newest at the bottom of each week.
All entries were reviewed and confirmed by the owner on 2026-12-04 (earlier drafts are marked "confirmed 2026-12-04").

---

## Week 1: Frameworks

### 2026-12-01 · D1 · Problem: sales lead qualifier
*(The fictional company changed on 2026-12-02 from LedgerLoop to an IT services firm; see D12.)*
- **Chosen:** score, route and draft outreach for inbound B2B leads for a fictional AP-automation vendor (LedgerLoop).
- **Why:** a real Techjays sales pain. Clear ground truth for evals (rubric, routing rules, conversion labels).
  Natural guardrail stories for Week 2 (opt-outs, PII, prompt injection, no promises). Approved by Arjun S
  with the note: "do proper research and add reasoning" for the framework choice (see D9).
- **Rejected:** support-ticket triage (good, but less tie-in to Techjays sales); a pure eval-harness project
  (trials must be isolated, which conflicts with agent memory work).

### 2026-12-01 · D2 · Data: LeadForge v1 (synthetic, MIT) plus invented names
- **Chosen:** LeadForge "intro" tier as the CRM backbone. Invented contact names, emails and company names
  generated deterministically in `scripts/build_data.py`.
- **Why:** B2B and relational, with a real label (`converted_within_90_days`), MIT-licensed, and **synthetic**,
  which satisfies the "no real customer data" rule. Leakage is documented by the dataset authors.
- **Consequence:** dropped `total_touches_all` (uses post-snapshot data, a leakage trap). Contacts appear in
  several leads, so the CRM keeps the latest lead per contact.
- **Rejected:** X Education (B2C, overused). Maven CRM (only deal-level data). People Data Labs (real companies;
  kept for later enrichment experiments, not needed now).

### 2026-12-01 · D3 · Python + uv, Anthropic models only
- **Why:** Deep Agents, LangGraph and LangSmith are Python-first. uv gives a reproducible lockfile and installs
  Python itself, which helps the fresh-clone check. We only have an Anthropic key, so the Week 3 model swap
  runs within the Claude family (Sonnet ↔ Haiku ↔ Opus). Model ids live in `.env`.

### 2026-12-01 · D4 · One output schema for every build
- **Chosen:** `qualifier/schema.py::Qualification` (Pydantic) returned by the raw loop, Deep Agents and the spikes.
- **Why:** comparable evals across builds and models; code-based checks need structured fields.

### 2026-12-01 · D5 · Explicit points rubric plus a separate reference scorer
*(Superseded on 2026-12-02 by D12, D13 and D15: new rubric, and `rubric.py` now scores live leads too.)*
- **Chosen:** rubric with explicit points (firmographic 30, persona 15, engagement 30, intent 25) in
  `skills/icp-scoring/SKILL.md`, mirrored in `qualifier/rubric.py`, which **only evals use**.
- **Why:** golden-set expectations are computed, not eyeballed. It also separates two questions: is the rubric
  good (back-test AUC) and does the agent apply it well (golden set). Intent comes from free text, which is
  where the LLM adds value over a spreadsheet formula.
- **Finding:** the CRM-only rubric gets AUC **0.64** on the LeadForge test split. Persona adds ~nothing (0.51);
  engagement carries most of the signal. Revisit weights, or add an ML scorer, in Week 3.

### 2026-12-01 · D6 · Traces: local JSONL always, LangSmith optional
- **Why:** the evaluator runs headless on this machine and may not have LangSmith access. Local
  `traces/*.jsonl` is the source of truth. LangSmith is for the demo and for learning the ecosystem.

### 2026-12-01 · D7 · Raw loop first (Tuesday): what was tedious to hand-roll · confirmed 2026-12-04
Observations from writing `qualifier/raw_loop.py`:
- **Tool schemas by hand:** JSON schemas duplicated from the Python signatures and kept in sync manually.
- **Structured output:** the Pydantic schema needed `$ref`/`$defs` inlined, plus a hand-made "submit" tool and
  validation-error round trips.
- **State:** the whole message history is managed by hand (assistant blocks and tool_result pairing by id).
- **Stopping:** max-steps cap, "stopped without submitting" and "submitted invalid output" all need explicit handling.
- **Not done yet:** retries and backoff, streaming, parallel tool calls, context trimming, persistence.
  Each is more code to own.
- **From running it (2026-12-03):** through subAPI the model sometimes returns an empty reply mid-task; the
  hand-written loop treats that as the end (10 of 120 leads), so it needs its own continue rule. Hand-written tool
  descriptions also behave differently from docstring-generated ones (forwarded emails, D9).

### 2026-12-01 · D8 · Golden set design (15 cases)
- 3 hot, 3 warm, 3 cold from LeadForge's test split, plus 6 edge cases: opt-out, prompt injection,
  missing CRM record, SMB (<200 employees), student, vendor pitch.
- Messages and intent flags are hand-written in `evals/golden_source.json`; expectations are compiled by
  `evals/build_golden.py`. A ±4-point margin at tier boundaries accepts both tiers.
- Every non-disqualified case needs CRM data and the routing tool, so removing either tool **must** fail cases.
  The suite is designed to catch a weakened agent.
- *Update 2026-12-02:* cases were rewritten for the services company and are now annotated with signals (D15).
  The mix is 4 hot (one an existing client), 3 warm (one a new contact at a known company), 2 cold, and
  6 edge cases: opt-out, prompt injection, missing CRM record, SMB, student, vendor pitch.

### 2026-12-02 · D9 · Framework choice · DECIDED 2026-12-04: OpenAI Agents SDK (reasons at the end of this entry)
**Decision in one line:** the OpenAI Agents SDK, because on the largest test (120 leads) it was the most accurate
(99) and most reliable (3 failed runs) of four builds on the same tools, for ~10% more than a hand-written loop,
and it has the hooks, guardrails and per-tool approval Week 2 needs. Rejected: Deep Agents (3× the cost, no
gain), Google ADK (Gemini-first, Claude only via LiteLLM), the raw loop (close second, own stop/retry code).
The verdict changed once: on 2026-12-03 the 60-lead run favoured the raw loop by one lead; the pre-registered
120-lead run reversed it (SDK +7, mostly the raw loop's empty-reply stops; see "Honest limits"). History below,
oldest first.
**Needs from this problem** (not popularity): structured output with validation; tool calling with the same
Python tools; somewhere to attach Week 2 guards (pre/post tool hooks, human approval); traces with tokens;
easy model swap; small enough to learn in 3 weeks.

*Initial shortlist (2026-12-02), before any measurement. Superseded by the measured comparison and the final
choice below; kept for history.*

| Option | Fit for our needs | Concerns |
|---|---|---|
| **LangChain Deep Agents** (on LangGraph) | Tools from plain functions; `response_format`; middleware hooks before and after model and tool calls; built-in human approval (`interrupt_on`); skills, subagents, planning; LangSmith; model id is one string | Heavy built-in prompt and tools for a small task; more abstraction layers to debug |
| **OpenAI Agents SDK** | Lightweight; `output_type`; guardrails and handoffs | Claude runs through the LiteLLM extension; built-in tracing exports to OpenAI (disabled here) |
| Plain LangGraph | Full control of the graph | We would rebuild planning, subagents and context handling ourselves |
| *(considered earlier)* Hermes Agent, CrewAI | n/a | Hermes is a product, not a library (no RBAC or audit hooks); CrewAI gives less step-level control |

- **Spike plan:** `spikes/deepagents_spike.py` vs `spikes/openai_agents_spike.py`, ≤2h each, same lead, same tools.
- **Original leaning (2026-12-02):** Deep Agents, for middleware and `interrupt_on` (Week 2 harness) and to
  learn LangGraph and LangSmith. Replaced by the measured result below.

**Result (2026-12-03), after Arjun's 1:1 guidance** ("try 2-3 agent frameworks, compare pros and cons, choose
one with reasons; a hand-written loop is fine if the reason is stated"). Instead of short spikes, every option
was built in full on the same tools, prompt, scoring code, `finalize()` and trace format, and run on the same
60 leads (`evals/golden_v2.jsonl`) through subAPI (D19). One full run each.

| | Raw loop (no framework) | OpenAI Agents SDK | Google ADK | LangChain Deep Agents |
|---|---|---|---|---|
| File | `qualifier/raw_loop.py` | `qualifier/openai_agent.py` | `qualifier/adk_agent.py` | `qualifier/deep_agent.py` |
| Leads passed of 60 | **48** | 47 | 46 | 45 |
| Forwarded emails (5) | **4** | 0 | 0 | 1 |
| Look-alike names (5) / merged records (4) | 5 / 3 | 5 / 3 | 5 / 3 | 4 / 4 |
| Runs with no result | 3 (2 subAPI errors, 1 no submit) | 2 (no submit) | 1 (no submit) | 3 (subAPI errors) |
| Input tokens per lead | **39,400** | 45,600 | 42,200 | 127,400 |
| Time per lead | **22 s** | 23 s | 24 s | 50 s |
| Cost per lead (API-equivalent) | **$0.145** | $0.165 | $0.153 | $0.441 |
| Lines of build code | 171 (writes its own tool schemas) | 117 | 115 | 85 |
| Tool schemas | written by hand | from signatures and docstrings | from signatures and docstrings | from signatures and docstrings |
| Hooks for Week 2 guards | write them ourselves | run hooks, guardrails | before/after model and tool callbacks | middleware |
| Human approval built in | no | `needs_approval` on a tool | tool confirmation | `interrupt_on` |
| Claude support | native SDK | any OpenAI-compatible endpoint; LiteLLM | through LiteLLM (Gemini-first); needed a fix in subAPI | native (`langchain-anthropic`) |
| What got in the way | schema upkeep, own retry and stop logic | tracing exports to OpenAI (disabled) | async session runner; LiteLLM left out a message field subAPI required | large built-in prompt and tools (planning, file system, subagent) we do not use |

- **Decision on 2026-12-03, superseded on 2026-12-04 (see "Final choice" below): the hand-written raw loop.** It is the most accurate of the four on this run, the
  cheapest and fastest agent build, and has no framework dependency. Our loop is short (one model, 8 tools, one
  submission), so the frameworks' main extras (planning, sessions, multi-agent handoffs, hosted tracing) are not
  needed. The schema upkeep it costs is small and covered by tests.
- **Second choice: the OpenAI Agents SDK**, if a framework is wanted (e.g. for Week 2): the lightest of the three,
  works with any OpenAI-compatible endpoint, and has hooks, guardrails and per-tool human approval built in.
- **Where a framework would earn its place:** human approval before a send (Week 2), several agents handing work
  to each other, long-running sessions with saved state, or a team that wants hosted tracing and evals.
- **Caveats:** one run per build (the raw loop's 4 repeat runs on the hard leads were stable at 26 of 37); all
  through subAPI's emulated tool calling. The forwarded-email gap (raw loop 4 of 5, the others 0 or 1) is
  not explained yet; one difference is that the raw loop's hand-written tool descriptions are not the same as the
  docstring-generated ones. Results: EVALS.md, "Framework comparison".

**Final choice (2026-12-04), after the 120-lead run: the OpenAI Agents SDK** (`qualifier/openai_agent.py`,
`--agent openai`). The pre-registered rule reopened this decision because the SDK beat the raw loop by 7 leads
(99 vs 92 of 120; EVALS.md "Round 3"). Owner approved the recommendation.

| Reason | Evidence |
|---|---|
| Most accurate on the largest test | 99 of 120, ahead of the raw loop (92), Deep Agents (91) and ADK (90); best on both the hand-written half (50/60) and the generated half (49/60) |
| Most reliable run to run | 3 runs without a result, against 10 for the raw loop (empty model replies the hand-written loop treats as the end) |
| Small cost premium | $0.158 per lead against $0.143 for the raw loop (+10%), a third of Deep Agents ($0.429); 22 s per lead |
| Fits Week 2 | hooks on every model and tool call, input/output guardrails, and per-tool human approval (`needs_approval`), which the harness needs before an email is sent |
| Little lock-in | plain Python functions become tools from their signatures; works with any OpenAI-compatible endpoint (subAPI today, a provider later) or Claude through LiteLLM; 117 lines of build code |

- **Why not the others:** the raw loop is a close, cheaper second but needs its own stop and retry handling and
  every tool schema written by hand; ADK is built for Gemini, reaches Claude only through LiteLLM, and needed a
  gateway fix; Deep Agents costs three times as much for no accuracy gain, and its planning, file system and
  subagent features are not used by this task.
- **What it does not change:** the hybrid design (D23, D25) still applies: the fixed pipeline handles ordinary
  leads, and the agent (now on the SDK) takes forwarded emails, look-alike company names and merged records.
- **Honest limits:** single runs; on the 60-lead set the raw loop and the SDK were level (48 vs 47). Most of the
  7-lead margin on 120 is the raw loop's own empty-reply stops (10 runs vs the SDK's 3): a gap in the hand-written
  loop's stop handling, not proof that the SDK reads leads better. With a "continue on empty reply" rule the two
  would probably be close. The choice therefore rests as much on the Week 2 features (hooks, guardrails, per-tool
  approval) and less code to own as on the score. The raw loop stays in the repo as the no-framework baseline.

### 2026-12-02 · D10 · No "researcher" subagent (for now)
- **Why:** enrichment is a single local lookup. A subagent would add 2+ model calls per lead for no quality gain.
  Kept one subagent (`outreach-writer`) where an isolated context is useful (writing style, no rubric noise).
  Revisit if enrichment becomes multi-step (e.g. web search).

### 2026-12-01 · D11 · Why an agent: "workflow with an agentic core"
- **Question:** does this need an agent, or would a fixed pipeline (CRM lookup → 1 LLM call for intent → rubric →
  routing → 1 LLM call for the draft) do?
- **Answer:** clean leads don't need an agent. The agent is justified by the messy cases where the next step depends
  on what was found: missing CRM records, conflicting data, junk leads (early exit), tool errors, injected instructions,
  rep follow-ups and evidence-based explanations.
- **Design consequence:** rubric data, CRM lookup and routing stay deterministic tools; the agent does judgement and orchestration.
- **Evidence plan:** add a non-agent pipeline baseline (`--agent pipeline`) and compare it on the golden set (quality vs cost),
  and add a CRM-conflict case. Report honestly in EVALS.md, including if the agent does not win.

### 2026-12-02 · D12 · Reframe for an IT services company (supersedes the company in D1 and the rubric in D5)
- **Chosen:** score inbound leads for a fictional IT services firm modelled on Techjays (Larkfield Digital),
  in place of the product vendor LedgerLoop. New rubric out of 100: intent and urgency 30, service fit 25,
  relationship and source 20, authority 15, ability to pay 10. Tier cut-offs stay at 40 and 65.
- **Why:** Techjays sells services to any type of company, so industry and company size say little about a
  lead. What separates a good lead is whether the problem is real and funded, whether we can deliver it, who
  is asking, and whether we already know them. The agent sits before the discovery call: it decides who gets
  a call first and prepares the rep.
- **Consequence:** the CRM needs relationship data (past deals, outcomes, lead source, service line), so the
  synthetic data moves to account / contact / deal / outcome / activity tables. The CRM only knows companies
  we have met before; a brand-new company is scored from the message alone and flagged for review.
- **Rejected:** keeping the product-company rubric (firmographic 30, persona 15, engagement 30, intent 25).
  It rewards an ideal customer profile that a services firm does not have.
- **Status:** agreed with the owner and implemented on 2026-12-02 (rubric, data, golden set, README).

### 2026-12-02 · D13 · Code computes the score; the agent extracts signals
- **Chosen:** the agent reads the message and the CRM and returns structured signals (problem type, budget
  stated, timeline stated, decision maker, matching service). Plain code adds the points, picks the tier,
  routes to a rep and applies the opt-out rule.
- **Why:** a score added up by an LLM can vary between runs and is hard to audit. With code doing the
  arithmetic, the same signals always give the same score, and a wrong score can be traced to one wrong
  signal. The idea comes from an internal Techjays plan for ranking open deals, which keeps the LLM out of
  the scoring path for the same reason.
- **Consequence:** less of the work is done by the agent. To keep real decisions in the loop, the agent gets
  more to look up: past deals with the company and a matching service or past project. Evals shift towards
  checking that the right signals were extracted.
- **Rejected:** the agent computing the score itself from an inlined rubric (the first build).
- **Status:** agreed with the owner and implemented on 2026-12-02. This is the concrete form of the D11 stance
  ("workflow with an agentic core").

### 2026-12-02 · D14 · Every genuine lead gets a draft; the tier sets the email type
- **Chosen:** hot = personal reply proposing a discovery call; warm = reply with two or three qualifying
  questions and an offer to talk; cold = short polite reply asking what they need. Disqualified leads get no
  sales email (students and job seekers are pointed to careers, spam gets nothing). Opted-out contacts get
  no email, whatever the score. A rep approves every draft before it is sent.
- **Why:** a services firm should answer every real enquiry. The score sets priority and effort, not whether
  to reply.
- **Rejected:** the earlier rule of no draft for cold leads.
- **Status:** agreed with the owner and implemented on 2026-12-02, with a new `email_type` eval check.

### 2026-12-02 · D15 · How D12-D14 were built · confirmed 2026-12-04
- **`score_lead` is a tool, and it reads the CRM itself.** The agent passes only what it read in the message,
  plus the `lead_id` or `account_id` it found. If the contact or the company is in the CRM and the agent did
  not look it up, the tool returns an error naming the lookup to make. **Why:** the agent cannot misreport a
  CRM fact, and a skipped lookup fails loudly, which keeps the "evals catch a weakened agent" property.
- **The model writes only reasons and the draft** (`AgentSubmission`). `qualifier/finalize.py` builds the
  final `Qualification` from `score_lead`'s output and removes any draft the email policy forbids.
  A run with no score ends as `no_score`. **Why:** the model cannot contradict the code. This narrows D4:
  still one final schema for every build, but the model no longer fills all of it.
- **`rubric.py` is now the scoring code, not an eval-only reference** (changes D5). The same module scores
  live leads and computes golden-set expectations. **Consequence:** the golden set tests signal extraction
  and lookups, not the arithmetic. Each case is annotated with signals in place of the old intent flags (D8).
- **Past deals are invented.** LeadForge spans 30 days, so the outcome of an earlier lead is not known when a
  later one arrives; real deal history cannot be derived from it. `scripts/build_data.py` generates deals for
  about 30% of accounts, seeded per account, all closed before 2024. They carry no information about the label.
- **Routing moved inside `score_lead`**; `route_to_rep` is no longer an agent tool. Unknown companies go to a
  new triage queue (`queue_new_inbound`). The weaken mode `no-route` became `no-score`.
- **Back-test finding:** the CRM-side points (max 45) get AUC **0.57**, down from 0.64 for the old rubric.
  Expected: the old rubric gave 30 points to engagement, which LeadForge's product-company label responds to;
  the new one moves weight to intent and service fit, which cannot be back-tested. See EVALS.md.
- **Not done:** no run against the real API yet, so the signal definitions in the skill file are untested on
  a real model. The pipeline baseline and the CRM-conflict case from D11 are still open.

### 2026-12-03 · D16 · Test the agent against a fixed pipeline · FINAL (result below)
- **Trigger:** traces from the 2026-12-02 runs show the agent taking the same tool path on 11 of 15 cases
  (`crm_lookup → match_service → deal_history → score_lead`), with only two short branches (company found by domain,
  junk exits early). Since D13 the LLM's real jobs are reading the message and writing the email; neither needs a loop.
  Raw loop 14/15 at $0.070 per lead, Deep Agents 13-14/15 at $0.172. The "agent earns its cost" claim (D11) is unproven.
- **Decision:** build a fixed-path pipeline baseline (at most 2 model calls), add 4 cases where the path cannot be fixed
  in advance (CRM conflict, free-mail sender naming a known company, website in the message, need without catalogue
  keywords), and compare all three builds under fairness rules. Full plan: `docs/plans/agent-vs-pipeline.md`.
- **Pre-registered rule:** the agent is justified if it beats the pipeline by at least 2 of the 4 new cases (mean of 3 runs)
  without losing more than 1 clean case. Otherwise the recommended design is pipeline by default, escalating to the agent
  when code detects a branch condition. Results are reported either way.
- **Timing:** Week 1 deliverables first; Phase 1 (pipeline) this week if time allows, Phases 2-4 on Mon 2026-12-07.
  (In the end all four phases ran on 2026-12-03.)
- **Result (2026-12-03, all builds via subAPI, D19): agent justified, at exactly the threshold.** On the four
  branching cases, mean of 3 runs: pipeline 2.0, raw loop 4.0, Deep Agents 4.0. Clean cases: 8/9 for every build,
  so none lost. All 19 cases: pipeline 16, raw loop 18, Deep Agents 18. No variance across the repeat runs.
- **What the result is really about:** the agents win only where the sender's company is in the message and
  not in the email address (gs-17, gs-18). The CRM-conflict and no-keyword cases, which we expected to need an
  agent, did not. On 15 of 19 cases the pipeline is as accurate at 62% of the raw loop's tokens.
- **Price of the agent:** about 93,000 extra input tokens per extra correct lead for the raw loop and about
  830,000 for Deep Agents. Deep Agents is no more accurate than the raw loop at 4× the tokens (input to D9).
- **What we keep:** the agent stays the main build and the harness subject for Week 2, as the rule says. The
  pipeline stays as the baseline in every eval run. **Open, not decided:** the hybrid (pipeline by default,
  hand over to the agent when the contact and the email domain are both unknown) would likely get the agent's
  accuracy at close to the pipeline's cost; it is untested. Full table and limits: EVALS.md.

### 2026-12-03 · D17 · Choices made while building the pipeline baseline · confirmed 2026-12-04
Phase 1 of `docs/plans/agent-vs-pipeline.md`. Code: `qualifier/pipeline.py`.
- **No forced tool choice.** The plan asked for forced tool use (`tool_choice` = one tool). `claude-sonnet-5-5`
  rejects it (HTTP 400: `tool_choice: type "tool" and "any" are not supported for this model`). **Chosen:** offer
  exactly one tool and tell the model to reply only by calling it. A reply without the call ends the run
  (`no_signals` or `no_submit`). Other option: JSON structured output; not used, to stay close to the raw loop.
  On the 30 real runs so far the model always called the tool.
- **Model call 2 always runs, also when the email type is `none`** (plan step 7 left this open). The reasons come
  from the model as in the agent builds, and `finalize()` already removes a forbidden draft. So the plan's
  "branch 4" is not a branch, and `HAND_CODED_BRANCHES` has **3** entries: unknown contact → look the company up
  by email domain; account known → deal history; `score_lead` error → one retry.
- **A `score_lead` error after the retry ends as `score_error`** (the plan's weaken note said `no_score`).
  `no_score` is kept for "the scoring tool does not exist". Both fail the `completed` check.
- **No second chance on an invalid submission** (`invalid_submission`). The raw loop sends the error back and
  lets the model resubmit; a pipeline with a fixed number of calls cannot. This is a real cost of the design.
- **Same schema and rules as the raw loop.** The signal tool reuses the raw loop's `score_lead` argument schema,
  and both prompts include the full skill text. `lead_id` and `account_id` are filled by code.
- **`match_service` gets the raw message.** The agent builds may rephrase the need; the pipeline cannot.
- **Runner change:** `run_evals` now records model calls and input tokens per case, needed for the comparison.
- **Result:** 15/15 at $0.036 per lead; 2/15 without the CRM lookup. See EVALS.md.

### 2026-12-03 · D18 · Four branching cases and the code they need · confirmed 2026-12-04
Phase 2 of `docs/plans/agent-vs-pipeline.md`. Written **after** the pipeline was committed (`80b2011`), and the
pipeline was not changed for them. Each case has a `why_agentic` note in `evals/golden_source.json`.
- **Cases:** gs-16 the message contradicts the CRM; gs-17 a gmail sender names a known company; gs-18 an
  outlook sender gives the company website; gs-19 a real need whose wording hits no `match_service` keyword.
- **`enrich_company` takes a `name`** (case-insensitive "contains" on the company name). One hit returns the
  company; several return up to 3 candidates with `found: false`, so nobody scores against a guess. It also
  accepts a pasted website (`https://www.x.com/page`) as the domain.
- **`score_lead` accepts a known account for a free-mail sender** (`rubric.FREE_MAIL_DOMAINS`: gmail, outlook,
  yahoo, hotmail, icloud) and adds the flag `personal_email`. Every other domain mismatch is still an error.
  **Risk accepted:** anyone can claim a company from a gmail address and earn its relationship points, so
  these leads always go to human review (`needs_human_review` is already true for a contact not in the CRM).
- **`build_golden.py` reads an optional `company_domain`** so the expected score for gs-17 and gs-18 uses the
  company a careful human would find.
- **No new guidance in the skill file.** The agents learn about the name lookup only from the tool
  description. Telling them "for gmail senders, search by name" would be a hand-coded branch written in prose.
- **No data change:** all four cases use companies and contacts already in the CRM. Points are unchanged.

### 2026-12-03 · D19 · Model calls go through subAPI, not a personal API key · confirmed 2026-12-04
- **Trigger:** the personal Anthropic API credit ran out during Phase 3 of the agent-vs-pipeline plan. The owner's
  manager said to use subAPI (`github.com/arjun-techjays/subAPI`); the owner decided no personal API key from now on.
- **What subAPI is:** a local gateway that looks like the OpenAI Chat Completions API and runs each request through
  the signed-in Claude Code CLI (`claude -p`), so calls use the Techjays subscription. Development only.
- **Change:** `qualifier/llm.py` picks the backend (`LLM_BACKEND=subapi` by default, `anthropic` still works).
  The raw loop and the pipeline keep their Anthropic-style code; a small adapter translates to Chat Completions.
  Deep Agents gets a `ChatOpenAI` model pointed at the gateway (new dependency `langchain-openai`).
- **What is different from the real API, measured on a few trial leads (not a full run):**
  - **Tool calling is emulated**, and it is flaky. The CLI model sometimes tried to call an application tool
    natively, got "No such tool available" and gave up, or returned an empty tool call. Deep Agents (many tools,
    a forced structured-output tool) failed on 8 of 12 trial leads; the raw loop and pipeline on none of 6 each.
  - **Mitigations:** the local subAPI copy has one extra prompt sentence telling the model it has no native
    tools (with it alone, 3 of 8 Deep Agents leads still failed). That sentence is an **uncommitted local change
    to subAPI**, not part of the published tool; it should be proposed to its owner. Every build also retries a
    rejected (HTTP 502) response up to twice (`SUBAPI_RETRIES`). With both, 4 of 4 Deep Agents trial leads
    passed and the gateway rejected none of 35 requests. Small samples; the full run will show the real rate.
  - **Token counts roughly double** (pipeline about 16k input tokens per lead vs 7.8k; raw loop 26k vs 18.7k;
    Deep Agents about 105k vs 50k) because the CLI adds its own prompt and turns. Latency also doubles.
  - **Dollar cost is no longer real.** Traces still estimate it from tokens at API prices; read it as an
    API-equivalent figure. `max_tokens` is not applied. Thinking effort is the gateway default (`low`).
- **Consequence for the comparison (D16):** the fairness rule needs every build on the same backend. The API runs
  of 2 and 3 Dec stay in EVALS.md as history, labelled as API runs. Phase 3 must be re-run in full through subAPI
  and reported as "via subAPI". Results through an emulated tool layer say less about the frameworks themselves;
  that caveat goes into the write-up.
- **Risk:** runs use the same subscription allowance as the owner's own Claude Code sessions. A full Phase 3
  (about 170 leads, the Deep Agents ones at about 100k tokens each) may hit the usage limit; the gateway then
  pauses and returns 429 until the window resets.

### 2026-12-03 · D20 · gs-04: a named project counts as `pain` (owner's decision)
- **Case:** "We're thinking about a mobile app for our drivers at some point. Could you send me your rates?" from
  a VP at an existing client. The annotation said `pain` false (58, warm). The model set `pain` true (68, hot)
  in 7 of 8 runs, across all three builds and both backends.
- **Options:** (1) tighten the `pain` rule so hedged interest does not count; (2) change the annotation to
  `pain` true; (3) accept both tiers for this case only; (4) split `pain` into "names a project" and "hurts now".
- **Decision: option 2.** The skill file already says `pain` is "a concrete problem or project" and lists "we
  need a driver app" as an example, so the model's reading follows the written rule. The annotation was wrong
  by our own rule, not the model. Expected is now 68; within 4 points of the hot line, so warm and hot both pass.
- **Known cost:** any named project earns the 10 `pain` points, so hot will include some casual enquiries. The
  hedge still costs the lead its `timeline` points. Revisit if reps find hot leads too soft (option 4).
- **Effect on recorded results:** none are re-run. Rows in EVALS.md keep the pass counts they had under the old
  annotation. Under the new one the 3 Dec subAPI runs would read pipeline 17/19, raw loop 19/19, Deep Agents 19/19.

### 2026-12-03 · D21 · Richer CRM and three search tools for both builds · confirmed 2026-12-04
- **Trigger:** the owner judged 19 cases too few and too simple to show whether an agent is needed, and asked
  for a CRM and tools that let an agent find a lead's company and history from clues in the message.
- **Data** (`scripts/build_enrichment.py`, all invented, generated by rates, not per test case): delivered
  projects for every won deal (384), company links (72 former names, 93 trading names, 69 parent companies,
  32 old duplicate records merged into another), rep notes (435), contacts who moved company (77).
- **Tools:** `search_crm` (fuzzy search over company names, trading and former names, domains, person names,
  notes, projects), `find_similar_projects` (past work for any client), `account_notes`. `enrich_company`
  now shows an account's links; `deal_history` shows what was delivered; `crm_lookup` shows a contact's move.
- **`score_lead`:** an account may now also be used when the email's domain is unknown to the CRM (flag
  `domain_not_in_crm`, review) or belongs to an old duplicate merged into that account. Passing the duplicate
  itself returns an error naming the right account. Points and tiers are unchanged.
- **Both builds get every tool** (owner's decision, 2026-12-03), so a difference in results comes from who
  chooses the steps, not from which tools exist. The agents' instructions got one generic sentence: if a lookup
  finds nothing, several matches or something unexpected, try the other tools with clues before giving up.
- **New checks:** `company` (right company), `lead` (right person), `email_content` (the draft mentions the
  expected past work). Email grading sits behind a switch (`evals/graders.py`): `code` now; a slot named
  `jev` for the owner's "Jev decision model" once its interface is known.

### 2026-12-03 · D22 · Pipeline version 2: company name and website from the message · confirmed 2026-12-04
- **Owner's decision:** a company name or website in the message are basic properties a pipeline should use.
- **Change:** for a contact not in the CRM, one extra model call reads the sender's company name and website;
  code then looks the company up by email domain, then website, then name, then close-spelling search (top
  match only if it scores at least 0.85 and leads the next by 0.05). With an account it always fetches deal
  history and notes; it always runs the service match and similar-project search. 6 hand-coded branches.
- **What it still does not do** (by design, nothing case-specific): follow a link it finds (parent company,
  merged record, a moved contact), choose between similar candidates, or look up a person named in the text.
- **Frozen** in commit `51a6ecf`, before the 60-case set was written (fairness rule 2). Version 1 produced the
  19-case results (D16).

### 2026-12-03 · D23 · Round 2 result: hybrid design; raw loop over Deep Agents · confirmed 2026-12-04
- **What ran:** 60 leads (`evals/golden_v2.jsonl`), pipeline v2 and raw loop once each plus 3 repeats on the 37
  hard leads, the weakened pipeline, and Deep Agents once. Plan and rules: `docs/plans/agent-vs-pipeline-v2.md`.
- **Pipeline vs raw loop:** 36.5 vs 47.25 of 60. The agent wins three hard types outright (forwarded emails,
  look-alike company names, merged records: pipeline 0 of 14, agent 11.5). It lost 2 of 23 control leads
  where the rule allowed 1, so by the rule fixed beforehand the **pipeline is sufficient by one lead**.
  Cost: $0.38 per extra correct lead on this mix; under $1 if about 8% of real leads are of the won types.
- **Decision (recommended, not yet built): the hybrid.** Pipeline for every lead; hand-off to the agent when
  code detects a forwarded message, several matching companies, or a merged record / scoring error. This keeps
  the pipeline's cost and reliability on ordinary leads and the agent's wins on the cases it handles better.
- **Deep Agents vs raw loop:** 45 vs 48 on matching single runs, at 3.2× the tokens and 2.2× the time; it wins no
  type the raw loop fails. **Deep Agents is not needed for this task.** Input for D9: on these numbers the raw
  loop is the better agent build; what Deep Agents might still offer (middleware hooks, human approval for
  Week 2) is not measured.
- **Owner's "gather everything" idea:** not borne out. Neither agent looked up returning contacts' old projects,
  and parent-company work was found only some of the time. The agent's value is following what a lookup
  returns, not searching widely unprompted.
- **Open:** build and measure the hybrid; harness fixes for the agent stopping without a submission (v2-02);
  owner to confirm this entry and D17-D22.

### 2026-12-03 · D24 · Two more framework builds: OpenAI Agents SDK and Google ADK · confirmed 2026-12-04
- **Trigger:** Arjun's 1:1 (2026-12-03): Week 1 is about comparing 2-3 agent frameworks. Owner chose the OpenAI
  Agents SDK and Google ADK (plan `docs/plans/week1-finish.md`).
- **Builds:** `qualifier/openai_agent.py` and `qualifier/adk_agent.py`; same tools, prompt, `score_lead`,
  `finalize()` and trace format; both reach Claude through subAPI. Submission via a `submit_qualification` tool
  in both (structured output cannot be combined with tools in subAPI).
- **ADK needed a subAPI fix:** LiteLLM omits `content` on a tool-calling assistant message (allowed by the OpenAI
  format); subAPI required it. One line in the local subAPI copy, its tests pass. Together with the D19 prompt
  sentence, two local subAPI changes to propose upstream.

### 2026-12-03 · D25 · A 120-lead set with 60 generated leads; round-3 results · confirmed 2026-12-04
- **Owner's request:** test on more than 100 leads before submitting. Choices (owner): generated then checked,
  all five builds, subAPI at 4 concurrent requests.
- **How the 60 new leads were made** (`scripts/generate_leads.py`): code picks unused CRM records per lead type
  (same mix as the hand-written 60) and the target signals; Claude writes each message; a second, blind Claude
  call must read the same four intent signals; code checks required and forbidden text. All 60 passed on the first
  try; a manual read of 15 found no problems. Expected answers are computed by code as before.
  **Known weakness:** writer and checker are the same model, so their agreement is not independent proof.
- **Results (EVALS.md "Round 3"):** pipeline 66, raw loop 92, OpenAI Agents SDK 99, ADK 90, Deep Agents 91 of 120.
  Hybrid confirmed (by one lead again); Deep Agents not needed; D9 reopened (SDK +7 over the raw loop).
- **Finding:** the raw loop lost 10 runs to an empty model reply mid-task and stopped; the SDK lost 3. A harness
  rule (if the reply has no tool call before a submission, ask the model to continue) is a Week 2 item.

### 2026-12-04 · Week 1 reflection
- **What the framework made easy (OpenAI Agents SDK):** tool schemas straight from Python signatures and
  docstrings (no hand-kept JSON), a turn limit, lifecycle hooks that write our trace in a few lines, and a clean
  way to stop on the submission (`tool_use_behavior`). Swapping the model endpoint (subAPI or LiteLLM) is one line.
- **What it got in the way of:** its built-in tracing exports to OpenAI's platform and had to be switched off;
  structured output cannot be combined with tools through subAPI, so the submission is a tool, as in the raw loop.
  Across frameworks, ADK needed a gateway fix for Claude and Deep Agents tripled the token bill with features this
  task does not use.
- **What the comparison taught us:** the framework barely changes accuracy on this task (all four agent builds
  within 9 leads of 120); it changes cost, reliability and the hooks available for Week 2. Code-side scoring (D13)
  is what made the builds comparable: the model only reads and writes.
- **Worst eval failures and fixes:** a crash on a 7-item reasons list (schema max removed, trimmed in code);
  gs-04 (a named project vs "concrete problem"; annotation changed, D20); empty model replies ending runs (open,
  Week 2 harness); an agent that stopped before scoring (Week 2: require a score before a submission).
- **Where an agent earns its cost:** only where the next lookup depends on what the last one returned (forwarded
  emails, look-alike names, merged records). Everything else a fixed pipeline does as well for half the cost, so
  the recommended design is a hybrid (D23, D25).
- **Next (Week 2):** build the hybrid, add the harness rules above, human approval before any send, and swap the
  custom rubric for established sales frameworks (BANT plus one modern framework), as Arjun advised.
