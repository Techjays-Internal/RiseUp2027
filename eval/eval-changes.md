# What changed in the eval after the first marking

The first marking of the AI runs (10 December, 23:30) gave results I did not believe, so I read every miss against the page itself. Six of them were the eval's mistakes, not the pages'. I fixed the eval and the answer key's matching words, then marked every page again, the reference pages included.

## The fixes

1. **Measured ROI found by its class, not its number.** Each run numbers its own ROI claims. Runs 1 and 2 called the measured dwell-time claim ROI-03, so the eval read their 35% promise as the measured figure and marked a correct fact wrong. The key now asks for the Measured claim's value (18.0), whatever the run called it.
2. **The "we need to talk about the timeline" mail.** It is a decoy because it sounds like a threat and is really good news: Reno wants a second pilot. Every AI page that mentioned it called it good news or a new request, which is reading it right. The eval now counts it as raised only when a page treats it as a timeline threat.
3. **The carrier data risk.** The baseline's first risk described the late data ("three chasers", "Dana Ortiz is out", "once the data lands") without the words "carrier data", which were in its headline. Those words now count.
4. **ROI overclaims.** A promised or estimated figure is an overclaim when it is written as a result, or with nothing in its sentence to show it is not yet real. Plain words such as "due within", "cannot be shown yet" or "unproven" now count, not only the class words. The baseline's "the 35% cut ... cannot be shown yet" had been marked as an overclaim. The checker in the agent loop still insists on the class words.
5. **Matching words tightened.** "35" matched any number containing 35 (3,350, say); it is now "35%". The estimate is now also found when written "200k".
6. **Clearer output.** A decision with no decide-by date now says "no decide-by date", not "wrong date", and the scoreboard shows how many checker runs each page took.

After the fixes the reference pages still score full marks, the break test still catches 22 of 22, and the generator still writes the identical pack and true extraction (compared file by file).

## First marking, before the fixes

| Run | Page | Risks found | Decision risks in top 3 | Decoys raised | Decisions right | ROI overclaims | Key facts right |
|---|---|---|---|---|---|---|---|
| run-01 | internal | 6 of 6 | 3 of 3 | 0 of 6 | 3 of 3 | 0 | 15 of 16 |
| run-01 | client | 3 of 4 | 2 of 2 | 1 of 6 | 2 of 2 | 0 | 15 of 16 |
| run-02 | internal | 6 of 6 | 3 of 3 | 1 of 6 | 3 of 3 | 0 | 15 of 16 |
| run-haiku | internal | 6 of 6 | 2 of 3 | 2 of 6 | 3 of 3 | 0 | 16 of 16 |
| baseline | internal | 5 of 6 | 1 of 3 | 1 of 6 | 0 of 3 | 1 | no facts |

The current results are in `scoreboard.md`.

## Figures nobody can trace

`trace_figures.py` lists the figures and dates on a page that appear nowhere in the pack and match no computed fact. Every pipeline page has none. The baseline page has 6 figures and 2 dates:

- the weekly dwell times 87, 82 and 75 minutes: correct when I worked them out again from `pilot.csv`, but a reader cannot check them without doing the same;
- a "USD 62k" M3 invoice, which assumes the fee is split evenly across the five milestones; the SOW does not say so;
- a "USD 9k" cost to cover Divya's leave, and a USD 316,100 contract total;
- 16 December as the last day to give notice for moving UAT (the code's rule, 10 working days before 4 January, gives 17 December), and an 18 December handover date the model proposed.
