# Friday plan: ship (Dec 11)

Branch: `week2-harness`. Working file, untracked, do not commit.

Goal: a reviewer who opens the README sees what the harness is, where each guard sits, what it costs per run, and what is not proven. Then freeze with `bootcamp-submit` by 6 PM IST.

## Audit: what exists, what is missing (probed)

| Plan item | Exists | Gap |
|---|---|---|
| Harness diagram in README: loop, tools, state, where each guard sits | README "Architecture" section is the Week 1 flow: 4 tools, "max 20 steps", no guards, no state. `docs/architecture.html` and `docs/dataflow.html` are Monday's Week 1 diagrams. | **F1** README is stale on facts: five tools, 25-step cap, `$0.50` cap, policy, pending actions, memory, untrusted tags, compaction, loop stop, 25 golden cases. Lines 28, 77, 104, 127, 169, 205, 219, 267, 277 say 13 cases, 20 steps, four tools or "not wired to an approval step". |
| Average cost and latency per run across the set | Numbers are in DECISIONS "Evidence for Thursday" (Pydantic AI $0.0051, 15.6 s, 3.4 steps; raw $0.0068 to $0.0070, 16.7 to 17.6 s, 4.1 to 4.2 steps) | **F2** Not in the README. Needs a short table with the run count and model, and the caveat (one small model, dev set). |
| DECISIONS: the week's main choices | Single Week 2 table (30 dated rows) plus four evidence sections. Heading still says "Decisions: Week 1" at the top of the file only for Week 1. | **F3** No short "main choices" summary a reader can take in one minute; 30 rows is the log, not the summary. Step cap row (Mon) says "keep 20, revisit Friday"; Thursday changed it to 25, so the Monday row needs a pointer. |
| Memory-poisoning note | Wednesday plan promised it for Thursday; it is not written anywhere user-facing | **F4** README "Known limits" must say: memory holds IPs from the model's own reports, a manipulated report could plant a "seen before" label, no action reads memory. |
| WAF-rule confidence floor | Open since Thursday: floor 0.8 refused two reasonable low-confidence WAF rules; prompt states it for IP blocks only | **F5** Decision needed. |
| `bootcamp-submit` | Binary in repo root, gitignored. `--help` prints nothing. Plan says run `bootcamp-submit check` first. | **F6** Never run this week. Run `check` before the final commit, fix anything red. |
| Write-up form and presentation template | Not in the repo | **F7** Yours to submit; I can draft the content from DECISIONS and the evidence tables. |

## Design calls (change any before I start)

1. **README diagram is ASCII in the README itself, plus the Archify HTML in `docs/`.** ASCII renders on GitHub and in the terminal; it matches the existing README style. I redo `docs/architecture.html` and `docs/dataflow.html` with the Week 2 parts only if you want them (they are Week 1 and committed). Default: update the ASCII diagram and the two HTML files get one fresh run each, since they are already in the repo and now wrong.
2. **The diagram shows the order of the guards on one investigation:** window, store (read-only, 10 s timeout) -> loop with budget check before every model call (25 steps, $0.50, 1M tokens, loop stop, compaction at 60%) -> tools (strict args, 12,000-char cap, `<untrusted_log_data>` wrap) -> validated report (evidence IDs) -> policy in code -> pending actions (human) -> memory label. A line states that approval only records a decision and nothing is applied.
3. **WAF-floor decision (my recommendation): apply the 0.8 floor to IP blocks only.** A WAF rule on a path pattern has a different cost than blocking a source, and the policy already caps TTL and checks the target for both. Cost: a low-confidence WAF rule reaches the human. This needs a code change in `policy.py`, a test, and a re-run of cases 05 and 19 on the raw loop (where the refusals showed up). The alternative, stating the floor in the prompt for both, keeps the code and changes model behaviour, which I would then have to re-measure on the whole set. Say which.
4. **Cost table is quoted from the Thursday runs, not re-run.** Same code since; no new real-model run unless the WAF change touches behaviour (then cases 05 and 19 only, serial, both engines).
5. **DECISIONS gets a "Week 2 in brief" block at the top of the Week 2 section:** about 8 lines (validation and read-only store, bounded context, deterministic compaction, loop stop, budget, policy in code, untrusted framing as risk reduction only, approval records only). The 30-row table stays as the log.

## Build order

1. README facts fixed (F1) and "Known limits" rewritten (F4), including what was not verified: no held-out set, one small model, cost cap, loop stop and compaction never fired in a real run, `--approve` not tried on a terminal.
2. README harness diagram (design call 2) and the cost and latency table (F2).
3. WAF floor (F5), tests first, if you pick blocks-only.
4. DECISIONS: Week 2 in brief (F3), Friday rows, pointer from the Monday step-cap row.
5. Refresh the two HTML diagrams.
6. `pytest -q`, `ruff check --select E9,F,B --ignore B008 agent evals tests`; local review of the full week diff against `master` before submit (project rule).
7. Commit on `week2-harness`. Ask before pushing.
8. `./bootcamp-submit check`, fix red, then `./bootcamp-submit` before 6 PM IST. Submitting is outward-facing: I will show you the check output and ask first.

## Definition of done

Tests and lint clean; README has no stale count; the diagram names every guard that exists and none that does not; the cost table has its caveat; DECISIONS has the brief block; `bootcamp-submit check` green; submit done by you or on your say-so.

## Risks

- **Overclaiming.** Guards that never fired in a real run (cost cap, loop stop, compaction) are described as tested synthetically, not as proven. Untrusted tags are described as risk reduction; the real guarantee is that no tool acts.
- **The WAF change moves behaviour.** Hence the re-run of two cases rather than none.
- **Time.** Items 1 to 5 are about half a day; submit window is the buffer.

## Not in scope

`sherlog watch` stretch (deferred), raw-loop cost gap, held-out set (Week 3), your top 3 issues from the score review (still not supplied).
