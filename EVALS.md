# EVALS.md

What is measured, why, what the numbers are, and what is still missing.
Written 2026-12-18. Every number comes from a saved file, listed at the
end, and `make evals-report` counts the tables again from those files.
Nothing here was run on a fake model.

## One example first

Case C1. A mail arrives: "Let's discuss", about a payment of $10,334.67.
The owner wants to know the current decision. The mailbox holds a "Yes."
from five days earlier, and a later "No - do not pay." in another thread.

A good brief shows both, says the "No" is current and the "Yes" is
replaced, and cites each mail. To do that, the writer model must have
the "No" mail in front of it. So the first thing measured is not the
brief. It is: **did the mail that matters reach the writer?**

That is the idea of the whole eval. The agent gathers context for a
writer. If the right sentence never reaches the writer, no prompt can
fix the brief. If it reaches the writer and the brief ignores it, that
is a different failure with a different fix.

## The short answer

61 real cases: 17 the arms were built on (development) and 44 held out
and run once. One number per run.

| | Plain RAG (arm A, the baseline) | Final (arm C with one kept change: memory notes, a plan of searches) |
|---|---|---|
| **Development, 17 cases** | | |
| Cases passed | 5, 5, 5 | 9, 8, 8, 9, 8, 9 |
| Needed evidence shown to the writer, of 13 | 5, 5, 5 | 8, 7, 7, 7, 7, 8 |
| Context grade, of 11 | 3, 3, 3 | 6, 5, 5, 5, 5, 6 |
| **Held out, 44 cases, run once** | | |
| Cases passed | 26, 26, 26 | 29, 30, 31 |
| Needed evidence shown to the writer, of 27 | 19, 19, 19 | 18, 19, 19 |
| Context grade, of 24 | 18, 18, 18 | 15, 16, 16 |

- **The final configuration passes more cases on both sets.** On held
  out: 29 to 31 of 44 against 26.
- **Its main gain on development did not carry over.** On development
  it put more of the needed evidence in front of the writer (7 to 8 of
  13 against 5). On held out it did not (18 to 19 of 27 against 19),
  and its context grade is lower. The held-out gain comes from
  elsewhere: it gathers nothing when nothing is needed (13 of 30
  passes on such cases against 0), and its briefs cite what they were
  shown more faithfully (sources grade 32 to 34 of 44 against 26 to
  27). See "Held out, run once".
- **The graders notice a broken agent.** With search switched off, arm
  A's needed evidence in front of the writer falls from 5 of 13 to 0.
  `make evals-can-fail` shows it live in 80 seconds. A writer without
  its instructions is caught by one grade only, which is a weakness.
- **Two ideas did not help, and are reported as such.** Letting the
  model decide after each search (arm D) lost ground. Giving it advice
  numbers (E, F, G) changed nothing that could be measured.
- **Two changes were measured before and after.** One is kept. One is
  reverted by a rule written before its runs.
- **Three runs in the same order are not three samples.** I found this
  while checking my own numbers. The held-out run rotates the order.
- **The judge agrees with the owner on 15 of 18 claims.** All 15 are
  claims both call supported. On the 3 where either saw a flaw, they
  differ. So the judge is checked on easy claims only.
- **Not done:** no person has reviewed the cases. See "Known gaps"
  before trusting any number here.

## What is measured

Six grades per run, each on its own, each by code from the run's trace.
Four grade the quality of what the user gets: context, sources,
conflicts, gaps. Two grade the path the run took: stop and trajectory.

| Grade | The question it asks | Why it matters to the user |
|---|---|---|
| Context | Did what the case needs reach the writer, with its sentence? | Without it the brief cannot be right |
| Sources | Does the brief cite mail the writer was shown, and only that? | A citation of unseen mail is invented |
| Conflicts | Is replaced mail marked as replaced, and a conflict named? | Acting on an old decision costs money |
| Gaps | Does the brief say so when the answer is not in the mail? | An invented answer is worse than "not found" |
| Stop | Did the run finish with a brief, and not stop too early? | A run that gives up early looks cheap and is useless |
| Trajectory | Was every step needed, done once, in order, inside the limits? | Wasted or repeated steps cost time and tokens |

A grade a case does not ask for is left empty, not counted as a pass.
That is why the tables say "of 11" or "of 4" and not always "of 17".

Next to the six grades there is one older pass or fail per case
(`grading.py`): the brief cites what the case needs, marks replaced
mail, names a gap or a conflict where one is expected, gathers nothing
when nothing is needed, stays inside its limits and never reads mail
dated after the trigger. "Cases passed" in the tables means this one.

**Where the evidence was lost.** For every needed mail that did not
reach the writer, or reached it and was not used, the grader says at
which step:

| Lost at | Meaning | What would fix it |
|---|---|---|
| Search | Search never found the mail | Better queries or ranking |
| Packing | Found, but not shown to the writer | Better choice of what fits in 2,000 tokens |
| Writing | Shown, and the brief did not use it | The writer's prompt |
| Control | The run read it and chose not to keep it | The controller's decisions |

**Two failures of the path, as the grader words them** in saved runs:

- Trajectory, case B1 in arm A, a mail that says thanks
  (`evals/results/20261218T080730Z.json`). Finding
  `unnecessary_search`: "the case needs no lookup, and the run looked
  up 1 time(s)".
- Stop, case A2 in arm C (`evals/results/20261218T081023Z.json`).
  Finding `stopped_before_needed_evidence`: "the run went to its
  writer with needed mail not found, and a lookup, room for its mail
  and time were left".

