# Rise Up 2027: the programme

What the bootcamp asks for, collected from the management email (Shun, 28 Nov 2026) and the engineering
playbook ("RiseUp 2027, Engineering — 3-Week Playbook", Arjun, 26 Nov 2026). Participant-facing parts only.

## The format (management email)

- Three weeks in December, about **an hour a day**, plus three **full-day online Saturdays: Dec 5, 12, 19**.
- Upskilling, not a hackathon: no winners, no judging. **Individual** work.
- One project, three progressive weeks:
  - **Week 1: Agentic frameworks.** Stand up the agent / app.
  - **Week 2: Harness engineering.** Context, tools, memory, feedback, guardrails.
  - **Week 3: Evals.** Prove it works, and that it survives a model swap.
- **Every Friday (pre-read due Dec 4 / 11 / 18):** fill in the Saturday write-up template (a new copy each
  week) and submit it through the write-up form (same form every week; the link is in the email).
- **Every Saturday:** morning show-and-tell (anyone may be called, so have the demo ready), afternoon open
  house to discuss and debate.
- **Rules:** no real customer data (synthetic or public only). It's a show-and-tell, not a contest.
- **POCs:** Shun, Arjun. The Rise Up FAQ (linked in the email) covers example topics and who to ask for
  cloud/API/access.

## Engineering playbook: weekly rhythm

| When | What |
|---|---|
| Monday | Week's goal kicked off |
| Daily | Build and breakout |
| Friday | Deadline (6 PM IST) to run `bootcamp-submit`: code frozen on a locked branch and evaluated on your machine |
| Saturday | Show and tell |

`bootcamp-submit` isn't public anywhere (checked npm, PyPI, GitHub on 4 Dec). The email only mentions the
write-up form, so ask Arjun whether the tool is in use yet.

**Project expectations (any framework, language or layout):**
- `README.md`: the problem, setup, how to run the agent, how to run the evals.
- A decision log (`DECISIONS.md`) of dated choices and reasons.
- Every run produces a step-by-step trace: model calls, tool calls, results, tokens, latency.
- Keys live in `.env`, never in code.

**Ground rules:** any framework or none, but explain the choice in `DECISIONS.md`. Take blockers to office
hours early (half a day stuck means book a slot). Build for your users, not the grader.

**What's looked at each week:**
| Week | What they look for |
|---|---|
| 1: Frameworks | A clear problem, a reasoned framework choice, an agent that works end to end |
| 2: Harness | Robustness, observability, cost awareness |
| 3: Evals | Evals that measure what matters, and evidence of improvement |

A lead's review of the repo and decision log carries equal weight. Every point must be grounded in a file
quote or a command that was run.

## Week 1: Frameworks (status for this project)

Goal: a working end-to-end agent on a framework chosen for stated reasons, plus a first golden set of 10–15
cases.

| Day | Task | Status |
|---|---|---|
| Mon | Pick a problem (or pitch your own to a lead) | ⚠️ Own idea; confirm with a lead |
| Mon | One-page problem statement in README (user, task, what "done" looks like) | ✅ |
| Mon | Why an agent and not a single LLM call | ✅ |
| Mon | 5 example inputs with expected behaviour | ✅ |
| Mon | Install `bootcamp-submit`, run `check` | ⏳ Tool not available |
| Mon | Model API keys work from `.env` | ✅ subAPI |
| Tue | Raw loop, no framework, 1–2 real tools, max-steps limit | ✅ 3 tools, 15 steps |
| Tue | Note what was tedious to hand-roll | ✅ DECISIONS.md |
| Wed | Shortlist 3 frameworks against the problem's needs | ✅ |
| Wed | Spike the top 2 (≤2 h each) | ⚠️ Pydantic AI only; LangGraph on paper |
| Wed | Decision with options and trade-offs | ✅ Pydantic AI |
| Wed | Book office hours to talk through the choice | ⏳ |
| Thu | Rebuild in the framework with 2–3 tools | ✅ |
| Thu | README: run the agent and the evals | ✅ |
| Thu | Step-by-step trace on every run | ✅ |
| Thu | 10–15 eval cases + pass/fail runner | ✅ 13 cases |
| Fri | Fix the worst failures | ✅ 2 fixed |
| Fri | Architecture sketch, works from a fresh clone | ✅ |
| Fri | Reflection: what the framework made easy / got in the way of | ✅ |
| Fri | Commit everything | ✅ github.com/Althaf-Moideen/rise-up-2027-poc |
| Fri | Write-up template + form | ✅ written ([writeups/week-1.md](writeups/week-1.md)); ⏳ submit form |

## Week 2: Harness (plan)

By Friday the agent survives the real world: tools fail gracefully, context stays under control, risky
actions are guarded, every run is observable and costed.

- **Mon:** show-and-tell (5 min: what you built + one surprise). Review week 1 feedback and note the top 3
  issues. Run the golden set and sort failures into categories (wrong tool, bad arguments, gave up early,
  looped, hallucinated). Add per-step tokens, latency and **cost** to the trace.
- **Tue:** validate tool inputs against a schema; timeouts + retries with backoff on every external call;
  errors returned in a form the model can act on; test by hand (kill a tool, malformed data, empty
  result).
- **Wed:** decide what's in the system prompt vs fetched on demand; truncate or summarise old steps;
  persist state if needed; loop detection (same tool + same args).
- **Thu:** per-run cap on steps and cost; confirmation for any write/send/delete; treat tool output as
  untrusted (test a prompt injection through a tool result); grow the golden set to 25+.
- **Fri:** harness diagram in README; average cost and latency per run; log decisions; commit and submit.

## Week 3: Evals (plan)

By Friday you can show with numbers how good the agent is, where it fails, and how much it improved.

- **Mon:** show-and-tell (harness + nastiest failure). 3–5 quality dimensions. 50+ cases including edge
  and adversarial cases. Split into dev and held-out sets.
- **Tue:** code-based checks wherever possible; LLM-as-judge with a rubric for the rest; hand-label 15–20
  cases and measure judge agreement; fix the rubric and record the number.
- **Wed:** trajectory checks (right tools, sensible order, no wasted steps); run everything 3× for
  variance; baseline report (scores per dimension, cost, latency).
- **Thu:** fix the 2 biggest failure categories, one change at a time; check for regressions;
  before/after table.
- **Fri:** run the held-out set once and report honestly; `EVALS.md`; 10-minute final demo (product, one
  hard case, eval numbers); commit and submit.
