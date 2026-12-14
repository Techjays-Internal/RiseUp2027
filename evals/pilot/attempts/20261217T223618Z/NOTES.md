# Pilot attempt 7

Compiler `gemma-claims-7`, reference `pilot-ref-2`, model `gemma4-e4b-8k`, live run.

Run after the [CP2 revalidation](../../../../progress.md#cp2-revalidation-2026-12-18),
and a few minutes after attempt 6. The question the model is asked is
the one of attempts 4 to 6. The rules of attempt 6 about where a quote
may be cited hold, and two more were added before any snapshot was made:

1. **An amount is the same amount however it is written.** "$100.00"
   in a heading and "$100" in a claim are one figure, and "1.5" is not
   "15". Without this, a claim about "$100" found its amount at neither
   of two rows headed "-$100.00" and "$100.00", and a name decided.
2. **The rest of a line belongs to the place on it.** In a row such as
   "Payment blocked  -$100" the amount stands after the quote. Read
   only up to the end of the quote, the row below held the amount of
   the row above.

| Check | Count | Share | Bar |
|---|---|---|---|
| Critical facts recovered, each by a supported claim | 17 of 19 | 89% | 80% |
| Claims supported by their mail | 46 of 50 | 92% | 90% |
| Claims with valid references, the place included | 50 of 50 | 100% | 100% |
| Leaks of later mail | 0 | | 0 |
| Mails that failed | 0 of 20 | | 0 |

All four bars are met. The same two things keep this provisional:

1. The expected facts were written by a model (Claude), not reviewed by the owner.
2. "Supported" is my own reading, in `supported.json`. 35 of the 50
   claims have the same sentence, kind and source span as a claim of
   attempt 6 and take that verdict. I read the other 15 against their
   mail for this attempt.

**Support fell from 51 of 52 to 46 of 50, and the rules are not why.**
No proposal was dropped in this attempt, as in attempt 6. The model
worded 15 sentences differently than ten minutes before, with the same
question and the same settings. Four of them are the rows of one table
(`m-80bc470560`), whose columns are "k#", "Volume" and "Delivery
Receipt":

```
.3924 35930  Emporia Telescoped
```

Attempt 6 said "Contract k#.3924 has a volume of 35930 for Emporia
Telescoped". This attempt says "has a delivery receipt of 35930": the
volume is named after the next column. Contract, figure and points are
right, the relation is not, so I judged the four unsupported. One of
them is the row written as (15930). Its sentence keeps the parentheses
this time, where attempts 4 to 6 lost the sign.

So the pilot's support share moves by six points between two runs of
one compiler. One run is one sample. The 90% bar is met in both, with
less room in this one.

Two claims fewer than attempt 6: the model joined two pairs of
sentences into one claim each (`m-45e944e6f4`, `m-b4a7cf085b`).

Missed critical facts, the same two as in attempts 4 to 6:

- p05-1: "Ed wants out of the agency deal". The claim kept from that mail is only his question about what happens if the service stops.
- p12-1: the 35,679 Dth/d of contract 1250-08. The claim names the contract and the zeroed nomination, not the volume.

Model use: 22 requests for 20 mails, 20,903 input and 8,429 output tokens, 50.5 s.
