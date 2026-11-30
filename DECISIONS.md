# Decisions

Dated choices and the reasons for them. Newest at the bottom.

## 2026-12-04: Problem

**Chosen:** Story Check. Given one news story, read how several outlets in different countries report it and say what is agreed, what only one source claims, and where the numbers conflict. Every statement carries a quote from the article it came from.

**Why:** the same event is reported with different figures and different details depending on the outlet. Finding out what is actually established means reading five articles. Nobody does.

**What was dropped on the way here:** an earlier project in this bootcamp (an agent that trims another agent's context) was built and tested, then set aside. Its measured gain over a plain script was too small to defend for three weeks. The one idea kept from it is the split below.

## 2026-12-04: The model proposes, code verifies

**Chosen:** the model decides what to search, what to read and what the claims are. Plain code decides everything that can be checked:

| Decision | Made by |
|---|---|
| Is this quote really in that article? | Code, exact text match |
| Are these two articles independent, or one wire report printed twice? | Code |
| Is a claim "agreed" or "single-source"? | Code, from the number of independent sources |
| Which regions was a claim cited from, and which articles were read but never quoted? | Code |
| Are differing figures a conflict, a possible update, or different measures? | Code, from scope and publish times |
| Which two articles should the reader open? | Code, the pair covering the most claims |
| Which country is an outlet from? | A fixed table |

**Why:** a model that marks its own work will pass it. The most likely failure of a tool like this is a real article cited for something it never said. A structure check (was the article read, are two outlets cited) lets that through. An exact quote match does not.

**Trade-off:** an exact match proves the words are in the article. It does not prove the claim sentence the model wrote means the same as the quote. That needs a judge and human labels, which is week 3.

## 2026-12-04: Every claim needs a word-for-word quote

**Chosen:** each piece of evidence is an article id plus a quote of 15 to 240 characters. Code normalises case, quote marks and spaces, then checks the quote is a substring of the text the model was shown. A report that fails is sent back with the exact errors, at most 3 times.

**Why 240 characters:** long enough to carry a fact, short enough that the report points to articles and does not reproduce them.

## 2026-12-04: Two outlets is not two sources

**Chosen:** articles are grouped into independent sources before anything is counted. Two articles are one source if they are from the same outlet, credit the same wire agency in the dateline, or share more than 35% of their five-word sequences.

**Why:** many outlets print the same Reuters, AP, AFP or PTI report. Counting them separately would make "agreed" mean "one agency said it".

**Where 35% came from:** two copied pairs in the saved articles overlapped 54% and 59%, and 24 separately written pairs overlapped 0 to 12%.

**This rule turned out to be too weak the same day.** See "Fix 1" below, which adds two rules and explains why the 35% reasoning did not hold.

## 2026-12-04: Only outlets that give full article text

**What happened:** before building anything, 19 outlets were tested for whether the article body can be fetched. 14 gave full text. 5 gave only a headline or two lines (Sky News, The Hill, The Times of India, The Japan Times, South China Morning Post) and were removed.

**Why it matters:** if an outlet gives only a summary, a claim missing from the summary does not mean the outlet did not report it. "Single-source" would fill up with false results.

**Chosen:** the 14 outlets in `storycheck/outlets.py`. Any article where only a summary was available is marked "summary only" in the output.

## 2026-12-04: "Not found" is not "omitted"

**Chosen:** the note about regions is written by code with fixed wording: "Reported by outlets in X; not found in the articles read from Y." The model never writes it.

**Why:** the agent reads at most 6 articles. A missing claim may only mean the search missed it. On war and politics stories, saying an outlet "omitted" something is an accusation the tool cannot support.

**Changed later the same day (fix 2):** "not found in the articles read from Y" was itself too strong. In the Kyiv run the agent read a Fox News article that reported 10 killed, quoted nothing from it, and the note said the claim was not found in North America. Code cannot know what an unquoted article says. The wording is now "Cited from outlets in X. Articles read from Y were not cited for this claim.", and every article read but never quoted is listed in the report.

## 2026-12-04: Who chose the outlets

**Rule:** widely read English-language outlets that publish a public RSS feed and whose article pages can be fetched, at least two per region where that was possible.

**Result:** Europe 4 (BBC, The Guardian, Deutsche Welle, France 24), North America 4 (NPR, Fox News, CBS, ABC), South Asia 3 (The Hindu, The Indian Express, NDTV), Asia-Pacific 2 (ABC Australia, CNA), Middle East 1 (Al Jazeera).

**Honest gaps:** no outlet from Africa or Latin America, one from the Middle East, none in a language other than English. Choosing outlets is an editorial decision and this list is a starting point, not a neutral sample.

**No political labels.** The tool never calls an outlet left, right or anything else. It reports who said what and from which country.

## 2026-12-04: Raw loop first. What was tedious

Written in `storycheck/raw_loop.py`, no framework.

- Carrying the message list by hand and appending tool results in the right shape.
- The stop logic is spread over a `for`, an `if` and a `return`.
- Handling a model reply with no tool call.
- Two limits that depend on each other: the step cap must leave room for 5 searches, 6 reads and 3 report attempts. In the earlier project a step cap set lower than the experiment cap cut runs off before they could finish. Here the cap is 18 and the reason is written beside it.

## 2026-12-04: Framework choice: LangGraph, after building one rival

**What this agent needs from a framework**

1. One agent, one loop, three tools. No team of agents.
2. A final report that code checks and can send back.
3. In week 2: a pause for human approval, and resuming after a failure.
4. It must work with the model gateway available here: OpenAI-style Chat Completions only, text only, and it refuses some standard settings.
5. Python.

**The options considered**

| Framework | Best at | Fit here | Decision |
|---|---|---|---|
| LangGraph | Loops with branches, saved state, pause and resume | Needs 1 to 3 are its core, need 3 proven by `evals/check_resume.py`. It runs on this repo's own model client, so need 4 is safe. | **Chosen. Built and run on all 14 cases.** |
| OpenAI Agents SDK | A simple agent loop with tools, guardrails and tracing | Good for needs 1, 2 and 3. Weak on need 4: it assumes OpenAI's own API. | **Built as the rival and run on 7 cases.** Rejected, see below. |
| CrewAI | Teams of agents with roles | There is one agent. Roles and a crew would be added structure with no job. | Rejected, not built: wrong shape |
| Google ADK | Agents on Google's models and cloud | Built around Gemini. Reaching this gateway needs an adapter layer. | Rejected, not built: wrong model path |
| LlamaIndex | Search over your own documents and indexes | Search here is plain keyword matching over fresh news. There is nothing to index. | Rejected, not built: solves a problem this agent does not have |
| Mastra | Agents in TypeScript | The code is Python. It would mean a rewrite. | Rejected, not built: wrong language |
| MS Agent Framework | Enterprise multi-agent orchestration | Heavy for one small loop. | Rejected, not built: too much for the job |
| Custom MCP | A standard way to expose tools to any agent | Not an agent loop. It could package the search and read tools later. | Not now. A week 2 idea. |

The six "not built" rows are judgements from documentation and prior knowledge, not from running the frameworks.

**The two that were built, with the hand-written loop, on the same 5 cases**

| | Hand-written loop | LangGraph | OpenAI Agents SDK |
|---|---|---|---|
| Cases passed | 5 of 5 | 5 of 5 | 5 of 5 |
| Avg model calls | 5.6 | 5.8 | 5.8 |
| Avg tokens in | 52,657 | 59,376 | 61,595 |
| Avg tokens out | 2,454 | 2,877 | 3,234 |
| Lines of code for the engine | 40 | 78 | 100 |

Cases: `r01`, `r04`, `r07`, `s01`, `s05`. One run each, so differences this small are noise. Seconds are left out because the first two engines were measured while sharing the gateway with another run.

Two more cases were run on the Agents SDK while checking a fix: `s04` passed and `s06` failed. In `s06` the model listed four agreed claims and left out the claim only one outlet makes. Nothing in that failure points to the SDK: the prompt and the checks are the same on all three engines, and a model that picks which claims to report can pick differently on any run. It is recorded because it happened, and because it shows the report is not required to include a lone claim. Total for the SDK: 6 of 7.

**What the OpenAI Agents SDK made easy.** No loop to write. Tools, "must call a tool" and "stop when the report is accepted" are declared, and the SDK runs the turns. Hooks gave tokens and latency per model call.

**What got in the way.**

- The gateway refused its default tool format ("strict" function calling) with HTTP 400. Each tool has to be declared non-strict.
- Its default model type uses an API the gateway does not have. The Chat Completions model has to be chosen by hand.
- It sends run traces to an outside service unless tracing is switched off. For this project that had to be off before the first run.
- After the first tool call it quietly stops requiring a tool call, to avoid loops. That default had to be turned off, or the agent could answer in prose and never submit a report.
- It is async. Running it once per test case left an HTTP client to be closed after its event loop had gone, which printed "Event loop is closed" on Windows until the client was closed by hand.
- It brought 13 direct dependencies for a loop of 40 lines.

**Why LangGraph and not the Agents SDK.**

The first version of this entry said the choice rested on week 2: the agent must stop before a claim is published, wait for a person, and continue from saved state after a crash, and that the Agents SDK "is not built around" this. That was written from reading documentation. It was then tested on both, and **it is false**. Both frameworks can do it.

| Test, each step in its own process, no model | LangGraph | OpenAI Agents SDK |
|---|---|---|
| Stop before the report is submitted, new process, approve | Accepted, 0 model calls repeated | Accepted, 0 model calls repeated |
| Reviewer says no, then yes | Agent asked again, then accepted | Not tested |
| Process killed during model call 3 of 4, new process | Continued, 2 calls not 4 | Continued, 2 calls not 4 |
| Result | 7 of 7 (`evals/check_resume.py`) | 4 of 4 (`evals/check_resume_sdk.py`) |

A scripted stand-in replaces the model in these tests (search, read, read, finish), so they test the frameworks, not the model.

So the reason cannot be "only LangGraph can do it". What the evidence does support:

1. **Fit with the model path. This is the main reason.** The model here is reached through a gateway that is not OpenAI. LangGraph does not touch the model call: the nodes use this repo's own client, and nothing had to be worked around. The Agents SDK assumes OpenAI's own API, and five of its defaults had to be switched off or replaced before the first run worked: strict tool schemas (the gateway answered HTTP 400), the Responses API (the gateway has none), tracing to an outside service, dropping "must call a tool" after the first call, and an HTTP client that outlives its event loop on Windows. Each one is listed above with what happened. Count: 0 workarounds against 5.
2. **Less code for the same result.** 78 lines against 100, with the same score, calls and tokens within noise on the same 5 cases.
3. **One mechanism for stopping and for crashes.** In LangGraph both the approval pause and the crash recovery come from the same checkpoint. In the Agents SDK the approval pause is a saved run state and the crash recovery is a session, two things to store and keep in step.
4. **The loop is drawn, not hidden.** The week 2 steps (approval, publish) are new nodes on a graph that is already in the file. In the SDK the loop is inside the library and the same steps are settings and callbacks. This is a preference, not a measurement.

**What counts against LangGraph, found in the same test.**

- With its default setting, a killed process lost its saved steps and the run started again from the top (4 model calls, not 2). Checkpoints are written in the background unless `durability="sync"` is set. The Agents SDK session survived the same kill with no setting changed.
- Neither framework saves the desk (which articles were found and read). After a restart it has to be rebuilt by replaying the saved tool calls: `restore()` in `storycheck/graph_agent.py`. Check D shows that without it the resumed report is rejected. Replaying is exact only against saved articles. Against live feeds the articles can change between the stop and the restart. That is open, see `BACKLOG.md`.
- It needed one package pinned to install on this machine.

**In one line:** the three engines tie on this week's results; LangGraph is chosen because it left the model call alone where the Agents SDK had to be corrected five times, and its pause and crash recovery are proven in this repo. It is a fit decision, not a claim that the Agents SDK cannot do the job.

**What neither framework added this week.** Nothing measurable over the hand-written loop, which is the shortest of the three.

**Note:** the LangGraph nodes call the model through this repo's own small client, not through `langchain-openai`. The gateway rejects `temperature` and `max_tokens`, and a hand-written client makes it certain they are never sent.

## 2026-12-04: Saved articles for tests

**Chosen:** `evals/snapshot.json` holds articles fetched on 2026-12-04. Real cases run against it. Synthetic cases carry invented articles from invented outlets, so the right answer is known exactly.

**Why:** live news changes by the hour, so a test on live feeds cannot be repeated. No invented text is attributed to a real outlet.

**Trade-off:** the model calls in the evals are real, so results can vary between runs. The suite has been run once per engine.

## 2026-12-04: Environment notes

- The model is Claude, reached through a local OpenAI-compatible gateway. It accepts text only and rejects `temperature`, `max_tokens` and `seed`.
- `uuid_utils` 0.20.0, a dependency of `langchain-core`, is blocked by Windows Application Control on the development machine. Pinned to 0.19.0 in `requirements.txt`.
- One bounded retry in the model client for a known gateway failure (HTTP 502 `invalid_provider_output`). A usage-limit 429 is never retried.

## 2026-12-04: Fix 1. Independence was judged by overall overlap, and that missed real copies

**Found by:** reading reports by hand after both engines scored 14 of 14. NPR and The Hindu had been counted as two sources on the Venezuela story. Both carry the same AP report, with 7 identical sentences, but each wraps it in different surrounding text, so overall five-word overlap was only 26%, under the 35% line.

**What the first threshold was based on, and why it was wrong:** two copied pairs at 54% and 59%, and 24 separately written pairs at 0 to 12%. That looked like a clean gap. It was 26 pairs chosen from three stories. Measured over all 45,788 cross-outlet pairs in the saved articles, known copies run from 15% to 93% overlap. No single overlap line separates them.

**Chosen:** count identical sentences of 60 characters or more. The distribution has a real gap: 45,765 pairs share none, 9 share one, none share two, 14 share three or more. Three or more means one source. A near-identical headline (80% of words in common) also means one source, which catches a short article and a long one built on the same agency story.

**Why this direction is safe:** a wrong merge makes the tool claim less agreement, never more.

**Scores:** before 14 of 14 (hand-written) and 14 of 14 (LangGraph). After, the same. No case, expected answer or check was relaxed. Guard checks went from 11 to 17, including five real article pairs and a line that removes the new rule and confirms NPR and The Hindu then count as two.

**Still open:** an agency story rewritten in different words is counted as independent. One shared sentence is treated as independent on purpose, because two reporters can both quote the same spokesperson.

## 2026-12-04: Fix 2. An update was reported as a conflict

**Found by:** reading the report of a run on "Kyiv drone attack death toll" by hand. Five faults, listed in README section 8.

**Decisions.**

- **Code decides whether differing figures are a conflict.** The model quotes the figures and says what each counts. Scope comparison, times and the label are code. The six rules and their order are in README section 8.
- **Scope is compared word for word.** If the agent words the same scope two ways, the figures are filed as different measures. That can hide a real conflict. It cannot invent one. The other direction, guessing that two wordings mean the same place, was rejected.
- **A possible update is not counted as a conflict anywhere**, including in the test scoring.
- **No time is ever guessed.** Feed time, page modified time and live-blog entry time are each stored only when the outlet states them. With a time missing the label is "conflict (time unknown)".
- **Rule order where two rules match.** "At least N" against a smaller figure is checked before the time rules. At first it applied even when the smaller figure was in the newer article or a time was unknown. A run at 16:38 showed why that was wrong (an older "at least 21" against a newer 8 was labelled a possible update), so it now applies only when the "at least" figure is not in the older article and both times are known. The two-hour rule is checked before newer-higher, so two reports minutes apart that differ are a conflict, not an update.
- **"Not found in region Y" was removed.** Code cannot know what an article says if nothing was quoted from it.
- **A second search before every report**, not only before "single source" and "no coverage". It costs about one more model call per run (5.5 to 6.1 on average).

**Score.** LangGraph, 14 cases: 14 of 14 before, 13 of 14 after. `s03_numbers_conflict` failed because the new scope rule and the case's expected answer disagreed (README section 8). The fault was in the test article, which gave the second figure for a wider area. The article was corrected with the project owner's approval, the expected answer was left alone, and the case passed when run again on its own. A test case was edited after it failed; that is recorded here and inside the case, with the result before and after. Guard checks: 17 of 17 before, 33 of 33 after, 40 of 40 by the end of the day. Two existing fixtures were changed to satisfy the new second-search rule, with no expected answer changed: the first guard check and the scripted model in the two resume checks now search twice.

**Not run after this fix:** the hand-written loop and the Agents SDK on the 14 cases, the careless-agent test, and the checks-off test. Their numbers elsewhere in this log are from before fix 2.

**Did not work:** telling the agent to make claims say only what the quotes say. The judge flagged 3 of 4 claims afterwards, against 3 of 3 before.

## 2026-12-04: Fix 3. The judge may send a report back once. Built, measured, then switched off

**Status: off by default.** Decided before submission: the judge goes back to warning only. The send-back had one run behind it, it made the judge a gate while the README and the report footer still said it only warns, and every earlier result was measured without it. It stays in the repo behind `--judge-gate`, with its guard checks, as week 2 work. What follows records what was built and measured.

**Why:** the instruction in fix 2 changed nothing measurable, and the judge had been right about all three Kyiv claims when they were read by hand.

**Chosen:** a report that has passed every code check is shown to the judge. If the judge says a claim goes further than its quotes, the report is returned to the agent once with the judge's reasons. The next report is accepted whatever the judge thinks, and the judge's remaining doubts are printed as warnings.

**This changes an earlier decision.** The judge entry below says a model must not be able to block anything. It still cannot block: it can cost the agent one more attempt, and no more. The limits are in code and each has a guard check: one send-back per run; it does not count against the three rejections code allows; code checks run first, so the judge is never asked about a report code would reject; if the judge cannot be reached the report is accepted and says the judge did not run; a send-back survives a restart as used.

**Measured:** on the Kyiv story, claims flagged in the accepted report fell from 3 of 4 to 1 of 4. Model calls rose from 8 to 11 and tokens in from 104,336 to 158,132. One story, one run each. The judge itself: 18 of 18 on pairs confirmed by the project owner before it was run, 6 of them added today from the Kyiv run.

**Not measured:** the send-back on the 14 cases, and whether a wrong flag from the judge makes a correct claim worse. With one send-back and no power to block, the worst case is a claim cut back further than it needed to be.

## 2026-12-04: Week 1 reflection

**What the hand-written loop taught.** The loop is 40 lines and none of it is hard. The work is in the details around it: keeping the message list in the shape the endpoint wants, handling a reply with no tool call, and making the limits agree with each other (5 searches, 6 reads, 3 report attempts and a step cap of 18 that has to leave room for all of them). What was tedious was appending tool results by hand and having the stop condition in three places.

**What LangGraph added, with the evidence.**

| | Hand-written loop | LangGraph |
|---|---|---|
| Cases passed | 14 of 14 | 14 of 14 |
| Avg model calls | 5.4 | 5.5 |
| Avg tokens in | 49,380 | 53,124 |
| Avg seconds | 46.3 | 50.0 |
| Lines of code | 40 | 78 |

This week it added nothing measurable and cost twice the code, a dependency that would not install on this machine until one package was pinned, and a second step limit of its own that has to be kept above the first. The same was true of the OpenAI Agents SDK, at 100 lines. What it gave is structure: the stop decision is one function, and state is declared once. The first reason given for choosing it was week 2, where a pause for human approval and resuming after a failure are built in. That was a bet. It was then tested: the pause and the crash recovery work (7 of 7), and they also work on the Agents SDK (4 of 4), so they do not separate the two. The reason that stands is fit with the model gateway: nothing to work around, against five things on the Agents SDK. See the framework entry above.

**A second framework was built late in the day.** The OpenAI Agents SDK, on 7 cases, after the first version of this log admitted that only LangGraph had been built. It scored the same and took the most code of the three. The full comparison of eight options is in the framework entry above.

**The wire-copy threshold.** The first version rested on 54% and 59% against 0 to 12%. Those numbers were real and the conclusion from them was wrong, because the sample was 26 pairs. See fix 1 above.

**The five dropped outlets.** Sky News, The Hill, The Times of India, The Japan Times and the South China Morning Post gave only a headline or two lines when their pages were fetched. With summary-only text, a claim missing from the summary would be read as the outlet not reporting it. They were removed before the agent was written.

**What surprised me.**

- A perfect score was the least informative result of the day. The useful findings came from reading outputs.
- The model rarely needed the checks on these cases. With them switched off it still scored 14 of 14. With them on, they changed one outcome in 28 runs (two copies of one text reported as agreeing) and never rejected a quote. The test set is too easy to show what the checks are worth.
- The one failure that matters, a claim backed by a quote that says the opposite, passes every rule written so far.
- Shared agency text is common: 16 pairs in one day's articles from 14 outlets.

**For week 2.** A judge for claim against quote, harder cases that make the checks fire, approval before a claim is published as unconfirmed, and trimming the context that grows with every article read.

## 2026-12-04: A careless agent, to measure the checks

**What happened:** with the code checks switched off the agent still scored 14 of 14. That says the cases are too easy to show whether the checks matter.

**Chosen:** a second prompt (`SLOPPY_SYSTEM`) that tells the model to paraphrase inside quotes, search once and call any two outlets agreement. Run on 5 cases, with and without the checks. 5 and not 14, to limit subscription use before the demo.

**Result:** checks off 0 of 5. Checks on 4 of 5. The one failure with checks on ended as "failed verification": three different rules each rejected the report once and the limit of 3 attempts ran out.

**Not changed:** the limit of 3 attempts. Raising it would probably turn that case into a pass, and that would be tuning the agent to a test on the day of submission. It is noted as a question for week 2: should a rejection for a different rule count against the same limit?

**Small fix on the way:** a run stopped by the checks did not record how many times it had been sent back. It does now.

## 2026-12-04: A judge for claim against quote, warning only

**Why now and not week 2:** the gap was found in a real output today, and it is the main correctness risk. A first version makes the gap visible in every report. It was planned as week 2 work and brought forward by decision of the project owner.

**Chosen:** one extra model call after a report is accepted. It sees only claims and quotes, not the articles, and returns supported or not supported per claim with a one-line reason. It adds a warning line and cannot reject or alter a report. The evals run without it, so eval scores still measure the agent and the code checks alone.

**Why warning only:** the judge is a model. It breaks the rule this project is built on, that code verifies. Until it is measured on enough human-labelled real output, it should not be able to block anything.

**Measured:** 12 of 12 on `evals/judge_cases.json` (7 of 7 unsupported claims caught, 0 of 5 false alarms). Later the same day, with 6 pairs added from the Kyiv run: 18 of 18 (10 of 10 and 0 of 8). The expected answers were confirmed by a human before the judge was run, and `check_judge.py` refuses to run without that flag. One correction came from that review: in pair 7 the place differs as well as the speaker.

**What 12 of 12 does not mean:** 11 of the pairs were written by the same person who built the judge and are clear-cut. Week 3 needs pairs taken from real agent output and labelled by someone else.

## Known gaps (planned, not built)

- **A quote can be real and the claim still wrong.** Code checks the words exist in the article. The judge warns when a claim goes further than its quotes, but it is a model, it only warns, and it has been measured on 12 easy pairs.
- **Search is keyword matching** over titles and summaries. A story described in different words is missed. Missing it shows up as "not found", which is why that wording is used.
- **Article text is extracted crudely** and sometimes includes menu or caption text, which uses up part of the 3,500 characters the model is shown.
- **RSS feeds hold only the last few days.** Older stories cannot be checked.
- **Agreement is not truth.** Two independent outlets can both be wrong.
- **No human approval step yet.** Week 2.
- **No measurement of run-to-run variation.** Week 3.

## 2026-12-04: The report is laid out as five questions

**Why:** a reviewer read the report as a summary with quotes. The agreed claims came first and the gaps were scattered in notes and footers, so the part that a summary cannot give was the hardest to find.

**Chosen:** the same findings, ordered as five questions: what outlets agree on, what is disputed, how independent the evidence is, what is missing, what cannot be verified. Two lists were added to the report, both worked out by code from what the search returned and what was read: outlets the search found that were never read, and regions with nothing found.

**What did not change:** no check, no rule, no case and no expected answer. The model does the same work. This is a change to what is printed and two new lists.

**Wording kept deliberately narrow:** section 4 says what the agent did not look at, never that an outlet did not report something. No outlet is given a political or reliability label.

**Measured:** guard checks 41 of 41 (one added for the two lists), resume checks 7 of 7 and 4 of 4. Checked by replaying a saved run through the new code with no model call. The 14 cases were not re-run after this change; it does not touch what they score.
