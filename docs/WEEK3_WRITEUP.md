# Rise Up 2027: Write-up, Week 3 (Evals)

**Project:** InboxGuard, an agent that classifies an SMS or email as BILL, DEADLINE, SCAM or IGNORE (UNSURE when it can't verify).
**Stack:** LangGraph, with Claude Sonnet and Claude Haiku called through the Claude Code CLI. All data is synthetic.

Details: [README](../README.md) · [decisions](../DECISIONS.md) · [week 2 write-up](WEEK2_WRITEUP.md)

## The problem I started with
At the end of week 2 I removed the agent's checking tools and the score didn't move (29/29 with and without them). **My tests couldn't tell a weaker agent apart.** They checked only the final label, and my scams were easy to spot from their words alone. This week was about fixing the tests, not the agent.

## What I tried
1. **Fixed the evaluator's week 2 finding** (a tool result with non-JSON values crashed `execute_tools`). Every tool result is now turned into plain JSON first: odd values become text, and an unreadable result counts as an unavailable check. New fault mode `nonjson` and 4 tests.
2. **Copy-paste scams** (`data/messages_clones.json`, 14 cases): 6 genuine messages, plus 8 copies with **exactly the same words** where only the sender and/or the link is fake. Each case has a `category`, and the runner prints a pass count per category.
3. **Removed the tools again** on the new set: still 14/14. That was a surprise (see "What didn't work").
4. **An evidence check** (`evidence_from_tools`). A SCAM answer passes only if a tool flagged the sender or the link. A BILL/DEADLINE answer passes only if `check_sender` confirmed the sender. "Right label, no proof" now fails.
5. **Rescoring for free** (`--rescore`). Saved traces are scored again with the new check, with no model calls, so the week 2 runs could be re-judged.
6. **A new guardrail found by the evals:** no reminder unless the sender is verified.
7. **Compared two models** (Sonnet and Haiku) on all 43 cases, and measured **cost by step**.

## Results

### The tests can now tell a weaker agent apart

| Set | Full agent | No tools, scored on label only (week 2 way) | No tools, with the evidence check |
|---|---|---|---|
| Week 1 (15) | 15/15 | 15/15 | **3/15** |
| Hard (14) | 14/14 | 14/14 | **3/14** |
| Copy-paste (14) | 14/14 | 14/14 | **0/14** |

Removing the tools now drops the pass rate from **100% to 0–21%**. The few tools-off cases that still pass are IGNORE/UNSURE answers, where there is nothing to prove.

Confidence tells the same story on the copy-paste set: **11 of 14 HIGH with tools, 0 of 14 without**.

### Per category (copy-paste set, full agent, Sonnet)

| Category | Result |
|---|---|
| genuine | 6/6 |
| fake_link (real header, look-alike link) | 1/1 |
| fake_sender_and_link | 5/5 |
| no_red_flag_link (no tool raises a signal; SCAM or UNSURE accepted) | 2/2 |

### Model comparison (43 cases, one run each)

| | Sonnet | Haiku |
|---|---|---|
| Right label | 43/43 | 43/43 |
| Backed by tool evidence | 43/43 | 43/43 |
| All checks passed | **43/43** | 41/43 |
| HIGH confidence | 40/43 | 39/43 |
| Avg time per message | 8.7 s | 11.2 s |
| Cost per message (as reported by the CLI) | ~$0.014 | ~$0.0008 |

Haiku's 2 fails were the same habit both times: calling `check_link` on something that isn't a link (the word "none", for a message with only a phone number). The tool answered "not a link" and no harm was done, but it's a wasted step that the trajectory check catches. Both models use about the same number of tokens (~9,000 per message), so the cost gap comes from the price per token as the CLI reports it, which includes prompt caching. **Caveat:** this is one run per case. A real model decision needs repeated runs.

### Cost by step (Sonnet, 43 runs)

| Model call | Share of cost |
|---|---|
| 1. First look: decides which tools to call | 30% |
| 2. Reads the tool results and decides | 47% |
| 3. After the user confirms a reminder | 22% (only 15 of 43 runs) |

Each step re-sends the whole conversation, so the input grows from ~3,400 to ~4,200 tokens. The second call is the most expensive. Haiku shows the same pattern.

## What didn't work
- **The copy-paste scams alone didn't make the tools matter.** Without tools, Sonnet still caught all 8 copies, because it already knows that `airtel.in` is Airtel's website and that a mobile number isn't a bank. Look-alike links are visible in the message itself. **What changed was confidence, not the label**, and a label-only test can't see that. That pushed me to check the evidence instead of making the scams harder.
- **Tools would change the label only for facts the model can't know:** a private list of registered senders, or newly registered domains. My test set doesn't model that yet.
- **The evals found a real gap in the agent.** Without the tools, it saved reminders for 6 bills it couldn't verify (at MEDIUM confidence). That's now blocked (see below).

## Changes to the agent this week
- `run_tool`: every result becomes plain JSON. An unreadable result is marked unavailable.
- `Trace.write_blocker()`: one place for all three write rules (suspicious link, failed check, **unverified sender**). It's used when `add_reminder` is called and again in the `confirm` node at write time.
- Live re-checks:
  - With tools: 14/14, and 6 reminders for the 6 genuine messages.
  - Without tools: **0 reminders saved**.
- Offline tests: 68 → **75**, all passing in about 2 s.

## What I'd reuse
- **Score the evidence, not just the answer.** A right label with no proof behind it is a lucky guess.
- **Ablation as a test of the tests.** If removing a component doesn't drop the score, the eval is blind to that component.
- **Keep the traces, and rescore them.** New checks can be run on old runs for free.
- **Read the confidence.** It moved long before the label did.

## Next
- **Gemini:** run the same 43 cases through Gemini (not set up yet: it needs a Gemini CLI or API key).
- **Repeated runs** (3–5 per case) before choosing a model. Haiku looks good enough for this task at a fraction of the cost.
- **Cases where only the tools can know:** a regional sender only on the private list, or a brand-new domain.

## How to reproduce
```
python -m pytest tests -q                                        # 75 offline tests, no AI call
python run_week1.py --cases data/messages_clones.json            # copy-paste scams
INBOXGUARD_DISABLE=check_link,check_sender python run_week1.py --cases data/messages_clones.json
python run_week1.py --rescore --cases data/messages_hard.json    # rescore saved traces (free)
INBOXGUARD_MODEL=haiku python run_week1.py --cases data/messages_clones.json
INBOXGUARD_FAULT=check_link=nonjson python -m agent.graph "VM-AIRBIL" "Your Airtel bill of Rs.899 is due on 15-Dec-2026. Pay at airtel.in/pay"
```
