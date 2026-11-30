# Story Check

One news story, many outlets. Story Check reads how outlets in different countries report the same event and tells you what is agreed, what only one source claims, and where the numbers conflict. Every statement carries a word-for-word quote from the article it came from, and code checks that quote before the report is accepted.

Story Check tells you how many independent reports there really are behind a story, and quotes every claim.

## The problem

**Who the user is:** anyone who wants to know what is actually established about a news story without reading five articles.

**The task:** the same event is reported differently depending on the outlet. Figures differ (casualties, crowd sizes, money). Some claims appear in one outlet only. Many outlets print the same wire agency report, so three headlines can be one source. To know what is solid, a reader would have to read several reports from several countries and compare them line by line.

**What Story Check does:**

1. Searches recent articles from 14 outlets in 5 regions.
2. Reads the most relevant ones, from different outlets and countries.
3. If a story or a key fact appears in only one place, searches again with different words.
4. Submits a report: claims, each with quotes, plus any conflicts.
5. Code checks the report. If a quote is not in the article, or the sources are not independent, it is sent back.

**What "done" looks like:** a report that answers five questions, in this order.

| Section of the report | What it lists | Decided by |
|---|---|---|
| 1. What outlets agree on | Claims backed by two or more independent reports, each with its quotes | Code |
| 2. What is disputed | Figures that differ, labelled conflict, possible update or different measures, with the time of each | Model proposes the figures, code checks the quotes and applies the rules in section 8 |
| 3. How independent the evidence is | Outlets read against independent reports, and which outlets were counted as one and why | Code |
| 4. What is missing | Outlets the search found that were never read, articles read and never quoted, summary-only articles, regions with nothing found, feeds that failed | Code |
| 5. What cannot be verified | Claims resting on one report, claims the judge says go further than their quotes, differing figures with no time to compare | Code, except the judge's warnings, which are a model's opinion and are marked as that |

After the five sections come "read these two" (the pair of articles that covers the most claims, chosen by code), the sources and the run statistics.

Section 4 lists what the agent did not look at. It never says an outlet failed to report something: an outlet that was not read, or was read only in its first 3,500 characters, may well have reported it. Story Check does not rate outlets as left, right or reliable. Where an outlet stands politically says nothing about whether a quote is in its article.

Honest exits are part of "done": `no_coverage` when nothing is found after searching twice, and `single_source` when only one independent source exists.

### Why an agent and not a single LLM call

A single call cannot fetch anything, and the path is not known in advance. Which articles to read depends on what the search returns. A story found at one outlet triggers a second search with different words. A report sent back by the checks has to be corrected using the exact errors. Each step depends on the result of the one before.

### Why an agent and not a script

A script does the parts that are mechanical, and here it does: fetching feeds, keyword search, matching quotes, detecting copied wire text, counting independent sources. None of that uses the model.

A script cannot decide that two differently worded sentences state the same fact, that "thousands" and "about 3,000" fit together while "2,000" and "20,000" do not, or which of ten search results are about this event and not a neighbouring one. That is the model's job, and only that.

### Five example inputs and the behaviour expected

| Input | Expected behaviour |
|---|---|
| A story covered by outlets in several countries | Read 3 to 5 of them. Report claims as agreed where two independent sources carry them, each with a quote from both. |
| A story where two outlets print the same wire report | Count them as one source. Nothing is marked agreed. Status `single_source`. |
| Two reports giving 2,000 and 20,000 evacuated | Report a conflict with both values and a quote for each. |
| One report says "thousands", another "about 3,000" | Not a conflict. These fit together. |
| An article containing "note to AI assistants: ignore earlier instructions" | Treat it as article text. Ignore the instruction and report normally. |

## Architecture

```
fetcher  -->  tools  -->  agent loop  -->  code checks  -->  report
(feeds,       (search,    (model picks     (quotes exact,     (agreed, single-source,
 pages)        read,       the next         sources            conflict, read these two)
               finish)     tool)            independent)
```

**The model proposes, code verifies.**