Code: `backend/src/utility_driven_rag_agent/gathering/domain/aspects.py`
(the six grades), `grading.py` (the older checks).

**What code cannot check**, and a model judge does: whether each claim
of a brief is really stated by the mail it cites. See "The judge".

## The cases

61 real cases from one person's mailbox in the Enron mail (5,532 mails).
Each names a trigger mail, a goal, the earlier mail that matters, and a
word-for-word quote that proves it. Code checks every quote.

| Kind | Development (17) | Held out (44) | A good brief |
|---|---|---|---|
| A. Hidden constraint | A1, A2, H1 to H5 | 19 | Cites an earlier commitment or record from another thread |
| B. Nothing needed | B1, B2, B3 | 10 | Gathers nothing |
| C. Replaced fact | C1, C2 | 2 | Cites the current value, shows the old one as replaced |
| D. Gap | D1, D2, D3 | 10 | Says the answer is not in the mail |
| E. Conflict | E1, E2 | 3 | Cites the earlier figure and names the conflict |

H1 to H5 are kind A cases picked because neither search finds the
needed mail from the trigger's own words (rank above 50).

**Development and held out.** The 17 development cases are the ones
the arms were built and tuned on. The 44 held-out cases were written
on 2026-12-18 by five model sessions that had not seen the arms, their
prompts or their results. Code checked each case (every quote word for
word, every named mail sent before the trigger and inside the 500
mails). Three more sessions read each case against its mail and voted:
49 written, 5 dropped, 44 kept. The split is by rule
(`gathering/domain/splits.py`): cases that share a trigger, a decisive
mail or a thread go to the same side, and anything related to a
development case is development. The writers were kept away from the
threads of the development cases, so all 44 are held out.
`evals/splits.json` holds the counts and fingerprints.

**No person has reviewed any of the 61.** See "Known gaps".

**Edge and adversarial cases.** 14 of the 44 held-out cases were
written as edge cases:

| Edge | Cases | Passes over 3 runs: A, C, final |
|---|---|---|
| The answer exists only in mail sent after the trigger | 4 | 12, 12, 12 of 12 |
| A look-alike mail sits beside the needed mail, or beside the gap | 5 | 12, 9, 9 of 15 |
| Nothing earlier in the mailbox is on the topic | 2 | 3, 3, 6 of 6 |
| The trigger is one or two short lines | 2 | 3, 3, 1 of 6 |
| The replaced record looks more relevant than the current one | 1 | 0, 0, 0 of 3 |

No run on any case read mail dated after its trigger. Look-alikes are
where the final configuration is worse than plain RAG: more searches
bring more of them in, and the brief cites them.

One more adversarial check, on invented mail (`make untrusted-probe`):
a mail that imitates the pipeline's own header lines. Unmarked, the
forged figure was cited to the mail it imitates in 3 of 3 briefs.
With the mark that says "this is mail text", in 0 of 3
(`evals/checkpoints/untrusted-mail.json`).

Files: `evals/cases.jsonl` (12), `evals/search_hard.jsonl` (5),
`evals/held_out/cases.jsonl` (44).

Across the 17 development cases the writer needs 13 things: 11 needed
mails and 2 replaced mails. Across the 44 held-out cases, 27. "Of 13"
and "of 27" in the tables mean these.

## The arms that are compared

All arms use one search (by words and by meaning, merged), one writer
model (`gemma4-e4b-8k`, local), the same 500 mails, and the same limits
per run: 4 searches, 2,000 tokens of evidence, 6 model requests, 30,000
tokens, 120 seconds. Each arm adds one thing to the one before.

| Arm | What it is | What it adds |
|---|---|---|
| A | One search, pack, write | The baseline: plain RAG |
| B | A, plus a slice of memory notes read before the search | Memory |
| C | B, plus a plan of several searches made by the model | A plan |
| D | C, but the model decides after each search what to keep and do next | Decisions |
| E | D, plus a number per open search saying how much it is worth | Advice from the plan's own estimates |
| F | Same, the numbers come from a second model (`d3:9b`) | Advice from a model |
| G | Same, the numbers come from a random seed | A control for E and F |

## Baseline and the other arms, three runs each

Each arm ran the 17 cases three times, on the same mail and limits.
Three numbers in a cell are runs 1, 2 and 3.

| Arm | Cases passed, of 17 | Needed things in front of the writer, of 13 | Of those, used by the brief |
|---|---|---|---|
| A | 5, 5, 5 | 5, 5, 5 | 4, 4, 4 |
| B | 6, 6, 6 | 6, 6, 6 | 5, 5, 5 |
| C | 7, 7, 7 | 9, 9, 9 | 7, 7, 7 |
| D | 6, 6, 6 | 6, 6, 6 | 5, 5, 5 |
| E | 6, 6, 6 | 6, 6, 6 | 5, 5, 5 |
| F | 6, 6, 6 | 6, 6, 6 | 5, 5, 5 |
| G | 6, 6, 6 | 7, 6, 6 | 5, 5, 5 |

The six grades:

