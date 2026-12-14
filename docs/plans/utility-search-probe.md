# Plan: the next utility agent

Written 2026-12-05, rewritten the same day. **This is a plan. A note at
each part says what is built, and [Results so far](#results-so-far) says
what has run.**

**In short.** Two changes, tried in `spikes/` before the app is touched.

1. **Judging.** The model runs the gathering loop and makes every
   decision. Arithmetic gives it numbers as advice.
2. **Finding.** A search that ranks the whole mailbox by how much a mail
   would help, not by how similar it looks.

## Why: one example

Case A1. A pipeline writes that capacity goes back to Boston Gas on
July 1. Weeks earlier, someone had asked the mailbox owner: "will you use
my name as the bidder contact?" That old request is the mail that matters.

What the current utility agent did:

1. The model read the trigger once and rated the need "open requests" as
   **none**.
2. Code searched. The old request was among the 179 mails it found.
3. Code scored each mail. The old request is a request, and requests were
   rated none, so it scored below zero.
4. Code never took it. The brief missed it.

Nothing could fix step 1, because after it no model read any mail. The
arithmetic did what it was told. What it was told was wrong.

The owner's intent was different: **the model is the agent, and
arithmetic only helps it put numbers on things.**

## Part 1: the model decides, the numbers advise

Status: built as a spike in `spikes/guided/`, and run twice on the 12
golden cases. See [Results so far](#results-so-far).

The same case, in the new loop:

1. The model reads the trigger and rates the five needs. Same call as now.
2. The model searches. Each result carries a number, for example
   `worth +1.2 for state, reading cost 0.4`.
3. The model opens a thread and reads "will you use my name?". It says so:
   `keep(this mail, need = requests, strength = high)`.
4. Arithmetic answers with the running totals: "requests now matters, and
   is 80% covered. State is 0% covered. Best unread mail: +0.9. Six items
   of budget left. Advice: keep looking."
5. The model decides: search again, or stop. Then it writes the brief.

```mermaid
flowchart LR
    model(["Model<br/>searches, opens, keeps, stops"])
    math["Arithmetic<br/>estimates and running totals"]
    mail[("Mailbox")]

    model -- "search, open" --> mail
    mail -- "mail, each with an estimate" --> model
    model -- "keep: what I found, how strong" --> math
    math -- "totals and advice" --> model
```

Three words used from here on:

| Word | Plain meaning |
|---|---|
| Estimate | A mail's worth as a number, worked out **before** anyone reads it |
| Judgment | What the model says the mail is worth **after** reading it |
| Disappointment | Estimate minus judgment: the mail promised more than it gave |

Who does what:

| Job | Who |
|---|---|
| What to search, what to open, what to keep, when to stop | Model |
| Estimates | Arithmetic |
| Running totals: what is covered, what is spent | Arithmetic |
| "This is probably not worth it" | Arithmetic, as advice only |

Two rules that follow from A1:

- **Numbers add results, they never hide one.** A search shows the usual
  top keyword results unchanged, plus up to 3 more from deeper in the list
  that the arithmetic rates highest.
- **A judgment can correct the first reading.** When the model keeps a
  mail for a need, that need counts as mattering from then on.

One rule was added after the first trial run: **a judgment counts only
after reading.** The model tried to keep mails it had seen one line of.
Now `keep` shows the mail's text first, and the model calls it again if
the mail still must be known.

The arithmetic is the formula already in
[04 Gathering by utility](../problem/04-gathering-by-utility.md) and in
`gathering/domain/scoring.py`. Its numbers stay frozen.

## Part 2: a search that ranks by usefulness

Status: levels 0, 1 and 2 built in `spikes/retrieval/` and run on 5
search-hard cases. Level 3 is written and timed on 20 mails. Its pass
over the whole mailbox is not run: it waits for the owner. Level 4 is not
built. See "Results so far".

**The idea, on an example.** The trigger says "send the revised
proposal". The mail that matters says "rates are fixed until year end".
They share no word, and they are not similar. Keyword search and vector
search both rank by "does this mail look like the trigger?", so both can
miss it.

Vector search is cheap because the work is done early: each mail is
turned into a list of numbers once, and a query is one piece of
arithmetic over all of them. The question here: can a search by
usefulness have the same shape?

It would use three kinds of input:

| Input | Example | When it is made |
|---|---|---|
| Stored per mail | "This mail holds a commitment. It would matter when a price is revised. It is a mass mailing" | Once, when the mail is stored |
| Read from the trigger | "This trigger most needs earlier commitments" | Per trigger, with 0 or 1 model call |
| The arithmetic | Combine the two into a rank over every mail | Per trigger, in milliseconds |

In words, for one mail and one trigger:

```text
usefulness  =  for each need:
                 how much the need matters now
               x how well this mail serves that need
               (all of it scaled by: is it about the same matter?)
             - risk (mass mail, replaced by a later mail, old)
             - reading cost
```

After a mail is picked, the needs it covered matter less, and every other
mail is scored again.

**Open point to confirm with the owner.** "As effective as vector search"
is read here as: it finds more of what matters, and a query still costs
only arithmetic.

### Why the current cases cannot test this

Measured on 2026-12-05 on the 12 golden cases, with keyword search over
all mail before the trigger:

| Case | Message | Rank by trigger text | Rank by goal text |
|---|---|---|---|
| A1 | Critical pair | 25, 26 | 86, 112 |
| A2 | Critical | 219 | 6 |
| C1 | Critical / superseded | 1 / 9 | 2 / 5 |
| C2 | Critical pair / superseded | 1, 129 / 629 | 12, 18 / 37 |
| E1 | Best critical | 25 | 4 |
| E2 | Critical | 7 | 3 |

The first version of this table gave C2's critical mail as rank 129. That
is the second mail of a pair that shows the same thing. The first is at
rank 1. `spikes/retrieval/bench.py --check` reproduces every number here.

Two consequences:

1. **A list of 50 results from trigger plus goal already holds every
   critical mail.** So these cases cannot tell a new search from a longer
   list. (This plan first said the week 1 failures were all "found, then
   judged wrong". That holds for the arithmetic-only agent. For the two
   agents where the model writes the searches, step 3 showed the mail is
   often never asked for. See [Results so far](#results-so-far).)
2. **The goal text leaks.** A model wrote each goal knowing the answer. In
   A2 the critical mail is at rank 219 by trigger and rank 6 by goal. So
   the search tests use the **trigger text only**.

A harder set of cases is built first (step 4).

### The ladder

Five levels. Each adds one thing, so it is clear which addition earns its
cost. Every level ranks the whole mailbox by arithmetic.

| Level | What is added | Model calls per trigger | Model work at storage |
|---|---|---|---|
| 0 | The searches to beat: keyword, vector, and a mix of both | 0 | None |
| 1 | **Arithmetic only.** What each mail is good for, and what the trigger needs, are both guessed by comparing them with fixed descriptions of the five needs | 0 | None |
| 2 | **The model reads the trigger once** and says what must be known. Two ways to ask: list the next steps, or write the earlier mail that would matter | 1 | None |
| 3 | **The model reads each mail once, at storage**, and notes what it holds and when it would matter | 0 or 1 | One call per mail, on a part of the mailbox |
| 4 | **Learning from disappointment** (next section) | Same | Same |

### Disappointment as a signal

A search has a cost that shows only later: it said "worth reading", the
mail was read, and it gave nothing.

| Term | How it is measured |
|---|---|
| Disappointment, by case labels | Over the top results: the estimate, where the case does not mark the mail as critical or superseded |
| Disappointment, by the model | From Part 1: the estimate, against the model's own judgment after reading |
| Wasted reads | Mails read before the first one that matters |

A miss is the other side: the mail that matters was never offered. Both
are reported side by side, not mixed into one number.

Level 4 tries two updates, both arithmetic:

1. An input that keeps promising and not delivering gets less weight.
2. The search moves toward mail that delivered and away from mail that
   disappointed, then runs again.

The test: learn on all cases but one, score the one left out, repeat for
every case.

## How the two parts join

The best level of Part 2 becomes one more source of results inside the
model's search tool in Part 1. The model still decides. It just gets
offered mail that keyword search would not have reached.

## Steps

1. This rewrite.
2. **Shared bench**, in `spikes/retrieval/`. A search is a function:
   trigger and `as_of` in, ranked message ids out. It must reproduce the
   rank table above, and it fails loudly if any result is dated at or
   after `as_of`.
3. **The loop of Part 1**, in `spikes/guided/`. Run the 12 golden cases
   twice on the local model.
4. **Search-hard cases.** Find 10 to 15 cases where keyword and vector
   search both rank the critical mail outside the top 50. They go in a new
   file, `evals/search_hard.jsonl`, in the shape of the golden cases. Code
   checks ids, dates and word-for-word quotes. The owner accepts or
   rejects each case from a review sheet.
5. **Levels 1 and 2.**
6. **Join.** The best level feeds the loop. Run the loop on both case
   sets, twice.
7. **Levels 3 and 4.** The storage pass waits for the owner's go-ahead: it
   loads the GPU for about 1 hour 50 minutes (measured in step 7).
8. **Result.** One table and a short write-up.
9. **The app**, only if the result earns it.

## What is measured

| Measure | Question |
|---|---|
| Cases passed | Better than the baseline (8 of 12) and the current utility agent (6 of 12)? |
| Did the model follow the numbers? | How often it opened a mail the arithmetic added, and how often it stopped when advised |
| Estimate against judgment | How wrong were the numbers, per mail read? |
| Model calls, tokens, seconds | What does the model in the loop cost? |
| Found in the top 10 and top 50 | Does a level reach mail that keyword and vector search both miss? |
| Storage cost | Model calls and minutes, once |

## Results so far

### Step 2: the bench

`spikes/retrieval/bench.py --check` reproduces the rank table above. The
three plain searches, on the 8 things the golden cases ask a search to
reach (6 critical groups, 2 superseded mails), by trigger text only:

| Search | In the top 10 | In the top 50 |
|---|---|---|
| Keyword | 4 of 8 | 6 of 8 |
| Vector | 4 of 8 | 6 of 8 |
| Mix of both | 4 of 8 | 6 of 8 |

### Step 3: the model in the loop

Two runs on the 12 golden cases, local model `gemma4-e4b-8k`, 8 steps and
120 seconds per run. Both runs gave the same passes.

| Agent | Passed | Fails | Tokens, 12 cases | Model calls |
|---|---|---|---|---|
| Baseline (model decides, no numbers) | 8 of 12 | A1, A2, C1, C2 | about 92,000 | 47 |
| Utility (arithmetic decides) | 6 of 12 | A1, A2, B2, C1, C2, E1 | about 25,500 | 24 |
| **Guided (model decides, numbers advise)** | **8 of 12** | A1, A2, C1, C2 | about 177,000 | 64 |

The baseline and utility rows are the existing results in
`evals/results/` from 2026-12-05.

What this shows:

1. **No gain over the baseline on these cases.** The same four cases
   fail. It does pass B2 and E1, which the arithmetic-only agent fails.
2. **It costs about twice the baseline's tokens.** The extra `keep` calls
   and the numbers in every result take room.
3. **In three of the four failures the mail that matters never reached
   the model** (A1, A2, C2). The model writes its own search words, and
   they missed it. In C2 the trigger's own text ranks that mail first,
   and the model searched for "Reliant prepayment wire" instead. A
   judgment cannot fix a mail that was never shown. In C1 the critical
   mail was found and kept, and the superseded one was never shown.
4. **The model barely used what the arithmetic added.** Searches added
   19 mails from deeper in the list. The model opened none of them and
   cited 3 from their one-line snippets.
5. **The stop advice proves nothing yet.** The model never searched
   after being advised to stop. But on those same cases the baseline
   stops too, with no advice.

What this does not show: whether numbers help once the right mail is on
the table. Finding 3 says it usually was not. That is what step 6 (join)
is for: results that come from the trigger itself, not only from the
model's own search words.

Trial runs before the two counted runs: case A1, three times, to check
the mechanics. They led to three changes: the rule that a judgment counts
only after reading, a cap of 4 mails per `keep` call that cuts instead of
refusing, and the characters-per-token figure used to guard the context.
So A1 is the least clean of the 12.

### Step 4: the search-hard cases

Plan: 10 to 15 cases. Result: **5 cases**, in `evals/search_hard.jsonl`.
They wait for the owner's review in `evals/search_hard_review.md`.

A case counts as search-hard only if this holds: from the trigger's own
words, keyword search and vector search both rank the mail that matters
outside the top 50. "The mail that matters" includes every earlier mail
that carries the same fact, also a reply that only quotes it. One easy
copy makes the case easy.

| Case | Trigger | What must be known | Keyword rank | Vector rank |
|---|---|---|---|---|
| H1 | "mcv wants the gas back for tomorrow" | The manager decided: serve MCV 1, not MCV 2 | 58 | 213 |
| H2 | National Fuel went to court in December | The owner holds National Fuel's letters that ended service | 225 | 1534 |
| H3 | Accounting's storage balance for Dominion | The owner's own notes: Dominion gave no storage balance | 477 | 232 |
| H4 | Invoice Midland Cogen for 5,000 a day in March | The owner raised that deal from 0 to 5,000 a day himself | 93 | 1667 |
| H5 | The plant's gas volume for July | The manager wants out of the deal the volume belongs to | 195 | 75 |

How they were found, and why there are only five:

1. Cheap links first: a shared figure, or the same people. 50,310
   candidate pairs. Almost all noise: zip codes, phone numbers, lunch
   mail. Two cases came from it (H3, H4).
2. What the thread said after the trigger. 4,844 pairs. Noise again:
   signature lines and common words.
3. Reading one storyline at a time (Midland, National Fuel, Bridgeline,
   Ponderosa and about a dozen more) and listing the earlier mail a trigger's
   words fail to find. Three cases came from it (H1, H2, H5).

The finding inside this: **when an earlier mail clearly matters, plain
search usually finds it.** Mail about one deal shares names and numbers.
Of about 45 pairs that were read and rank-checked, 5 passed the rule.
Three more failed it only because another mail with the same fact ranks
well (a pipeline outage notice, the Sonat balances, a recalled National
Fuel contract). The golden cases A1 and A2 are of the rare kind too.

Weak points of the set:

- Five cases is little. One case is 20 points.
- H3 and H4 were found through a shared figure. A search level that
  matches figures has a head start on them.
- H1 is just outside the top 50 by keyword (rank 58).
- H4 and H5 have the owner's own outgoing mail as the trigger.
- A model picked the cases. The owner has not yet accepted them.

### Step 5: search levels 0, 1 and 2

Numbers frozen before the first run on the hard cases: 50 picks with
coverage, figure link on. Level 2 ran twice per style.

| Search | Golden: in top 50 (of 8) | Hard: in top 10 (of 5) | Hard: in top 50 (of 5) |
|---|---|---|---|
| Keyword, vector, mix (level 0) | 6 | 0 | 0 |
| Level 1: arithmetic only | 6 | 2 | 3 (H3, H4, H5) |
| Level 1 without the figure link | 6 | 0 | 1 (H5) |
| Level 2: model lists next steps | not run | 2 | 2 (H3, H4), both runs |
| Level 2: model writes the wanted mail | not run | 1 | 2 (H3, H4), both runs |

Level 0 scores zero on the hard cases by construction. Level 1 takes
about 10 ms per trigger. Level 2 adds one model call of about 2 seconds.

What this shows:

1. **The figure link does the work in H3 and H4.** With it, both rank
   first. Without it they rank 77 and 807. These are the two cases that
   were found through a shared figure, so this is close to circular. It
   still says something real: keyword search holds the same number and
   ranks the mail 93 and 477, because a long trigger drowns one rare
   number. A rare shared number deserves its own weight.
2. **One clean find: H5 at rank 27.** No shared figure. Vector search
   has the mail at rank 75. Level 1 lifts it because the mail reads like
   a commitment ("I want out of this deal"): nearer to the description
   of a commitment than 99% of the mailbox.
3. **The model call made it worse, not better.** In H2 and H5 the model
   rated all five needs "none". Then every mail is worth zero and the
   order is meaningless (the wanted mail lands near rank 5,000). This is
   the A1 failure again, one level down: one wrong first reading, and
   nothing after it can correct it.
4. **The "write the wanted mail" style rewrote the trigger.** For H2 the
   model produced the trigger's own question as if it were an earlier
   mail. A small model does not imagine a different mail. It paraphrases.
5. H1 and H2 are reached by nothing. In H1 the trigger never names the
   deal. In H2 the link is one sentence in a mail about note-taking.

By the rules set before running: a find counts only if it shows in both
runs. Level 1 has no model call, so its three finds are stable. One of
the three is free of the figure link.

### Step 6: the join

Level 1 looks at the trigger and names the five earlier mails it rates
highest. The question: what happens when the model is given them?

It was wired three times. All three are reported. No case, no check and
no scoring number changed between them. Only where the five mails are
shown, and which number stands beside them.

**The 5 search-hard cases.** Two runs each, same passes in both.

| Agent | Passed | Tokens, 5 cases | Model calls |
|---|---|---|---|
| Baseline (model decides, no numbers) | 0 of 5 | about 37,000 | 18 |
| Utility (arithmetic decides) | 1 of 5 (H3) | about 12,500 | 10 |
| Guided, no first look | 0 of 5 | 81,000 to 94,000 | 27 to 29 |
| Guided, five mails listed up front, first wiring | 0 of 5 | about 29,000 | 15 |
| Guided, five mails listed up front, wiring fixed | 1 of 5 (H4) | about 31,000 | 15 |
| **Guided, the mails added to its own search results** | **2 of 5 (H3, H4)** | about 93,000 | 29 |

**The 12 golden cases.** Two runs each, same passes in both.

| Agent | Passed | Tokens, 12 cases | Model calls |
|---|---|---|---|
| Guided, no first look (step 3) | 8 of 12 | about 177,000 | 64 |
| Guided, five mails listed up front, first wiring | 4 of 12 | about 91,000 | 43 |
| Guided, five mails listed up front, wiring fixed | 4 of 12 | 99,000 to 111,000 | 43 to 45 |
| **Guided, the mails added to its own search results** | **8 of 12** | about 159,000 | 59 to 60 |

What happened in each wiring:

1. **First wiring: my bug.** The five mails were listed in the model's
   first message. Beside each stood an estimate, and all 85 estimates
   were negative. The app's formula values a mail by how well it matches
   a search query. These mails came from no query, so each was valued at
   "minus its reading cost". The message said "the numbers point to
   these" and each number said "not worth reading". In 15 of 17 cases
   the model made no search and opened nothing. In H3 and H4 the mail
   that matters was first in the list and went unused.
2. **Wiring fixed, still listed up front.** The estimate now uses the
   tie to the trigger that level 1 found. Estimates turned positive. The
   model then cited mails from the list (20 per run on the golden cases)
   but opened only 5 or 6 of the 60 listed, and it stopped searching:
   1 search over all 34 case runs, against 35 without the list.
   **A list handed over at the start replaces the model's own search.**
   It helps only when the list is right (H4), and level 1's five best
   hold the wanted mail in 2 of 5 hard cases.
3. **Added to the model's own search results.** This is what the plan
   said in the first place. Each search the model makes also returns up
   to three of the five mails, marked as added by the trigger. The model
   keeps searching as before. In H3 and H4 it opened the added mail and
   cited it (without calling `keep` on it). The golden cases are
   unchanged at 8 of 12, for slightly fewer tokens.

What this shows:

1. **The model decides and the numbers advise: this worked once the
   advice came inside a result the model had asked for.** Up front, the
   same advice made it passive.
2. **2 of 5 is the ceiling of this level 1, and the loop reached it.**
   H3 and H4 are the cases level 1 ranks first. Both come from the
   shared-figure link, and both were found through a shared figure. So
   this is a fair test of the join and a flattering test of level 1.
3. **H1 and H5 fail before any search.** The model reads the trigger,
   sees nothing to look up, and writes the brief. A mail added to search
   results is never seen if there is no search. H5's wanted mail is at
   place 27 by level 1, H1's at 192.
4. **H2 is reached by nothing.** Level 1 has it at place 2,027.
5. **The cost did not go up.** The join in search results uses about as
   many tokens and model calls as the guided loop without it.

Golden cases with the list up front: B1, B2 and B3 are cases where
nothing should be looked up, and the listing itself counts as a lookup.
B1 and B3 fail only by that rule. Without it the fixed wiring would
stand at 6 of 12, still below 8. B2 also cites a listed mail where none
is wanted.

### Step 7: levels 3 and 4

**Level 3: the model reads each mail once, when it is stored.** Written
in `spikes/retrieval/level3.py`. Only timed so far: it read 20 mails (the
critical mail of each hard case, and 15 picked by a fixed seed). Nothing
was ranked with 20 answers.

| Measure | Result |
|---|---|
| Time per mail | 1.2 seconds, about 500 tokens in and 100 out |
| Whole mailbox (5,532 mails) | about 1 hour 50 minutes, one model call per mail |
| The 5 critical mails: rated medium or high for some need | 5 of 5 |
| The 15 random mails: rated medium or high for some need | 13 of 15 |

What this shows, before the long pass is spent:

1. **The ratings do not separate.** The prompt says most mail should be
   "none" on every line. The model rated none of the 20 that way. A mail
   about photos from a camera got "background: medium". A vacation balance got
   "state: high". If 13 of 15 ordinary mails look useful, the rating adds
   little to a rank.
2. **The one-line summary is the better half.** For the critical mail of
   H1 the model wrote: "The decision regarding the supply of MCV 1 and
   MCV 2". That sentence names what the trigger ("mcv wants the gas
   back") is about, and no search level reached H1. A search over these
   sentences is the part worth testing.
3. **The summary is not dependable.** In 3 of 20 mails it was one word
   ("state", "tone"). One of them is the critical mail of H2.

So the pass over the whole mailbox is not run. It waits for the owner,
and finding 1 is a reason to change the prompt first: a full pass with
ratings that do not separate would cost the time and answer little.

**Level 4: learning from feedback.** Not built. It needs many cases to
learn from, and to test on cases it did not learn from. There are 5 hard
cases and 12 golden ones. Leaving one out of 5 is not a test.

### Step 8: the result in one table

Two runs per row, same passes in both.

| Agent | Golden cases, of 12 | Search-hard cases, of 5 | Tokens, 12 golden cases |
|---|---|---|---|
| Baseline (model decides, no numbers) | 8 | 0 | about 92,000 |
| Utility (arithmetic decides) | 6 | 1 | about 25,500 |
| Guided (model decides, numbers advise) | 8 | 0 | about 177,000 |
| Guided, with level 1's mail added to its search results | 8 | 2 | about 159,000 |

Against the rules below, which were set before running:

- **Does a level find, on at least 3 search-hard cases, a mail both
  searches miss?** Level 1 does, just: H3, H4 and H5 are in its top 50.
  Two of the three lean on the shared-figure link. Level 2 finds 2.
- **Does arithmetic alone beat vector search in the top 50?** On the
  hard cases yes, 3 against 0, and those cases were chosen because vector
  search fails on them. On the golden cases no: 6 of 8 each.
- **Did anything improve end to end?** One thing: the guided loop with
  level 1's mail in its search results passes 2 hard cases where the
  baseline passes none, and loses nothing on the golden cases.

Step 9 (the app) is not started. Five cases that the owner has not yet
reviewed are too little to change the app on.

## Rules for reading the result, set before running

- Everything runs twice. A find counts only if it shows in both runs.
- A level earns a follow-up if it finds, on at least 3 search-hard cases,
  a critical mail that keyword and vector search both miss.
- Level 1 has its own question: does arithmetic alone beat vector search
  in the top 50? Yes and no are both results.
- Every number is fixed before the first full run. No case and no check
  changes after it.
- If nothing improves, that is the result, and it is reported.

## Limits to say out loud

- **The 12 golden cases are not a clean test.** The loop's design came
  from reading A1's failure. Results there show direction only.
- **This agent uses as many model calls as the baseline.** "Fewer model
  calls" ([08](../problem/08-scope-success-risks.md), H2) does not apply
  to it. The current utility agent stays as it is, for comparison.
- **The small local model may ignore the numbers.** That is a result too.
- **Found cases favour the finder.** Finding search-hard cases needs a
  link between trigger and old mail, such as a shared company or figure. A
  level that uses the same link is flattered.
- **Numbers are set by hand.** Need costs come from page 04 (10, 7, 6, 3,
  1). The rest are guesses, fixed before the first full run.
- **Small numbers.** 5 new cases (10 to 15 were planned), two runs.

## Where the code goes

| Rule | Why |
|---|---|
| Code only in `spikes/retrieval/` and `spikes/guided/`. New cases in `evals/search_hard.jsonl`. Caches in `runs/retrieval_lab/`, which is git-ignored | Nothing in `backend/` changes until step 9 |
| Reuse the app's mailbox code, scoring, grading and embedding index, read only | Same numbers and same checks as the two existing agents |
| `evals/cases.jsonl` and the frozen scoring numbers are not touched | They are what the existing results were measured with |

## Not in this phase

- A storage pass over the full mailbox, and a cloud model for it.
- Learning the weights from data.
- A third column on the comparison page. That gets its own plan.
- A graph of people and companies as a search route.
- A person-checked, held-out test set. That is the real study, if this
  shows a signal.

## Published work each part stands on

Optional reading. Only the linked entries were checked against their
source. The others were named from memory and must be checked before they
are cited anywhere else.

| Part | Published basis |
|---|---|
| Needs with weights, and coverage that lowers the value of the next similar item | Agrawal et al., 2009 (IA-Select). Santos et al., 2010 (xQuAD) |
| Picking one item at a time by what it adds | Carbonell and Goldstein, 1998 (MMR). [Golovin and Krause, 2010](../problem/references.md#golovin-krause-2010) |
| Risk as a term in the rank | Wang and Zhu, 2009 |
| Notes written at storage time about future use | [Nogueira et al., 2019](../problem/references.md#nogueira-2019) |
| Searching with a made-up mail that would matter | Gao et al., 2022 (HyDE) |
| Searching with the next steps | [Chopra et al., 2026](../problem/references.md#chopra-2026). Only its abstract was read |
| Mail as typed claims | Chen et al., 2023, and [03](../problem/03-representing-knowledge.md) |
| Moving a search from feedback | Rocchio, 1971 |
| Disappointment after choosing the best estimate | Smith and Winkler, 2006. Harrison and March, 1984. Bell, 1985 |

No search was made for a paper that combines these parts, so no novelty
is claimed.
