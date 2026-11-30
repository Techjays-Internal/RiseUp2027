# Backlog

Written down only. Nothing here is built.

## Week 2

- **Original-source check.** When a story rests on a public statement (a UN body, a government), fetch the original and mark each outlet as: quoted accurately, number changed, or not in the original.
- **Claim goes further than its quote.** A first, warning-only judge exists (12 of 12 on easy pairs). Still to do: label 15 to 20 claim and quote pairs taken from real agent output, by someone other than the author, and measure the judge on those. Only then decide whether it may reject a report.
- **Should rejections for different rules share one limit of 3?** A careless agent ran out of attempts while converging.
- **Retries and timeouts on feeds.** A feed that fails once is retried; a slow outlet does not hold up the run.
- **Step and cost caps per run.** A token budget as well as the step cap.
- **Prompt-injection test through article text.** More than the one planted case that exists now.
- **Confirmation before any publish or send action.** A human approves before a claim goes out marked "unconfirmed". This needs a real publish step first.
- **Grow the tests to 25 or more.**

## Still open from week 1

- Cleaner article text: strip menus, captions, "read more" and cookie notices before storing.
- Search misses: a case where outlets word the same story differently.
- Derive the step cap from the search, read and attempt caps so they cannot drift apart.
- Outlets from Africa and Latin America, and outlets in languages other than English.

## Found by the resume check (2026-12-04)

- The approval pause exists as a switch on the LangGraph engine and is proven by `evals/check_resume.py`. It is not wired into `run.py`. Week 2: a real approval step and a real publish step.
- Rebuilding the desk after a restart replays the saved tool calls. That is exact against saved articles only. For live runs, save the articles that were found and read alongside the checkpoint.
- Normal runs do not use a checkpoint saver yet. When they do, use `durability="sync"`: with the default, a killed process lost its saved steps.
- The reviewer-says-no path is tested on LangGraph only.

## Open after fix 2 (2026-12-04)

- **Run all 14 cases once after fix 2 and the `s03` correction**, on all three engines. Today: 13 of 14 on LangGraph with the original `s03` article, and `s03` alone passing with the corrected one.
- **Judge as a gate (week 2).** Built and switched off: `--judge-gate` sends a report back once when the judge flags a claim (3 of 4 flagged down to 1 of 4 on the Kyiv story, for about half as many tokens again). Before it becomes the default: run it on the 14 cases, measure wrong flags on real output labelled by someone else, and decide whether a model may hold up a report at all. Also consider a code rule that names and days in a claim must appear in a quote.
- **A figure filed as a claim is not compared.** Fox News's "at least 10" was reported as a separate claim beside the 8 and 10 it belongs with. Code should find figures in claims that match a comparison's place and period.
- **Scope wording.** Two wordings of one scope are filed as different measures. A fixed list of places and periods per story would let code compare them properly.
- **Live-blog entry times** are tested on a hand-made page only.
- **Re-run after fix 2:** the hand-written loop, the Agents SDK, the careless-agent test and the checks-off test.
- **A scope is not checked against its quote.** The agent labelled a figure for "a series" of strikes as "Wednesday". Code should at least require the period words to appear in the quote or its sentence.
- **Grouping varies between runs** on the same articles, because scopes are free text. See the fixed-list idea above.