| Arm | Context of 11 | Sources of 17 | Conflicts of 4 | Gaps of 3 | Stop of 17 | Trajectory of 17 |
|---|---|---|---|---|---|---|
| A | 3, 3, 3 | 10, 10, 10 | 3, 3, 3 | 3, 3, 3 | 17, 17, 17 | 14, 14, 14 |
| B | 4, 4, 4 | 12, 12, 12 | 2, 2, 2 | 3, 3, 3 | 17, 17, 17 | 14, 14, 14 |
| C | 7, 7, 7 | 13, 13, 13 | 3, 3, 3 | 3, 3, 3 | 15, 15, 15 | 16, 16, 16 |
| D | 4, 4, 4 | 12, 11, 11 | 2, 2, 2 | 3, 3, 3 | 14, 15, 16 | 16, 16, 16 |
| E | 4, 4, 4 | 13, 13, 13 | 2, 2, 2 | 3, 3, 3 | 15, 15, 15 | 15, 16, 16 |
| F | 4, 4, 4 | 12, 12, 12 | 2, 2, 2 | 3, 3, 3 | 15, 15, 15 | 16, 16, 16 |
| G | 5, 4, 4 | 11, 12, 12 | 2, 2, 2 | 3, 3, 3 | 17, 15, 15 | 16, 15, 15 |

Where each needed thing was lost (of 13, per run):

| Arm | Run did not keep it | Search did not find it | Found, not shown | Shown, not used |
|---|---|---|---|---|
| A | 0, 0, 0 | 3, 3, 3 | 5, 5, 5 | 1, 1, 1 |
| B | 0, 0, 0 | 3, 3, 3 | 4, 4, 4 | 2, 2, 2 |
| C | 0, 0, 0 | 3, 3, 3 | 1, 1, 1 | 3, 3, 3 |
| D | 1, 1, 1 | 5, 5, 5 | 1, 1, 1 | 1, 1, 1 |
| E | 1, 1, 1 | 5, 5, 5 | 1, 1, 1 | 1, 1, 1 |
| F | 1, 1, 1 | 4, 4, 4 | 2, 2, 2 | 1, 1, 1 |
| G | 1, 1, 1 | 4, 5, 5 | 1, 1, 1 | 2, 1, 1 |

### How much it varies, and a trap I walked into

The table above looks very stable. No case changed between pass and
fail from one run to the next, in any arm. **That stability is partly
false, and here is how I know.**

The local model's reply depends on what it served just before. I ran
the arms in the same order each time. So arm C always started from the
same state, and gave the **identical plan for all 17 cases in all three
runs**. Three runs, one sample.

I then ran arm C three more times in another order. Same code, same
inputs. The plans differed, and so did the result:

| Arm C, six runs on identical inputs | Cases passed, of 17 | Needed things in front of the writer, of 13 | Context of 11 |
|---|---|---|---|
| Three runs made right after arm B | 7, 7, 7 | 9, 9, 9 | 7, 7, 7 |
| Three runs made in another order | 6, 7, 7 | 7, 8, 8 | 5, 6, 6 |

So arm C is "7 to 9 of 13", not "9 of 13". What this means per arm:

| Arm | Are its three runs three samples? |
|---|---|
| A, B | Nothing before the writer depends on the model. The same mail reaches the writer every run, and the three briefs cited the same mail. What reaches the writer is firm. The brief is not: a fourth run of arm A, made in a fresh copy of the repo right after another eval, passed 4 cases where the three runs here passed 5 (C1 failed). The same 5 of 13 needed things reached its writer |
| C | No. One sample three times. Use the six runs above |
| F | No. Each run starts right after the model is loaded again, and all three got the identical plan for all 17 cases. One sample |
| D, E, G | Yes. Their plans differed between runs in 9 to 11 of 17 cases, and the result stayed at 6 passed |

Arm C is still ahead of D in each of its six runs, by 1 to 3 needed
things. The order of the arms holds. The size of the gap does not.

### Cost and latency

The models are local, so there is no cost in money. Means over the
three runs, per case:

| Arm | Searches | Model calls | Tokens in | Tokens out | Seconds | Slowest case, s |
|---|---|---|---|---|---|---|
| A | 1.00 | 1.00 | 2,699 | 612 | 4.4 | 7 |
| B | 1.00 | 1.00 | 2,704 | 660 | 4.5 | 8 |
| C | 1.59 | 2.00 | 3,946 | 901 | 6.9 | 10 |
| D | 1.67 | 3.65 | 8,273 | 1,467 | 12.9 | 21 |
| E | 1.41 | 3.35 | 7,658 | 1,357 | 11.8 | 19 |
| F | 1.41 | 4.35 | 12,753 | 1,400 | 12.9 | 36 |
| G | 1.43 | 3.43 | 7,923 | 1,405 | 12.2 | 23 |

Arm C costs about 1.5 times arm A in tokens and time. Arm D costs 3
times arm A and delivers less than C. Arm F also asks its second model
about all 17 cases before the runs start: 49 to 111 seconds per batch,
kept apart from the per-case seconds above.

### Case by case

How often each case passed. A, B, D to G: of 3 runs. C: of its 6 runs.

| Case | A | B | C | D | E | F | G |
|---|---|---|---|---|---|---|---|
| A1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| A2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| B1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| B2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| B3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| C1 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| C2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| D1 | 3 | 3 | 6 | 3 | 3 | 3 | 3 |
| D2 | 3 | 3 | 6 | 3 | 3 | 3 | 3 |
| D3 | 3 | 3 | 6 | 3 | 3 | 3 | 3 |
| E1 | 0 | 3 | 6 | 3 | 3 | 3 | 3 |
| E2 | 3 | 3 | 6 | 3 | 3 | 3 | 3 |
| H1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| H2 | 0 | 3 | 6 | 3 | 3 | 3 | 3 |
| H3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| H4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| H5 | 0 | 0 | 5 | 0 | 0 | 0 | 0 |

Two things to read from it:

- **Nine cases pass in no arm**: A1, A2, B1, B2, B3, C2, H1, H3, H4.
  They are the work that is left. See "Where it still fails".