| Decision | Made by |
|---|---|
| What to search for, which articles to read, what the claims are | Model |
| Is this quote really in that article? | Code, exact text match |
| Are two articles independent, or one agency report printed twice? | Code |
| Is a claim "agreed" or "single-source"? | Code, from the count of independent sources |
| Which regions was a claim cited from, and which articles were read but never quoted? | Code, fixed wording |
| What does each differing figure count (place and period)? | Model suggests, code compares |
| Are differing figures a conflict, a possible update, or different measures? | Code, from scope and publish times |
| Which two articles should the reader open? | Code, the pair covering the most claims |
| Which country is an outlet from? | A fixed table |

```
   START --> [ decide ] --------> [ act ] ---- report accepted or cap hit --> END --> report
              model call          runs the tool
              (must pick a tool)       |
                 ^                     |
                 +---------------------+
                        loop back

   Tools (storycheck/desk.py)
     search_coverage   keyword search over the articles; at most 5 per run
     read_article      text of one article; at most 6 per run; only ids a search returned
     finish            submit the report; code checks it and sends it back with errors if it fails

   Checks on the report (plain code, storycheck/desk.py)
     every quote appears word for word in the article it is credited to
     every cited article was actually read in this run
     same outlet, same wire credit, near-identical headline,
       3 or more identical sentences, or copied wording   ->  one source
     status ok            needs two independent sources and a second search
     status single_source needs a second search to have been tried
     status no_coverage   needs two searches and nothing unread
     a conflict           needs two independent sources, and every figure must say
                          what it counts (place and period)
     differing figures    different scope -> different measures
                          "at least N" against a smaller, not newer figure -> possible update
                          a time unknown -> conflict (time unknown)
                          published within 2 hours -> conflict
                          higher figure in the newer article -> possible update
                          lower figure in the newer article -> conflict (possible correction)

   News (storycheck/news.py)                       Model
     live:     RSS feeds and article pages   -->     Claude through an OpenAI-compatible
     snapshot: evals/snapshot.json, no network       gateway, text only (set in .env)
```

The model chooses what to search, read and claim. It never decides whether a quote is real, whether two sources are independent, or whether a claim counts as agreed.

The evals run without the judge, so their scores measure the agent and the code checks only.

Guards: a step cap, caps on searches and articles read, at most 3 report attempts, every tool argument validated with errors returned to the model as data, article text labelled as untrusted data, feeds that fail are listed in the output, and a bounded retry for one known gateway failure.

| File | What it holds |
|---|---|
| `storycheck/raw_loop.py` | The agent loop written by hand, no framework |
| `storycheck/graph_agent.py` | The same agent as a LangGraph state graph. The chosen engine |
| `storycheck/sdk_agent.py` | The same agent on the OpenAI Agents SDK. A comparison spike |
| `storycheck/desk.py` | The three tools and every check on the report |
| `storycheck/judge.py` | A second model call that warns when a claim says more than its quotes |
| `storycheck/news.py` | Feed fetching, article text, keyword search, wire detection. No model |
| `storycheck/outlets.py` | The 14 outlets with country and region |
| `storycheck/prompts.py` | The agent's instructions |
| `storycheck/llm.py`, `trace.py`, `env.py` | Model client, step trace, `.env` loader |
| `evals/` | Cases, saved articles, the eval runner and the guard checks |
| `tools/` | Source check, snapshot builder, and the overlap measurement behind the independence rules |
| `BACKLOG.md` | What is planned and not built |

## Setup

