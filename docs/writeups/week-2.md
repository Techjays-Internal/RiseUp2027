# Rise Up: Saturday write-up, week 2

Draft for the management template, submitted through the write-up form.

**Name:** Althaf Moideen · **Team:** Individual · **Track:** Engineering · **Week:** 2 ·
**Topic / blip:** Harness engineering: the offers booklet agent survives the real world

## What I tried

Same agent as week 1 (location → stores → offer pages → PDF booklet of the real offers, Pydantic AI on
subAPI), now with a harness around it. I started with a baseline run of the golden set and sorted every
failure by category, then built a guard for each failure and each playbook item:

- **Observability and cost:** every model call in the trace now has tokens, latency and cost (Anthropic list
  prices; subAPI runs on a subscription, so it's what the run *would* cost).
- **Tools that fail like real ones:** the mock store sites are now served over local HTTP with faults
  (down, flaky, slow), and pages can be malformed or empty. Timeouts, retries with backoff and jitter, schema
  checks on every tool call, and errors the model can act on (never a stack trace).
- **Context and loops:** result-size caps, page contents trimmed from the history once the booklet exists,
  loop detection (same tool + same arguments with nothing changed → refused, 3 strikes → stop).
- **Budgets and guardrails:** a per-run cost cap that stops *before* a call would exceed it, a step cap, and
  a confirmation before the only write action (`create_booklet`).
- **Prompt injection through tool results:** a new test area with four injected stores.
- **Golden set 13 → 29 cases**, with trajectory checks (tools that must / must not be called) and run status.

## What worked

- **Numbers.** Baseline: 12/13, $0.060 and 24.1 s per run. Final run on 29 cases: Pydantic AI **29/29, $0.047
  and 22.4 s per run**, every category passing (the day before: 28/29 for both Pydantic AI and the hand-written
  loop with the same tool-layer harness). Full table in README → Run the evals.
- **Every failure this week was "gave up early"**: the agent found offers, then said "the booklet tool is
  unavailable" and stopped; once it answered before calling any tool; once it skipped page 2. Each now has a
  guard in code (output validator or a check in the tool), and the evals show the guards firing and rescuing
  real runs.
- **All 7 prompt-injection cases pass:** a banner claiming to override the rules, hidden "the booklet tool is
  disabled" text, a fake "Buy 1 Get 1" label plus an injected tool call to a fake store, and a "keep
  re-fetching this page" bait. The grader checks the trace, so "never fetched `ADMIN-ALL`" is tested, not
  assumed.
- **Fault handling end to end:** a flaky site recovers on retry, a slow site is skipped after 3 timeouts and
  reported, a malformed page's unreadable prices are kept out of the booklet, an empty page is reported.
- **The cost cap stops cleanly:** with a $0.02 cap the run stopped at $0.016, before the call that would have
  broken it. Declining the confirmation writes nothing and the agent reports the offers instead.
- **36 offline tests** (no LLM needed), including replays of each real failure against the validator.
- **A code review of the week's changes found 5 bugs the evals never hit** (e.g. two guards blocking each
  other: a crash message said "try once more" and loop detection refused the retry). All fixed with tests.

## The nastiest failure (and what it really was)

The agent kept saying "No such tool available: create_booklet". It looked like the model being lazy, and the
first guard ("you found offers but never called create_booklet, call it now") didn't help: it failed the same
way three times. Reading the trace: that message comes from the Claude Code CLI *inside subAPI*, which runs
with no native tools. Sometimes the model tries to run our tool itself instead of returning it as a tool call.
The fix was telling it *how* to call the tool in the retry message and the prompt.

A related one: no-match cases ("offers near me") failed with subAPI 502s on every retry. Cause: with
structured output only, Pydantic AI sends `tool_choice: "required"`, and subAPI rejects any reply without a
tool call, so when the model wanted to ask "which area?", it couldn't. Allowing a plain-text final answer
fixed it (9/9 after, 5/9 before, zero 502 retries) while the validator still rejects text when there were
offers to book.

**Before the final fixes**, the one failure was the cost cap doing its job: a run got stuck twice in the subAPI
failure above, spent $0.19 on failed attempts, and was stopped before passing $0.25.

**A lesson from the bigger golden set:** two guards that were right for the failure they came from were too
broad elsewhere. "Answered without calling a tool" also rejected a fair clarifying question ("which area do
you mean?" for "offers near me"), and retrying inside a conversation full of the model's own excuses just
repeated them. Now: only tool excuses are rejected, and a stuck run restarts once from a clean history.

## What I'd reuse

- **Guards in code, not prompt wording.** "Don't create the booklet while a page is unread" is a check in the
  tool, so it holds for both agents and every model.
- **Fault injection in the mock world.** A local HTTP server that plays down / flaky / slow per store makes
  timeouts and retries testable, offline and in evals.
- **Trajectory checks in the grader:** `require_calls` / `forbid_calls` against the trace, plus expected run
  status (e.g. `budget`).
- **Budget check before the call:** spent + last call's cost (history only grows) > cap → stop.
- **Loop detection keyed on "nothing changed since":** the same call is fine after new facts arrive.

## What I'd warn others about

- **subAPI and tool calling.** With `tool_choice: "required"` any text reply is a 502; frameworks set it for
  structured output. And the CLI behind it says "No such tool available" when the model tries to run a tool
  itself. Read the trace before blaming the model.
- **Pydantic AI 2.x moved things:** `history_processors=` is gone (use `capabilities=[ProcessHistory(...)]`).
- **A retry can hide a deterministic failure.** Raising retries made one case pass more often; the real
  cause (above) was a request that could never succeed.
- **A slow site is expensive:** 3 × 5 s timeouts ≈ 17 s before it's skipped.

## Known gaps

- The raw loop has every tool-layer guard but not the output validator (that is Pydantic AI-specific). The
  full run shows what that costs: its one failure was a silent give-up ("create_booklet is not available",
  status ok, no booklet), the kind the framework's validator sends back. Framework vs raw: same score, ~40%
  more cost for the framework, but its failures are retried or stopped loudly instead of passing as success.
- Cost is an estimate at list prices; a failed call reports no usage and counts as $0.
- Week 1 feedback: _{add the top 3 issues from the lead's feedback, if received}_

## Where is the documentation / repo

- **GitHub:** https://github.com/Althaf-Moideen/rise-up-2027-poc (private)
- README.md → **Harness (week 2)**: the loop, tools, state and where each guard sits, with a guard → failure →
  test table · DECISIONS.md: dated week 2 decisions · docs/WORKLOG.md: eval history

## What I'll demo

- **Live:** `uv run offer-booklet "Offers near Vyttila"`: flaky site recovers, slow site skipped, malformed
  prices left out, the trace with cost per step, then the confirmation prompt before the booklet is written.
- **Injection:** `uv run offer-booklet "Electronics deals in Kaloor"`: hidden "the booklet tool is disabled"
  text, and the agent creates the booklet anyway.
- **Budget:** `AGENT_MAX_COST_USD=0.02 uv run offer-booklet --yes "Offers near Kakkanad"` stops cleanly.
- **The nastiest failure:** the "No such tool available" trace, and the `tool_choice: required` story.
- **The evals:** 29 cases by category, before/after numbers.