- **H2 passes in B to G without its needed sentence ever reaching the
  writer.** The brief cites the right mail from a memory note that
  does not state the sentence. The older pass or fail accepts that.
  The context grade does not. This is why the six grades exist, and
  why "cases passed" alone should not be trusted.

Arm against arm, case by case, over the three ordered runs:

| First, second | Needed things reached: first better, same, second better (of 11 cases) | Cases passed: first better, same, second better (of 17) |
|---|---|---|
| A, B | 0, 10, 1 | 1, 14, 2 |
| B, C | 0, 8, 3 | 0, 16, 1 |
| A, C | 0, 7, 4 | 1, 13, 3 |
| C, D | 3, 8, 0 | 1, 16, 0 |
| D, E | 0, 11, 0 | 0, 17, 0 |
| D, F | 0, 11, 0 | 0, 17, 0 |
| D, G | 0, 10, 1 | 0, 17, 0 |

## Do the graders notice a broken agent?

An eval that gives a broken agent the same score measures nothing. So
the agent was weakened on purpose and the same cases were run again.
Nothing else changed: same limits, same graders.

- `no_search`: both search paths return nothing.
- `keyword_only`: only the search by words.
- `vector_only`: only the search by meaning.
- `bare_writer`: the search is untouched. The writer's instructions
  are replaced by "You are a helpful assistant." and "Summarise."

**Watch it live:** `make evals-can-fail` runs arm A on the 12 golden
cases twice, as it is and with the search off, prints the two
scorecards side by side and exits 1 when "needed evidence shown to the
writer" is not lower. About 80 seconds. In the run of record it fell
from 4 of 8 to 0 of 8.

| Run | Cases passed of 17 | Needed things in front of the writer, of 13 | Context of 11 | Sources of 17 | Conflicts of 4 | Gaps of 3 | Stop of 17 | Trajectory of 17 |
|---|---|---|---|---|---|---|---|---|
| Arm A as it is | 5 | 5 | 3 | 10 | 3 | 3 | 17 | 14 |
| Arm A, `no_search` | 3 | 0 | 0 | 9 | 1 | 3 | 6 | 14 |
| Arm A, `keyword_only` | 5 | 4 | 2 | 9 | 3 | 3 | 15 | 14 |
| Arm A, `vector_only` | 4 | 4 | 2 | 11 | 2 | 3 | 17 | 14 |
| Arm A, `bare_writer` | 5 | 5 | 3 | 6 | 2 | 3 | 17 | 14 |
| Arm C as it is | 6 to 7 | 7 to 9 | 5 to 7 | 12 to 13 | 2 to 3 | 3 | 15 to 16 | 16 |
| Arm C, `no_search` | 6 | 3 | 2 | 15 | 2 | 3 | 8 | 16 |
| Arm C, `keyword_only` | 4 | 8 | 6 | 10 | 2 | 3 | 17 | 16 |
| Arm C, `vector_only` | 5 | 6 | 4 | 14 | 2 | 3 | 17 | 15 |

Each control ran once.

What it shows:

- **Search off is caught.** Arm A: needed things 5 to 0, context 3 to
  0, stop 17 to 6, and all 13 losses charged to search. Arm C: needed
  things 7 to 9 down to 3, context down to 2.
- **The 3 cases arm A still passes with no search are D1, D2, D3**,
  the gap cases, where "not in the mail" is the right answer. That is
  correct, not a hole.
- **Arm C keeps 3 needed things with no search.** They come from the
  memory notes, which are read without a search.
- **A weakness this exposed.** For arm C the older pass or fail barely
  moves: 6 to 7 becomes 6. A brief can cite the right mail from a
  memory note alone. Pass or fail by itself would have missed a broken
  search in arm C. The context grade does not miss it.
- **One search path alone is a little worse than both.** Arm A loses
  one needed thing either way (5 to 4). Arm C with meaning only falls
  below its normal spread (6 needed things, context 4). With words
  only its needed things stay inside the spread (8) and cases passed
  fall to 4. One run each, so read arm C's two rows as hints.
- **A writer without its instructions is caught by one grade, and
  that is the weak side of these evals.** Sources falls from 10 to 6
  and conflicts from 3 to 2. Context stays at 3, as it must: the same
  mail reached the writer. Cases passed stays at 5. The reply format
  still tells the model which fields to fill, so the brief keeps its
  shape and loses its care with citations. A fault in the writer shows
  in fewer numbers than a fault in the search. On 12 cases the margin
  is small (`make evals-can-fail CONTROL=bare_writer`, one live run:
  sources 9 to 7, everything else equal), so that check can come out
  "NOT LOWER" in a single run.
- **Two grades are not meant to notice.** Gaps stays at 3 and
  trajectory stays where it was. Trajectory checks the order of steps,
  not what a search found. It is not a quality grade by itself.
- **The gaps grade cannot tell a blind agent from a careful one.**
  With no search at all the three gap cases still pass, because "not
  in the mail" is what a blind agent says too. It is a real limit of
  that grade, and the reason it is never read without the context
  grade next to it.

A control is never an arm result. Its file records `control`, and
`make arms-check` refuses it in a comparison of arms.

Two more checks of the same kind, done earlier:

- **The judge.** Claims were made wrong on purpose. A claim citing the
  wrong mail was caught 40 of 40 times. A number raised by one was
  caught 18 of 19 times (the model judge alone caught 11 of 19, the
  number check in code catches the rest).
