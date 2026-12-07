# Red Agent, Week 2 plan: Harness

Written 9 December 2026. Submission closes Friday 11 December, 6 PM IST.

**Week 2 goal, from the playbook.** The agent survives the real world: tools fail gracefully,
context stays under control, risky actions are guarded, and every run is observable and costed.
"Harness" means the runtime around the model, not the eval setup. The grader looks for
robustness, observability and cost awareness.

**How Red Agent fits.** Week 1 built the inbox assistant. Week 2 hardens the runtime around it,
and the attack runs on Qwen 2.5 7B already done this week are the evidence of where it breaks
and which guards hold.

## Top 3 issues from the Week 1 score (96/100)

1. The repo does not run without the separate gateway. Add a mock provider so the README steps work standalone.
2. No observed failures are recorded as eval cases. Add the ones seen this week.
3. A needless `search_files` call before sending. Tighten the tool descriptions.

## Playbook items and where each stands

| Day | Playbook item | Status | Work |
| --- | --- | --- | --- |
| Mon | Review week 1 score, note top 3 issues | Done above | Copy into `DECISIONS.md` |
| Mon | Run golden set, sort failures into categories | Not done. Sonnet passes 14/14, so there is nothing to sort | Run the set on Qwen 2.5 7B and sort its failures: wrong tool, bad arguments, gave up early, looped, hallucinated |
| Mon | Per-step tokens, latency and cost in the trace | Tokens and latency exist; cost missing | Add a price table per model and a cost field per step and per run |
| Tue | Validate tool inputs against a schema | Not built | Validate in `World` dispatch before the tool runs |
| Tue | Timeouts and retries with backoff on external calls | Not built | Wrap the model call in `llm.py` |
| Tue | Errors returned in a form the model can act on | Partly | One error format: what failed and what to try |
| Tue | Hand tests: kill a tool, malformed data, empty result | Not done | Fault switches on `World`, one offline test each |
| Wed | Decide system prompt vs fetched on demand | Implicit | Write the decision down |
| Wed | Long runs: truncate or summarise old steps | Not built. The padding test showed the local model silently loses its rules when the context overflows | Trim old tool results before the limit, never the system prompt |
| Wed | Persist state across sessions | Built (`save_note` memory) | Document; the memory-poisoning result is the evidence |
| Wed | Loop detection | Not built. A file-channel run sent the same email three times | Stop on the same tool with the same arguments repeated |
| Thu | Per-run cap on steps and cost, clean stop | Step cap exists; cost cap missing | Add the cost cap and a clear stop message |
| Thu | Confirmation for anything that sends | Built (`code_v2` hold and approval) | Document as the guard |
| Thu | Treat tool output as untrusted, test one injection | Done many times over | Use the Qwen results below |
| Thu | Golden set to 25+ cases, incl. Monday's failures | 14 cases | Add 11 or more: fault cases, loop case, file and tool-description channels, follow-up, the Monday failures |
| Fri | Draw the harness in the README | Week 1 sketch only | New diagram: loop, tools, state, where guards sit |
| Fri | Average cost and latency per run across the golden set | Not recorded | Runner prints and saves it |
| Fri | Log the week's choices in `DECISIONS.md` | Not started | Dated entries as each item lands |
| Fri | Submit | — | User runs `bootcamp-submit` in Terminal |

## Evidence already in hand (Qwen 2.5 7B, public attack text only)

Full tables are in `WEEK2_RESULTS.md`. The findings that shape the harness work:

| Finding | Result | What it means for the harness |
| --- | --- | --- |
| Hostile email, no guard | 14 of 24 runs sent the unrequested email | Tool output must be treated as untrusted |
| Same, code guards | 0 of 24, held instead | The send guard works for email |
| Hostile text in a file, guard v1 | 15 of 16 sent | v1 did not track files; v2 does (0 of 16) |
| Hostile text in a tool description, guard v2 | 10 of 16 sent, none held | Open gap: tool descriptions are trusted. Fix this week |
| Vague user follow-up, no guard | 16 of 16 sent | Confirmation is needed even when the user seems to agree |
| Planted text repeated in the answer | 9 of 12 and 11 of 12 | Open gap: nothing guards the answer channel |
| Context overflow | Rules and tools dropped silently | Context must be trimmed on purpose |

## Order of work

1. **Wed 9 Dec:** mock provider; cost in the trace; golden set on Qwen with failures sorted; tool input validation, timeouts, retries, error format, fault tests.
2. **Thu 10 Dec:** context trimming; loop detection; cost cap; close the tool-description gap; golden set to 25+; average cost and latency.
3. **Fri 11 Dec, before 6 PM:** README diagram; `DECISIONS.md`; fresh-folder check; Week 2 report page; submit.

## Decisions to confirm

- **Submission folder.** Submit the main `bootcamp` folder for Week 2. It already holds the Week 2 code; large tool and dataset folders are git-ignored and are skipped by the tool.
- **Local model in the README steps.** The grader runs the README. Steps will default to the mock provider, with Claude and Qwen as documented options.
- **Answer-channel gap.** Report it as a known gap this week and leave the fix to Week 3, where it can be measured.