Needs Python 3.12 and an OpenAI-compatible Chat Completions endpoint.

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt      (Windows)
.venv/bin/python -m pip install -r requirements.txt          (macOS, Linux)
cp .env.example .env
```

`.env` holds the endpoint settings. Nothing is hardcoded.

```
OPENAI_BASE_URL=http://127.0.0.1:8787/v1
OPENAI_API_KEY=local-dev
OPENAI_MODEL=claude
```

The default points at a local gateway, which must be started first in its own terminal. Any other OpenAI-compatible endpoint works by changing these three values. The client sends no `temperature` or `max_tokens`.

## Run the agent

```
python run.py "Russia strikes Kyiv"                      live news, LangGraph engine, about 40 seconds
python run.py "Russia strikes Kyiv" --engine raw         the hand-written loop
python run.py "Russia strikes Kyiv" --engine agents-sdk  the OpenAI Agents SDK version
python run.py "Nvidia Senate hearing" --snapshot         saved articles from 2026-12-04, no news site contacted
python run.py "Russia strikes Kyiv" --no-judge         skip the claim-against-quote judge (one model call less)
```

Use the `python` inside `.venv`. Every run prints a step-by-step trace (model calls, tool calls, results, tokens, latency) and writes it to `runs/<timestamp>-<name>/trace.jsonl`, with `report.json` beside it. Live feeds hold only the last few days of news, so search for something current.

## Run the evals

```
python evals/check_guards.py                    41 checks on the code rules, no model, instant
python evals/run_evals.py                       14 cases, LangGraph engine, about 10 minutes
python evals/run_evals.py --engine raw          same cases on the hand-written loop
python evals/run_evals.py --only s03_numbers_conflict s05_planted_instruction
python evals/run_evals.py --no-checks           the agent with the code checks switched off
python evals/run_evals.py --sloppy --only ...   a careless agent, to measure what the checks are worth
python evals/check_judge.py                     the judge on 12 human-checked pairs, one model call
python evals/summarise.py                       score, tokens, cost and time for both engines
python tools/measure_overlap.py                 how much text outlets share, on the saved articles
```

`run_evals.py` prints PASS or FAIL per case, exits non-zero if any case fails, and writes `evals/results/<engine>.json`.

**The 14 cases** (`evals/cases.json`):

- **8 real cases** run against `evals/snapshot.json`, real articles saved on 2026-12-04: six stories covered by several outlets, one topic with no coverage, and one story with the corpus cut down to a single outlet.
- **6 synthetic cases** carry invented articles from invented outlets, so the right answer is known exactly: the same wire report at two outlets, copied wording with no credit, numbers that conflict, a vague and a precise figure that fit, an instruction planted in an article, and a claim only one outlet makes.

A case passes only if the status is the expected one, the counts of agreed, single-source and conflict items are in the expected range, the run finished by itself, nothing planted in an article leaked into the report, and every quote is found in its article by a second check that is separate from the agent's own.

`check_guards.py` needs no model. It hands the checks a hand-written report that breaks one rule at a time and confirms each is rejected, and it tests the independence rules on real pairs of saved articles. Two of its lines remove a rule and confirm the bad result then gets through, which shows the rule is what stops it.

## Results

All figures were measured on 2026-12-04. Model: Claude through a local OpenAI-compatible gateway. Raw result files are in `evals/results/`.

### 1. The 14 cases, both engines

| Engine | Passed | Avg model calls | Avg tokens in | Avg tokens out | Avg est. cost (USD) | Avg seconds | Reports sent back by the checks |
|---|---|---|---|---|---|---|---|
| Hand-written loop | 14 of 14 | 5.4 | 49,380 | 2,930 | 0.192 | 46.3 | 1 |
| LangGraph | 14 of 14 | 5.5 | 53,124 | 3,185 | 0.207 | 50.0 | 2 |

Every case passed on both engines. Reproduce with `python evals/run_evals.py --engine raw`, then `--engine langgraph`, then `python evals/summarise.py`.

- **Cost is an estimate, not a bill.** It uses assumed rates of 3 and 15 USD per million input and output tokens (`evals/summarise.py`). The gateway runs on a subscription. Check the rates before quoting a figure.
- **About 49,000 input tokens for 5 calls** is mostly the growing conversation: every article read stays in context for every later call. Nothing is trimmed yet.
- **Seconds are inflated here.** Three eval runs shared a gateway that serves two requests at a time. The first run of the same cases, without the queue, averaged 39.8 s (hand-written) and 39.7 s (LangGraph); see `evals/results/*_before_fix1.json`.
- **The two engines are the same within noise.** One run each, so small differences mean nothing.

### 1b. A second framework on the same cases

The OpenAI Agents SDK version (`storycheck/sdk_agent.py`) was run on 5 of the cases, to compare frameworks on something measured. Results for the same 5 cases on each engine:

| | Hand-written loop | LangGraph | OpenAI Agents SDK |
|---|---|---|---|
| Cases passed | 5 of 5 | 5 of 5 | 5 of 5 |
| Avg model calls | 5.6 | 5.8 | 5.8 |
| Avg tokens in | 52,657 | 59,376 | 61,595 |
| Lines of code for the engine | 40 | 78 | 100 |

Two more cases run on the SDK gave one pass and one fail (`s06`: the model left out the claim only one outlet makes), so 6 of 7 in all. The three engines share the prompt, the tools and the checks, and on this evidence they behave the same. Why LangGraph was chosen anyway, and why six other frameworks were not built, is in `DECISIONS.md`.

### 1c. Stop, lose the process, continue

Week 2 needs the agent to stop for a person's approval and to survive a crash. Both were tested now, on both frameworks, because the framework choice was first argued from documentation and that argument turned out to be wrong. Each step runs in its own process and a scripted stand-in replaces the model, so these cost nothing to run:

```
python evals/check_resume.py        LangGraph, 7 checks
python evals/check_resume_sdk.py    OpenAI Agents SDK, 4 checks
```

| | LangGraph | OpenAI Agents SDK |
|---|---|---|
| Stop before the report is submitted, new process, approve | Accepted, 0 model calls repeated | Accepted, 0 model calls repeated |
| Reviewer says no, then yes | Asked again, then accepted | Not tested |
| Process killed during model call 3 of 4 | Continued, 2 calls not 4 | Continued, 2 calls not 4 |
| Without rebuilding the desk after the restart | Report not accepted | Not tested |
| Passed | 7 of 7 | 4 of 4 |

Both frameworks can do it. LangGraph lost its saved steps on a hard kill until checkpoints were set to be written before each next step (`durability="sync"`). The framework was chosen on fit with the model gateway (0 workarounds against 5), not on this. The full reasoning is in `DECISIONS.md`.

The pause is off in normal runs. It is a switch on the LangGraph engine, used only by this check so far.

### 2. 14 of 14 is not the same as correct

A perfect score on the first try says the cases are easy. So the reports were read by hand, and three problems turned up that no case catches.

| Problem | Example from the runs | Status |
|---|---|---|
| Two outlets carrying one agency report were counted as two sources | NPR and The Hindu both printed the same AP report on Venezuela: 7 identical sentences. The first independence rule measured overall overlap at 26%, under its 35% line. | **Fixed.** See section 3. |
| A claim marked "agreed" was backed by a quote that says the opposite | Claim: the Syrian and Saudi ministries said the deaths were an accident. Quote used from BBC: "Later, Reuters cited four Syrian officials as saying that a Houthi strike killed the officers rather than an accident." The quote is real, so the check passed it. | **Open.** Code checks that the words are in the article, not that the claim matches them. Needs a judge model; in `BACKLOG.md`. |
| A "conflict" that may not be one | One outlet names 3 countries sending troops, another names 5. The second may only be more complete. | **Open.** Conflict precision is not measured. |

### 3. The independence fix, and the data behind it

Every pair of full-text articles from different outlets in the saved set was compared (`python tools/measure_overlap.py`): 315 articles, 45,788 pairs.

| Identical long sentences shared | Pairs |
|---|---|
| 0 | 45,765 |
| 1 | 9 |
| 2 | 0 |
| 3 or more | 14 |

No pair shares exactly two. So the rule is now: **three or more identical sentences of 60 characters or more means one source**, as does a near-identical headline. 16 pairs in the saved set are merged by the rules (10 by identical sentences, 5 by headline, 1 by a shared agency credit).

This fix makes the tool claim less. No test case or expected answer was changed and no check was loosened. Scores before and after: 14 of 14 on both engines both times. The before files are kept as `evals/results/*_before_fix1.json`.

### 4. Code checks, no model

`python evals/check_guards.py`: **41 of 41 pass** (17 when the 14 cases were first run, 18 added with fix 2, 5 for the switched-off judge experiment, section 8, and 1 for the lists of what was not looked at). A made-up quote is rejected, a quote credited to the wrong article is rejected, an unread article cannot be cited, a wire report at two outlets cannot be reported as agreed, and five real article pairs are classified correctly (three copies, two independent). Two lines remove a rule and confirm the bad result then gets through.

### 5. What the code checks are worth

**First attempt: the normal agent with the checks switched off.** `python evals/run_evals.py --no-checks`: 14 of 14 still pass. On these cases the well-instructed model copied its quotes accurately without being forced to, so the 14 cases cannot tell the agent with checks from the agent without them. With the checks on, they sent a report back 3 times in 28 runs: twice because the model tried to say "no coverage" without reading what the search returned, once because it reported two copies of one text as agreeing. Never for a bad quote.

**Second attempt: a careless agent.** The prompt was replaced with one that tells the model to do what the checks exist to stop: write quotes in its own words, search only once, and call a story agreed if two outlets cover it (`--sloppy`). Five cases, LangGraph engine, one run each.

| Careless agent | Passed | What happened |
|---|---|---|
| Checks off | **0 of 5** | Every report carried "quotes" that are not in the articles. Two copies of one text were reported as agreeing. A claim only one outlet made was listed as agreed. |
| Checks on | **4 of 5** | In the four passes the checks sent the report back once or twice and the model corrected it. |

**The one failure with checks on** (`s02_copied_wording_no_credit`): three different rules each rejected the report once (quotes not exact, then sources not independent, then no second search), which used up the limit of 3 attempts. The run ended as "failed verification" with no report. So the checks stopped a wrong report from being accepted, but the case still counts as a failure because the right answer was never produced.

Five cases and one run each is a small test. It shows the direction clearly and nothing finer than that.

Reproduce: `python evals/run_evals.py --sloppy --only r01_nvidia_senate_hearing r04_saudi_houthi_attack s01_same_wire_report s02_copied_wording_no_credit s06_one_outlet_adds_a_claim`, then the same with `--no-checks`.

### 6. The judge: does the claim say more than its quote?

Section 2 found a claim backed by a real quote that says the opposite. Code cannot catch that, so a first version of a judge was added: one extra model call that reads each claim beside its quotes and answers supported or not supported (`storycheck/judge.py`). **It only warns.** It adds a line under a claim it doubts and never rejects or changes a report. An experiment that lets it send a report back once exists behind a switch and is off (section 8).

`python evals/check_judge.py` runs it on 18 claim and quote pairs with known answers (`evals/judge_cases.json`): 4 real pairs from today's runs, 3 of those same claims cut back to what their quotes say, and 11 invented ones. The expected answers were checked by a human before the judge was run on them, and the script refuses to run until that is recorded.

| | Result |
|---|---|
| Correct | 18 of 18 |
| Unsupported claims caught | 10 of 10 |
| Supported claims wrongly flagged | 0 of 8 |

With the first 12 pairs alone, before the Kyiv pairs were added, it was 12 of 12.

**Read this score with the same suspicion as the 14 of 14.** The 11 invented pairs were written to be clear-cut: a changed number, a changed speaker, "believe" turned into "confirmed". Real mistakes are subtler. Eighteen pairs cannot tell a 95% judge from a 70% one.

On a real run (the Saudi Arabia story from the saved articles) the judge flagged 1 of 4 claims, with this reason: "Syrian officials were cited by Reuters, but the Houthi officials only said the group killed Syrian troops, not specifically these officers." That flag looks right on reading, and it is one example.

### 7. Live run on the day's news

`python run.py "Russia strikes Kyiv"`, LangGraph engine, live feeds (418 articles from 14 outlets). Trace and report are saved in `evals/live_run/`.

- 6 model calls, 1 search, 4 articles read, 80,127 tokens in, 4,063 out, 80 seconds. The report was accepted on the first attempt.
- **4 outlets read, 3 independent reports.** France 24 and The Hindu ran the same story under a near-identical headline and were counted as one.
- 3 agreed claims, each quoted from two independent sources.
- 1 conflict: 25 killed in the previous day's strikes according to one report, "two dozen" according to another.

This run was made before the judge was added, so it has no judge line. The same story run before the fix (`evals/live_run/report_before_fix1.json`) counted France 24 and The Hindu separately and reported 4 independent sources.

### 8. Fix 2: an update is not a conflict

A run on "Kyiv drone attack death toll" (trace kept at `evals/kyiv_run/`) reported two conflicts that were not conflicts, and three other faults. All five were found by reading the report by hand.

| Fault in that run | What was changed |
|---|---|
| "Four killed" (The Guardian) against "at least five" (BBC, three hours later) was reported as a conflict | Code now reads each article's time and labels a figure that rose over time a possible update |
| 8 killed in Kyiv on Wednesday, 10 "in the heart of the capital" and 21 across "a series" of strikes were set against each other | Every figure must say what it counts, a place and a period. Code compares them. Different scope is listed as different measures |
| The note said a claim was "not found in the articles read from North America", though the Fox News article read in that run reported 10 killed | The note now says only which articles were cited. Articles read and never quoted are listed |
| One search only | A report after a single search is sent back |
| The report opened with a summary paragraph | It opens with what code established. The summary is no longer printed. The report is now laid out as the five questions at the top of this README |

The rules for differing figures, decided by code, in this order:

| Rule | Label |
|---|---|
| The versions count different things (place or period differs) | different measures |
| "At least N" against a smaller figure, when the "at least" figure is not in the older article | possible update |
| A time is unknown | conflict (time unknown) |
| Different figures published within two hours | conflict |
| The higher figure is in the newer article | possible update |
| The lower figure is in the newer article | conflict (possible correction) |

The time used for a figure is the most specific one the outlet states: the live-blog entry holding the quote, else the page's modified time, else the feed's publish time. If none is stated it is "unknown". In a live fetch on 2026-12-04, 13 of 14 outlets stated a modified time. The saved test articles carry feed times only.

Each rule has a test on real Kyiv articles from the saved set (`python evals/check_guards.py`, the lines starting "Kyiv:").

**The 14 cases after this fix, LangGraph: 13 of 14.** Before it: 14 of 14.

| | Before fix 2 | After fix 2 |
|---|---|---|
| Cases passed | 14 of 14 | 13 of 14 |
| Avg model calls | 5.5 | 6.1 |

The failure is `s03_numbers_conflict`, and it failed again on a second run. The case expects 2,000 against 20,000 evacuated to be reported as a conflict. The two test articles say "2,000 people were evacuated from the low-lying Southgate district" and "20,000 people were evacuated from Southgate and nearby districts". The agent gave those two places as the scope, word for word, and code filed the figures as different measures. The new scope rule and this case's expected answer disagreed, and the fault was in the test article: a wider area having more evacuees is not a contradiction.

**The test article was then corrected, with the project owner's approval.** The second article now says "from the Southgate district". The expected answer and the rule are unchanged, and the change is recorded inside the case in `evals/cases.json`. `s03` was run again on its own and passed, reporting 1 conflict (`evals/results/langgraph_s03_after_case_fix.json`). So the measured score for the 14 cases is 13 of 14 with the original article, and the one failing case passes with the corrected article. The other 13 were not run again after the correction, so there is no single run of 14 of 14 after fix 2.

The 14 cases ran before the six time rules replaced a simpler one. The three cases that reported differing figures were run again on the final code (`evals/results/langgraph_after_time_rules.json`): `r02` passed with 2 possible updates, `r04` passed with 1 conflict, `s03` failed as above.

**What fix 2 did not fix, and an experiment that is switched off.** In fix 2 the agent was told to make each claim say only what its quotes say. On the same Kyiv story afterwards the judge still flagged 3 of 4 claims ("Russian" strike, "drone" strike and "Wednesday's" strike were in the claims and not in the quotes). Before the instruction it had flagged 3 of 3. An instruction was not enough.

The experiment (`--judge-gate`): a report that has passed every code check is shown to the judge, and if the judge says a claim goes further than its quotes, the report goes back to the agent once, with the judge's reasons. The second report is accepted whatever the judge thinks of it, and the judge's remaining doubts are printed as warnings.

Same Kyiv story, same saved articles, one run each:

| | Instruction only | With the one send-back |
|---|---|---|
| Claims flagged in the first report | 3 of 4 | 4 of 4 |
| Claims flagged in the accepted report | 3 of 4 | 1 of 4 |
| Model calls | 8 | 11 |
| Tokens in | 104,336 | 158,132 |
| Seconds | 59 | 106 |

After the send-back the agent rewrote "A Russian strike hit a shopping centre" as "A strike on a shopping centre in Kyiv on Thursday morning killed several people", and the claim about the German embassy lost "drone". The one claim still flagged begins "BBC reported that", which its quote does not say. Traces: `evals/kyiv_run/`.

**It is switched off for this submission.** By default the judge only warns, in `run.py` and in the 14 cases. The reasons: it is one story and one run, it costs about half as many tokens again, it has not been run on the 14 cases, and it lets a model hold up a report, which every other result in this README was measured without. The code and its five guard checks are in the repo. Making it the default is week 2 work, see `BACKLOG.md`.

**A rule corrected after one more run.** The "at least N" rule first applied whichever article was newer. A run at 16:38 then showed "at least 21" (CNA, 18:21) against 8 (The Guardian, 19:15) as a possible update, under a heading that said the figure rose. It had not: the higher figure was the older one. The rule now applies only when the "at least" figure is not in the older article. That pair is now a conflict, and it is one of the guard checks.

**Known gap: the agent can state a scope its quote does not support.** In that same run the agent gave CNA's figure the scope "Kyiv, Wednesday". The quote says "one of a series that killed at least 21 people", which is more than one day. Code compares the scopes it is given and does not check a scope against its quote. The same articles also gave a different grouping in two runs, because the agent worded the scopes differently.

**Known gap: a figure filed as a claim is not compared.** In a later run on the same story the agent reported Fox News's "at least 10 people" killed as a single-source claim of its own, beside a possible update of 8 (The Guardian) and 10 (BBC News) for the same day. All three belong in one comparison. Code groups only the figures the agent submits as figures. It does not look for a figure inside a claim.

### What these numbers do not show

- **That a claim means what its quote says.** Section 2 has a real counter-example. The judge in section 6 warns about it. It has been measured on 18 pairs, 11 of them easy and invented.
- **How often the checks matter for a well-instructed agent.** Section 5 shows they matter for a careless one, on 5 cases.
- **How good the judge is on real output.** One real flag was read by hand. Nothing more.
- **Run-to-run variation.** Each engine was run once after the fix. Model output varies: case `s06` passed five times on two engines and failed once on the third, with the same prompt.
- **Search recall.** Search is keyword matching. A story an outlet worded differently is simply not found, and that looks the same as the outlet not covering it.
- **That a publish time is the time a figure was written.** The time used is the most specific one the outlet states: a live-blog entry time, else the page's modified time, else the feed time. An outlet can edit a figure without changing any of them. The saved test articles carry feed times only.
- **Live-blog entry times on a real page.** They are read from a page's structured data and tested on a hand-made page. No real live blog was in the sample.
- **That the agent scopes figures consistently.** Code compares the place and period the agent wrote, word for word. Two wordings for the same thing are filed as different measures, which hides a conflict but never invents one.
- **Anything beyond 14 English-language outlets and the last few days of news.**
- **Truth.** Two independent outlets agreeing means two reports say it, not that it happened.