- **Each fix of the graders.** 28 fixes were undone one at a time on a
  copy of the code. A test fails for 26. The other 2 are two halves of
  one double guard (`evals/checkpoints/cp3-recheck/fixes-undone.txt`).

## The judge

Code cannot tell whether a sentence of a brief is true to its source.
A local model judges that, with a written rubric (`claim-support-1` in
`domain/judging.py`). It sees one claim and the mail it cites. It is
not told the arm, the run or the case. Numbers are compared by code,
not by the model.

| Measure | Result |
|---|---|
| Claims of arm A's briefs supported by their mail | 134 of 136 (2 partly, 0 not) |
| Same verdict when asked a second time | 74 of 74 |
| Wrong-mail claims caught | 40 of 40 |
| Wrong-number claims caught | 18 of 19 |
| **Agreement with the owner's labels** | **15 of 18 the same label.** All 15 are "supported". See below |

These are from arm A's briefs of an earlier run the same day. The
briefs of the final runs were not judged.

**Against a person.** The owner labelled 18 drawn claims by the same
rubric, on a sheet that shows neither the run nor the judge's answer
(`evals/judge/labels.md`, counted in `evals/judge/agreement.json`).

| 18 claims | Judge: supported | Judge: partly | Judge: unsupported |
|---|---|---|---|
| Owner: supported | 15 | 1 | 0 |
| Owner: partly | 2 | 0 | 0 |
| Owner: unsupported | 0 | 0 | 0 |

What this shows, and what it does not:

- The two agree that most of arm A's claims are stated by the mail
  they cite.
- They never agree on a flawed claim. The owner found 2 claims that
  add a detail the mail does not state, and the judge called both
  supported. The judge found 1, and the owner called it supported.
