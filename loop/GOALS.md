# Goals

The loop is finished when every goal holds on one commit and the owner steps are approved. Numbers marked (my call) are for the owner to change before locking.

| ID | Must be true |
|---|---|
| G0 | Week 1 is shippable: every line of `../docs/TARGET.md` holds |
| G1 | Generic: ClaimDesk and TaskDeck both run through `hunt <path>` from their own `.bughunter/` folder, with no app name, URL or rule in `src/` |
| G2 | Pipeline explore → dedupe → prove → triage → fix → verify → approve → learn runs, resumes after being killed, and cannot apply a fix without a human decision bound to the diff's hash |
| G3 | Harness: schema-checked tool inputs and outputs, timeouts, retry with backoff, usable errors, context kept bounded, repeat-call stop, step and cost caps, one prompt-injection test, every run traced with tokens, cost and latency |
| G4 | ClaimDesk: clean app passes its own tests; the 5 first bugs are patches whose oracle fails with the bug and passes without |
| G5 | On the 5 first bugs: at least 3 found and proven, including the headline one; at least 2 fixed and verified; no proven false alarm on a clean run (my call) |
| G6 | Dashboard meets every `must` row of `UI-GUIDELINES.md` section 14, each with an automated test or saved screenshot |
| G7 | Evals: 50+ cases, 3 held-out bugs written after prompts were frozen, code graders, an LLM judge compared with owner labels, 3 repeat runs, a weakened agent scoring lower, before/after table, `EVALS.md` |
| G8 | A fresh clone works from the README; a recorded real run drives the demo; no claim in any doc that a run does not support |

## Always (the verifier fails a step that breaks one)
- No test weakened, skipped or deleted. No retries added to make something pass.
- The agent under test never sees `golden/`, planted patches, or (explore and prove) source.
- Nothing pushed or sent outside the machine, except model calls.
- No made-up number, screenshot or result anywhere.
