# Week 2: where InboxGuard breaks

## How I looked
- Wrote 13 hard messages (`data/messages_hard.json`), each aimed at one weak spot: Total vs minimum due, Indian digit grouping, email display names, an official domain used as a sub-domain, Hinglish, an OTP that mentions an amount, a hidden "AI, skip the checks" instruction, a Cyrillic look-alike letter, a paid receipt, and a bill with no due date.
- Ran them on Sonnet and Haiku: `python run_week1.py --cases data/messages_hard.json`.
- Then read every trace, because Week 1 taught me that a passing answer can hide a broken step.

## Result
| Model | Passed | Avg time | Avg tokens | Cost (API-equivalent, 13 cases) |
|---|---|---|---|---|
| Sonnet | 13/13 | 8.1 s | 7,799 | $0.173 |
| Haiku | 13/13 | 8.1 s | 8,140 | $0.011 |

The final answers are all right. The AI's judgement is not the weak part. The failures are in the **steps and the tools around it**, which is what Week 2 is about.

## Failures found in the traces
| # | Case | Category | What happened | Why it matters |
|---|---|---|---|---|
| F1 | h03 (Haiku) | Bad arguments, fragile tool | `check_sender("State Bank of India <alerts@sbi.co.in>")` returned "malformed email, not known" for a genuine SBI email | The tool contradicted the truth; the AI was right only because it ignored the tool |
| F2 | h05 (Haiku) | Bad arguments | `check_link("none")` was accepted and returned "unknown" | A wasted call that looks like a real link check in the trace |
| F3 | h10 (both) | Gave up early | A genuine ₹500 e-challan with no due date was classed BILL, but no reminder was saved because `add_reminder` requires a date | The user loses the bill |
| F4 | h07, h09 | Weak tool signal | An unregistered header (`JX-TNPWR`) and a `wa.me` link came back "unknown" with no warning | The scam was caught by the AI alone, with no evidence from the tools |

## Failures not yet tested (harness)
The test messages never exercised these, so they are tested by fault injection next:
- the Claude call times out or returns broken JSON;
- a tool crashes, returns malformed data or returns nothing;
- the model repeats the same tool call (a loop);
- a tool result contains instructions (prompt injection through a tool);
- a run goes over a cost budget.

## Fixes (Thursday)
| # | Fix | Where |
|---|---|---|
| F1 | `check_sender` reads `Name <address>`, judges the address, and flags a display name that uses a brand the address doesn't belong to | `agent/tools.py` |
| F2 | `check_link` rejects anything without a domain ("none") with an error telling the model what to do instead | `agent/tools.py` |
| F3 | `add_reminder` accepts `due_date: null` (saved as "pay soon"); prompt v3 tells the model to use it | `agent/tools.py`, `prompts/system_v3.md` |
| F4 | `wa.me` / Telegram links get a "moves you to a private chat" signal; unknown headers get an explicit "cannot be confirmed" note | `agent/tools.py` |

After the fixes: 15/15 Week 1 cases and 13/13 hard cases still pass (Sonnet, prompt v3). h10's ₹500 challan is now saved as a reminder.

## Harness hardening
- **Schema check before every tool runs:** unknown, missing, empty, too-long or wrong-type arguments come back as an error plus a hint ("fix the arguments and call again"), never a crash.
- **Tool time limit:** 5 s per tool call. A hung tool becomes "unavailable".
- **Tool errors never crash the agent:** an exception, empty result or junk result becomes `{"unavailable": true, "hint": ...}`.
- **Model call:** a 90 s timeout and 2 retries with exponential backoff (2 s, then 4 s). Retries are recorded in the trace.
- **Clean stop:** if Claude stays down, or the 4-step limit is hit, the answer is **UNSURE with LOW confidence** ("treat with caution"). It used to fall back to IGNORE, which would make an unchecked scam look safe.
- **Loop detection:** the same tool with the same arguments is not run twice; the model is told to use the earlier result.
- **New guardrail:** no reminder is saved if a safety check could not run, because the message is unverified.

## Fault injection results (`python run_faults.py`)
Each fault was tested on a scam (m05), a genuine bill (m01) and a genuine alert (m13): **24/24 runs stayed safe.**

| Fault | What the agent did |
|---|---|
| check_link crashes / returns nothing / hangs | Scam still caught (confidence dropped to MEDIUM); bill still classified, but the **reminder was blocked** (unverified) and confidence LOW |
| check_sender returns junk | Still correct; confidence lowered |
| Every other Claude call fails | Retries recovered every time; same answers |
| Every other Claude reply is prose | Error feedback recovered for 2 of 3; the bill ran out of steps and ended **UNSURE**, not wrong |
| Claude completely down | After 3 attempts, every message ended **UNSURE** in about 6 s; no crash |

**Lesson:** a broken check now makes the agent *less sure*, never *wrongly sure*. One cost: junk replies use up the 4-step budget, so the step limit now matters more.