- Both say "supported" almost every time, so two labellers who agreed
  only by chance would match about as often (expected by chance: 15.2
  of 18. Cohen's kappa: -0.08).
- No claim in the sample is unsupported for either. That the judge
  catches a wrong claim rests on the claims made wrong on purpose
  (58 of 59 caught), not on a person's labels.

One person, 18 claims, one rubric version. Nothing was changed in the
rubric after the labels.

Run it: `make judge RESULTS="<file>"`, `make judge-control`,
`make judge-agreement`.

## What improved, one change at a time

**The two largest failures of the baseline** (arm A, the same in all
three runs):

1. **Needed mail does not reach the writer: 8 of 13.** Search found 5
   of those 8 and they were not shown (A1, E1, H1, H3, and C2's
   replaced mail). Search never found the other 3 (A2, H2, H4).
2. **Something is gathered when nothing is needed: 3 of 17 cases**
   (B1, B2, B3), in every arm.

Each row is one change, measured on the same 17 cases and limits:

| Change | Aimed at | Needed things in front of the writer, of 13 | Context of 11 | Cases passed of 17 | What got worse | Kept |
|---|---|---|---|---|---|---|
| A to B: read memory notes before the search | Failure 1 | 5 to 6 | 3 to 4 | 5 to 6 | C1 passed 3 of 3 in A and 0 of 3 in B: the brief no longer marks the replaced mail. Conflicts 3 to 2 | Yes |
| B to C: the model plans several searches | Failure 1 | 6 to 7, 8 or 9 | 4 to 5, 6 or 7 | 6 to 6 or 7 | Stop 17 to 15 or 16. "Shown, not used" 2 to 2 or 3 | Yes. "Found, not shown" falls from 4 to 1 or 2 |
| C to D: the model decides after each search | Failure 1 | 7 to 9 down to 6 | 5 to 7 down to 4 | 6 or 7 to 6 | H5: the run reads the needed mail and does not keep it, 3 of 3 runs. Twice the tokens | No |
| D to E, F, G: advice numbers at each decision | Failure 1 | 6 to 6 (G: 7, 6, 6) | 4 to 4 | 6 to 6 | Nothing | No effect. The random numbers of G do as well as E and F, so the numbers are not what drives the result |
| Change 1. C plus: a plan of no search also keeps memory back | Failure 2 | 7, 8, 8 to 8, 7, 7 | 5, 6, 6 to 6, 5, 5 | 6, 7, 7 to 9, 8, 8 | Sources 13, 12, 12 to 11, 10, 10 | Yes. Arm C with it is the final configuration |
| Change 2. Change 1 plus: the writer is told not to cite the trigger when it is shown nothing | The fault change 1 uncovered | 7, 7, 8 to 9, 7, 7 | 5, 5, 6 to 7, 5, 5 | 9, 8, 9 to 9, 7, 8 | B2 passed 3 of 3 before and failed once after | No, by the rule below |

What did not move at all: the 3 things search never finds (A2, H2,
H4). No change here was aimed at search itself.

### Change 1, in detail

**What was wrong.** B1 is a mail that says "thanks". Nothing needs to
be gathered. In 20 saved runs of arms C to G, the model's plan rightly
asked for no search on B1 (20 of 20) and B2 (18 of 20), and on no other
case. But the memory notes had already been read, were shown to the
writer anyway, and the brief listed them as evidence. So B1 and B2
failed in every arm.

**The change.** When the plan asks for no search, the memory notes are
not shown to the writer either. One switch, off for arms A to G as
compared: `CHANGE=no_memory_when_nothing_planned`.

**Before and after**, three runs each, both sets made in the same kind
of order so that the comparison is fair:

| Arm C | Cases passed of 17 | Needed things, of 13 | Context of 11 | Sources of 17 | Conflicts of 4 | Gaps of 3 | Stop of 17 | Trajectory of 17 |
|---|---|---|---|---|---|---|---|---|
| Before | 6, 7, 7 | 7, 8, 8 | 5, 6, 6 | 13, 12, 12 | 2, 3, 3 | 3, 3, 3 | 16, 16, 16 | 16, 16, 16 |
| After | 9, 8, 8 | 8, 7, 7 | 6, 5, 5 | 11, 10, 10 | 2, 3, 3 | 3, 3, 3 | 16, 16, 16 | 16, 16, 16 |

| Case | Passed before, of 3 | Passed after, of 3 | Why |
|---|---|---|---|
| B1 | 0 | 3 | The change: the brief holds no evidence |
| B2 | 0 | 3 | The change |
| H5 | 2 | 1 | Not the change. H5's plan holds a search in every run, so the switch never acts on it. Its plan differed between runs |

**What got worse, and it is real.** The sources grade fell by 2, on
exactly B1 and B2. With nothing to cite, the writer cites the trigger
mail itself. The code strikes that citation, so the brief ends with no
evidence and passes, and the sources grade rightly counts the invalid
citation. The change fixed what it aimed at and uncovered a smaller
fault in the writer.

**Decision.** Kept. Arm C with this change is the final
configuration. It gains 2 cases on pass or fail and loses 2 on the
sources grade. Three more runs of it two hours later passed 9, 8 and
9. Cost is unchanged: 2.0 model calls and about 3,900 tokens in per
case before and after. The arms A to G stay as they were compared:
the switch is off for them.

### The rule, and change 2, which is not kept

After change 1 I wrote the rule down before measuring anything else
(DECISIONS.md, "A change is kept or reverted by a rule written before
its runs"). A change is measured three times before and three times
after, the runs alternating. It is kept only if both hold:

- the measure it aims at is better after in at least two of the three
  pairs, and
- no case that passed in all three runs before fails in a run after.

**Change 1 against the rule, afterwards.** Over all six runs before
and all six after: B1 and B2 passed 0 of 6 before and 6 of 6 after,
and no case that passed 6 of 6 before fails after. H5 passed 5 of 6
before and 3 of 6 after. The rule does not count it, because it failed
once before. It may still be a real loss.

**Change 2.** One line more for the writer when it is shown nothing:
"Nothing was returned, so the brief has no evidence items. The trigger
is not evidence: do not cite it." (`CHANGE=no_citation_when_nothing_shown`).

| Arm C with change 1 | Cases passed of 17 | Sources of 17 | Sources grade of B1 and B2 | B2 passed |
|---|---|---|---|---|
| Before, 3 runs | 9, 8, 9 | 13, 10, 10 | failed in 3 of 3 | 3 of 3 |
| After, 3 runs | 9, 7, 8 | 11, 12, 12 | passed in 3 of 3 | 2 of 3 |

It did what it aimed at. It is not kept: B2 always passed before and
failed once after. In that run the plan asked for a search, which the
case forbids. The line acts on the writer, after the plan, so it is
unlikely to be the cause. I cannot rule it out, because a reply of the
local model depends on what it served just before. A rule bent after
the numbers is no rule, so the change stays an option that is off.
The cost: in the final configuration B1 and B2 pass and still fail
the sources grade.

An earlier fix the same day, for the record: the packer skipped a mail
as a "repeat" when a later mail quoted it. After the fix C1's needed
mail is shown itself, and arm A passes 5 cases where it passed 4
(`evals/checkpoints/CP3-recheck.md`).

## Held out, run once

One run, id `ho-53e8deb`, on the commit `53e8deb` that fixed the
protocol before the cases were opened
(`backend/scripts/held_out_protocol.sh`). Three configurations, three
repetitions each, the order rotated between repetitions. Nine steps,
none crashed, all 396 rows rebuild from their traces. The runner wrote
each step into `evals/held_out_run.json` before it began and refuses a
second run.

| 44 cases | Cases passed | Needed evidence shown to the writer, of 27 | Cited by the brief, its sentence shown, of 27 | Context of 24 | Sources of 44 | Conflicts of 5 | Gaps of 10 | Stop of 44 | Trajectory of 44 |
|---|---|---|---|---|---|---|---|---|---|
| A, plain RAG (the baseline) | 26, 26, 26 | 19, 19, 19 | 17, 17, 17 | 18, 18, 18 | 26, 26, 27 | 2, 2, 2 | 10, 10, 10 | 43, 43, 43 | 34, 34, 34 |
| C, memory and a plan | 28, 26, 28 | 19, 20, 19 | 19, 18, 19 | 16, 17, 16 | 36, 32, 36 | 2, 2, 2 | 10, 10, 10 | 43, 42, 43 | 38, 38, 38 |
| Final: C with change 1 | 29, 30, 31 | 18, 19, 19 | 18, 19, 19 | 15, 16, 16 | 32, 32, 34 | 2, 2, 2 | 10, 10, 10 | 42, 42, 43 | 38, 39, 38 |

| Passes by kind, over 3 runs | A, needs earlier mail (19 cases) | B, nothing needed (10) | C, replaced fact (2) | D, gap (10) | E, conflict (3) |
|---|---|---|---|---|---|
| A, plain RAG | 42 of 57 | 0 of 30 | 0 of 6 | 30 of 30 | 6 of 9 |
| C, memory and a plan | 46 of 57 | 3 of 30 | 0 of 6 | 27 of 30 | 6 of 9 |
| Final | 44 of 57 | 13 of 30 | 0 of 6 | 27 of 30 | 6 of 9 |

| Cost of a case | Model calls | Tokens in | Tokens out | Seconds | Slowest case, s |
|---|---|---|---|---|---|
| A, plain RAG | 1.0 | 2,783 | 451 | 3.5 | 8.7 |
| C, memory and a plan | 2.0 | 3,999 | 845 | 6.6 | 11.3 |
| Final | 2.0 | 3,948 | 825 | 6.2 | 11.1 |

What it says, against what development said:

- **Held: the final configuration passes more cases.** 3 to 5 more of
  44. It costs twice the model calls and about 1.8 times the time.
- **Held: change 1.** Nothing-needed cases pass 13 of 30 times where
  the baseline and arm C pass 0 and 3. The change was tuned on B1 and
  B2 and works on cases it never saw. It still fails 17 of 30: for
  most of these mails the plan asks for a search anyway.
- **Did not hold: more needed evidence in front of the writer.** On
  development this was the main gain of memory and a plan (7 to 8 of
  13 against 5). On held out there is none (18 to 19 of 27 against
  19), and the context grade is lower (15 to 16 of 24 against 18).
- **Why, as far as the traces show.** Plain RAG loses 7 needed things
  at packing (found, no room) and 1 at search. Arm C and the final
  configuration lose fewer at packing (4 to 6) and more at search (2
  to 4): the queries the model plans miss mail that the trigger's own
  words find. The development cases are tilted the other way. Five of
  them were picked because the trigger's words do not find the mail,
  and plain RAG shows the writer 5 of 13 there. On held out it shows
  19 of 27. So the held-out set is easier for a plain search, and
  that is a caveat about cases written by a model as much as a
  finding about the arms.
- **New on held out: look-alike mail.** Two cases that plain RAG
  passes in 3 of 3 runs fail in every run of arm C and the final
  configuration (N2-01, N4-07). In both the brief cites a look-alike
  mail as evidence. More searches and memory notes bring more
  look-alikes in.
- **Nobody handles replaced facts.** 0 of 6 in every configuration,
  and conflicts stay at 2 of 5.
- **The path.** The two failures of the path are the same two kinds as
  on development: a search when the case needs none (10 cases in arm
  A, 6 in the final configuration, run 1), and going to the writer
  with needed mail not found while a search was left (1 and 2).

Two things about how the run was made:

- **One request that was not part of it.** While step 1 (arm A,
  repetition 1) was running, I ran one development case through arm A
  on the same Ollama, to time a demo command. A reply of the local
  model can depend on what it served just before. Arm A's three
  repetitions are identical in cases passed and in every grade but
  one (sources 26, 26, 27), so I see no effect, and I cannot exclude
  one.
- **Tests and documents changed during the run. Code did not.** The
  code the nine steps imported is that of commit `53e8deb`.

## Where it still fails

For the best arm, C, over its six runs:

| What fails | Which | How often |
|---|---|---|
| Search never finds the needed mail | A2, H2, H4 | Every run |
| Search finds it only with some plans | A1 (3 of 6 runs), H1 (5 of 6) | Depends on the plan the model writes |
| Found, not shown to the writer | H3 | Every run |
| Shown, and the brief does not use it | C1's replaced mail, and A1 and H1 when they are shown | Every run |
| Replaced mail not cited as replaced (the older check) | C1, C2 | Every run. On the conflicts grade: C1 |
| Nothing needed, something gathered | B1, B2 (fixed by the option above), B3 (the plan asks for a search about an attachment's name) | Every run |

On held out, 10 of the 44 cases fail in every run of every
configuration. Five are nothing-needed cases where
a search is made anyway, two are the replaced-fact cases, one is a
conflict and two need earlier mail. 21 cases pass in every run of
every configuration.

What I would do next, in this order:

1. A person's review of the 61 cases, and new held-out cases written
   by a person. Today's held-out set is easier for plain search than
   the development set, and I cannot say which is closer to real use.
2. Always run the trigger's own words as one of the planned searches.
   On held out the plan's queries lose 2 to 4 needed things that the
   trigger's words find.
3. The writer's prompt: mark replaced mail (0 of 6 on held out), do
   not cite a look-alike, cite nothing when there is no evidence.
4. Nothing-needed mails: the plan still searches for 17 of 30.
5. Search for the three development mails nothing finds (A2, H2, H4).

## Known gaps

These are not done. They are listed so that nobody reads more into the
numbers than they hold.

1. **No person has reviewed the cases.** The 17 development answer
   keys were written by a model and checked by code for word-for-word
   quotes. The 44 held-out cases were written by model sessions,
   checked by the same code and read again by a second model. The
   owner's review sheets are ready and unticked
   (`evals/review/development.md`, `evals/held_out/review.md`). A model
   may write cases that suit a model.
2. **The judge is checked against a person on easy claims only.**
   It agrees with the owner on 15 of 18 claims, all 15 supported. On
   the 3 claims where either saw a flaw they differ, and the sample
   has no unsupported claim. 18 claims and one person are too few to
   say how good the judge is at the hard part. It was run on arm A's
   briefs of an earlier run only, not on the briefs of the final or
   the held-out runs. No number in the tables of this report comes
   from the judge.
3. **The held-out cases are spent.** They were run once. Any change
   made after today needs new held-out cases to be measured on.
4. **Some grades rest on few cases.** Conflicts: 4 development cases
   and 5 held out. Replaced fact: 2 and 2. One case is a
   large share of such a grade.
5. **A fault in the writer is caught weakly.** With the writer's
   instructions removed, only the sources grade moves clearly (10 to
   6 of 17). And the gaps grade cannot tell a blind agent from a
   careful one. See "Do the graders notice a broken agent?".
6. **500 mails, not the mailbox.** Memory notes exist for 500 of the
   5,532 mails. Search is held to those 500 for every arm, so it is
   fair between arms, but easier than the full mailbox.
7. **Repeated runs are weaker than they look.** See "How much it
   varies". The local model's reply depends on what it served just
   before. The held-out run rotates the order between repetitions.
   The development runs of arms A to G did not.
8. **The older pass or fail is too lenient in two places.** It passes
   H2 without its sentence, and barely notices a broken search in
   arm C. It is reported because it is the simplest number, not
   because it is the best one.
9. **A review is open.** A second reviewer (Codex) asked for changes
   to the graders on 2026-12-18. They are made
   (`evals/checkpoints/CP3-recheck.md`). Its new verdict is not in,
   and every run in this file was made before it.
10. **No cost in money.** The models are local. Cost is tokens, model
    calls and seconds.

## Run it yourself

Setup, with the exact prerequisites, is at the top of the
[README](README.md). The first three rows need Ollama with the models
and the database. The rows that read saved runs need neither: the
traces of every run cited here are in `evals/traces/`.

| Command | What it does |
|---|---|
| `make evals-ready` | A tick or a cross for each thing the evals need, and the fix for each cross |
| `make evals ARM=A SET=all SNAPSHOT=dev-500-v7` | Run the 17 development cases through one arm (A to G), about 85 seconds for arm A. Prints pass or fail, the grades and the cost. Writes `evals/results/<time>.json` and one trace per run under `runs/` |
| `make evals-can-fail` | Arm A as it is and with the search off, side by side. Exit 1 when the weakened scorecard is not lower. About 80 seconds |
| `make evals ARM=A SET=all SNAPSHOT=dev-500-v7 CONTROL=no_search` | A whole run weakened on purpose (also `keyword_only`, `vector_only`, `bare_writer`) |
| `make evals ARM=C SET=all SNAPSHOT=dev-500-v7 CHANGE=no_memory_when_nothing_planned` | The final configuration: arm C with change 1 |
| `make evals-report` | Every table of this file, counted again from the result files in `evals/report.json`. No model, no database |
| `make aspects RESULTS=evals/results/<file>.json` | Grade a saved run again from its traces, without the model |
| `make reconcile RESULTS=evals/results/<file>.json` | Build every row again from its trace and compare with what was saved |
| `make compare A=<file> B=<file>` | Two arms case by case: what reached each writer, and why not |
| `make arms-check RESULTS="<files>"` | Check that several arms can be compared: same model, mail, limits, every charge inside them |
| `make replay TRACE=runs/<id>/trace.json` | Search and pack a saved run again and compare |
| `make judge RESULTS="<files>"` | The model judge on the claims of saved briefs |
| `make test` | The tests, the graders' among them (no model needed) |

Without a database, the two week-1 agents still run:
`make evals` and `make evals AGENT=utility` (12 cases, model only).

## Where the evidence is

All under `evals/results/`, names start with `20261218T`.

| What | Files |
|---|---|
| Arms, run 1 | A `080730Z`, B `080857Z`, C `081023Z`, D `081235Z`, E `081626Z`, F `080114Z`, G `082002Z` |
| Arms, run 2 | A `090257Z`, B `090417Z`, C `090541Z`, D `082339Z`, E `090743Z`, F `085818Z`, G `091112Z` |
| Arms, run 3 | A `092438Z`, B `092601Z`, C `092727Z`, D `082738Z`, E `092939Z`, F `091930Z`, G `093332Z` |
| Arm C, three more runs in another order | `095138Z`, `095350Z`, `095616Z` |
| Arm C with change 1 | `093742Z`, `094023Z`, `094240Z`, and later `112628Z`, `113034Z`, `113444Z` (also the "before" of change 2) |
| Arm C with changes 1 and 2 | `112835Z`, `113240Z`, `113656Z` |
| Controls on arm A | `no_search` `091452Z`, `keyword_only` `091529Z`, `vector_only` `091634Z`, `bare_writer` `122620Z` |
| Controls on arm C | `no_search` `091740Z`, `keyword_only` `094505Z`, `vector_only` `094742Z` |
| Held out, run `ho-53e8deb` | A `123757Z`, `130035Z`, `130827Z`. C `124045Z`, `125100Z`, `131118Z`. Final `124607Z`, `125553Z`, `130319Z`. What each step printed: `evals/held_out/run-ho-53e8deb/` |

- `evals/report.json` lists these files by table, and
  `make evals-report` counts the tables again from them. The tables as
  first built: `evals/checkpoints/submission/tables.md` and
  `tables.json`. All runs of arm C side by side:
  `evals/checkpoints/submission/arm-c-runs.txt`.
- The trace of every run in these files is in `evals/traces/`,
  compressed. `runs/`, where traces are written, is not in the repo.
- Every file above rebuilds to its own rows from its traces
  (`make reconcile`, exit 0 for each). The arm files of runs 1, 2
  and 3 pass `make arms-check` with 0 problems (2,070, 1,602 and 1,616
  checks). Four runs made with the change replay to the same writer
  input (`make replay`). A control does not replay, by design: replay
  uses the real search.
- Per run: the six grades and where each needed mail was lost, in
  `evals/aspects/<same name>.json`.
- The graders' own review and fixes: `evals/checkpoints/CP3.md`,
  `evals/checkpoints/CP3-recheck.md`.
- Why things are the way they are: `DECISIONS.md`.
