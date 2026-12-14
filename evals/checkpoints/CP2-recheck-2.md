# CP2 second recheck: whole numbers, signed headings, and why a sentence is absent

Marked READY by Claude on 2026-12-18. It answers the
[CP2 revalidation](../../progress.md#cp2-revalidation-2026-12-18). The
earlier bundles, [CP2.md](CP2.md) and [CP2-recheck.md](CP2-recheck.md),
and their verdicts stay as they were. Only Codex records the verdict, in
[progress.md](../../progress.md#codex-checkpoints).

The code under review is the commit named next to CP2 in
[progress.md](../../progress.md#resume-here). The databases, the compile
stores and `runs/` are not in git, so review in this working tree.

Prompt to paste into Codex (from [tasks.md](../../tasks.md#codex-reviews)):

```text
Review CP2 for quality only per tasks.md. Check recall, support, provenance, corrections, conflicts and leakage. Record the verdict in progress.md.
```

## The short answer

| Finding | What was wrong | Now |
|---|---|---|
| Opposite amounts cite the same row | Two rows, one under "-$100" and one under "$100". Figures were compared without signs, so a name above the first row decided for both claims | A figure the mail holds under both signs counts only under the sign the claim gives it. Each claim is cited at its own row, in either order. A stored citation under the other sign fails |
| Part of a number passes as a citation | "Fees are $5." from "Fees are $5.50.", the digits of "(2110)", and "08 (35,679 Dth/d):" from inside "1250-08" | A number is whole with its decimals, its sign and the parentheses of a ledger negative. All three are refused when a claim is made and when a stored claim is checked |
| The report misnames three absences | A claim that was replaced or had run out before the cutoff was called "not matched by the trigger's keys" | The report says replaced, withdrawn, run out, holds and not matched, or no claim. The two literal counts are kept apart from the reasons |

The first two change what the compiler keeps, so it has a new version,
`gemma-claims-7`. The pilot was run again and the same 500 mails were
compiled and frozen again under the label `dev-500-v7`.

**What was preserved.** Both reviewed snapshots, `ms-9fae0eedbf19abe6`
(`dev-500`) and `ms-009a107fbda4b79b` (`dev-500-v5`), their manifests,
saved copies and compile stores, and pilot attempts 1 to 5 are
untouched. Attempts 6 and 7 are new.

## Run these

All need `make db`. The snapshot checks need the embedding model. None
needs the chat model.

| Command | What it shows |
|---|---|
| `make snapshot-check` | The new snapshot `dev-500-v7` (now the default label): 14 checks, exit 0, and the reasons for each absent sentence |
| `make snapshot-check LABEL=dev-500-v5` | The control Codex asked for: on v5, C1 is told as replaced and H2 and H4 as run out. 14 checks, exit 0, the 17 digests of the review |
| `make snapshot-check LABEL=dev-500` | The first control: fails on exactly its two misplaced claims, exit 2 |
| `make compile-check` | The `gemma-claims-7` store |
| `cd backend && uv run python scripts/run_pilot.py score ../evals/pilot/attempts/20261217T223618Z` | Pilot attempt 7, rescored without a model |
| `cd backend && uv run pytest -q tests/unit/test_spans.py tests/unit/test_pilot.py tests/unit/test_memory.py tests/unit/test_extraction.py` | The focused tests below, fakes and the stored mailbox only |

## Finding 1: an amount and its opposite

**Example**, Codex's own. One mail, one line under two amounts:

```
Hi Sam,
-$100
Payment blocked        <- body 14 to 29

$100
Payment blocked        <- body 36 to 51
```

Two claims: "The $100 payment is blocked." and "The -$100 payment is
blocked.", both with the person Sam. Both were cited at 14 to 29.

**Why.** To choose between two places, code reads what stands above
each and counts the figures the claim names. It compared figures
without their signs, so both places held "100". The tie went to the
names, and "Sam" stands above the first row only.

**The rule now** (`gathering/domain/spans.py`, `choose`): a figure that
the mail holds under both signs is two figures. A place holds it for a
claim only under the sign the claim gives it. "-$100", "$-100" and
"($100)" are the negative of "$100". A figure the mail holds one way
only is the same figure however the claim writes it, so a contract
number in parentheses is not read as a negative number.

**Codex's check, as tests:**

| Check | Result | Test |
|---|---|---|
| Both orders through `extraction.check` | "$100" at 36 to 51 and "-$100" at 14 to 29. Rows reversed: 13 to 28 and 36 to 51. Nothing dropped, two ids | `test_pilot.py::test_opposite_amounts_are_each_cited_at_their_own_row` |
| The same claims through `pilot.claim_problems` | no problem | same test |
| Each claim stored at the row of the other | one problem each: "stands in more than one place, and the claim names another" | same test |
| A claim that names neither amount | dropped, `ambiguous_quote` | `test_pilot.py::test_a_claim_that_names_neither_amount_is_dropped_between_two_rows` |
| The contract-id control | still cited under its own heading | `test_extraction.py::test_one_sentence_under_two_headings_is_cited_under_the_right_one`, `test_spans.py::test_an_id_in_parentheses_is_not_a_negative_number` |
| The exact-repeat control | still one claim | `test_extraction.py::test_the_same_fact_proposed_twice_is_still_one_claim` |

**Two more ways to the same mistake**, which I found while testing the
fix on other ways to write that table. Both are closed.

| Layout | What happened | Test |
|---|---|---|
| The heading says "-$100.00", the claim says "-$100" | Figures were compared as strings of digits, "10000" and "100". Neither place held the claim's amount, and the name decided again | `test_spans.py::test_an_amount_is_the_same_amount_however_it_is_written` (five ways to write it) |
| The amount follows the quote on its line: "Payment blocked  -$100" | A place was read only up to the end of its quote, so the row below held the amount of the row above | `test_spans.py::test_an_amount_after_its_label_belongs_to_that_row` |

**A limit that stays.** Code assumes a heading stands above its rows,
or on the row. Where a mail puts it below, the wrong place can be
chosen, and code cannot see that.

## Finding 2: part of a number

| The mail writes | The quote was | Before | Now |
|---|---|---|---|
| `Fees are $5.50.` | `Fees are $5.` | accepted | refused |
| `The imblance was (2110)  as of Nov` (H3, `m-d662670fd4`, body 987 to 991) | `2110` | accepted, and the amount could be stated as positive | refused |
| `.3924 (15930)  Emporia Telescoped` (pilot p19, `m-80bc470560`, body 67 to 72) | `15930` | accepted | refused |
| `1250-08 (35,679 Dth/d):` at the start of a line (pilot p12, `m-0c36349fa2`, body 176 to 194) | `08 (35,679 Dth/d):` | accepted as text after a list number | refused |

**The rule now** (`spans.cuts`, used by `extraction.check` when a claim
is made and by `pilot.claim_problems` and the snapshot check when a
stored claim is checked): a number includes its decimals, the point it
begins with, its currency sign, its "-" or "+", and the parentheses
around a figure that stands alone in them. A number at the start of a
line is a list number only before a word, as in "5-How is it priced?".

**What stays a valid quote**, each with a test:

- `Fees are $5.50.` and `Fees are $5.50`, whole.
- `Fees are $5.` where the mail says "Fees are $5. Pay them.": a full
  stop that ends a sentence.
- `(2110)` and `The imblance was (2110)`, with the parentheses.
- `35,679 Dth/d` inside "(35,679 Dth/d)": the parentheses hold more
  than one figure, so they are not a sign.
- `How is it priced?` after "5-" at the start of a line, and `CES has
  left` after "12-": real list numbers.

**Tests.** `test_spans.py::test_a_quote_that_holds_part_of_a_number_has_no_place`
(21 cases) and `test_a_whole_number_with_its_point_and_its_sign_has_its_place`
(18 cases). `test_pilot.py::test_part_of_a_number_is_no_source_proposed_or_stored`
and `test_the_whole_number_is_a_source_proposed_and_stored` run both
doors, extraction and the check of a stored claim.
`test_pilot.py::test_the_places_the_review_named_are_no_source_in_the_real_mail`
uses the three stored mails at the positions Codex named.

**One choice to know about.** Every figure alone in parentheses counts
as whole, also "(713)" in a phone number. Code cannot tell a ledger
amount from another figure in parentheses by its form. Refusing a quote
costs one claim. Accepting it can turn an amount around.

## What the new rules do to stored claims

| Store | Claims | Refused by today's rules |
|---|---|---|
| `gemma-claims-4` (reviewed first) | 1,286 | 2: the two misplaced claims of the first review, as before |
| `gemma-claims-5` (reviewed second) | 1,260 | 0 |
| `gemma-claims-7` (new) | 1,277 | 0 |

So on these 500 mails the defects of findings 1 and 2 had put no wrong
citation into memory. The fix is shown on made-up mail and on the three
real places Codex named. In the live compile under `gemma-claims-7` no
proposal was dropped for quoting part of a number: none of the 15
quotes dropped as not found stands in its mail at all.

## Finding 3: why a needed sentence is not in the slice

**The mistake.** Memory first sets aside claims that no longer hold at
the cutoff, then compares the rest with the trigger's keys. The report
looked only at the result and called every stored claim that was not
matched "not matched by the keys". Three of them never came to the
keys.

**The report now** (`memory.fate`, printed by `make snapshot-check`).
On `dev-500-v5`, the snapshot Codex reviewed:

| Case | Mail | Reason now | Claim | Was reported as |
|---|---|---|---|---|
| A2 | `m-fcf735f9e9` | holds, and no key of the trigger finds it | `c-98de6d226851` | not matched (right) |
| C1, the replaced mail | `m-4a22f7ea36` | replaced before the cutoff by `c-bcc7f6b9e4bc` | `c-09723dfc6d55` | no claim |
| H2 | `m-c32e04c0ae` | run out before the cutoff: valid to 2001-12-31 | `c-2c74aa56b860` | not matched |
| H4 | `m-1b53682733` | run out before the cutoff: valid to 2002-03-31 | `c-ecfe71df880b` | not matched |
| H3 | `m-d662670fd4` | no claim at the needed sentence | | no claim (right) |
| H5 | `m-195e83c6b0` | no claim at the needed sentence | | no claim (right) |

These are Codex's three corrections, with its claim ids.

**C1.** The case needs a sentence that its mail only quotes: the
question that the mail answers with "Yes.". The compiler never cites
quoted text, so no claim can stand at that sentence. The report reads
the claims of the mail's own answer there and says so
(`claims_of_the_answer_to_it`).

**The literal counts stand, apart from the reasons.** On v5: a claim
from the needed mail is in the slice for 10 of 13, a claim cited at the
needed sentence for 7 of 13. Neither says what a writer was given. No
arm has read a slice yet.

**Nothing about eligibility changed.** With today's code, the 17 slice
digests of `dev-500-v5` are the ones of the submitted report and of
Codex's recheck: 17 of 17 the same
([report](../snapshots/dev-500-v5-check-20261217T230501Z.json), 14 of 14
checks, compared with the submitted
[report](../snapshots/dev-500-v5-check-20261217T203021Z.json)).

**What this says for the improvement work.** H2 and H4 are not lost by
the keys. The model gave a fact about letters received in 2001 an end
date of 2001-12-31, and a volume changed for March 2002 an end date of
2002-03-31. Memory then dropped both as run out, before the cases
needed them. That is a loss from validity dates. It goes to T10 as its
own category.

**Tests.** `test_memory.py::test_a_claim_that_no_longer_holds_is_not_called_a_missed_match`
(replaced, withdrawn, run out, holds and not matched, no claim, not yet
observed, and the order among them) and
`test_the_fate_of_a_mails_claims_in_a_slice`.

## The pilot, again

Same 20 mails, same expected facts (`pilot-ref-2`), live Gemma.

| Attempt | Compiler | Critical facts | Supported | Valid references | Leaks | Result |
|---|---|---|---|---|---|---|
| 5, reviewed | `gemma-claims-5` | 17 of 19 | 51 of 52 = 98% | 52 of 52 | 0 | pass |
| 6 | `gemma-claims-6`: findings 1 and 2 | 17 of 19 | 51 of 52 = 98% | 52 of 52 | 0 | pass |
| 7, [the one for this handoff](../pilot/attempts/20261217T223618Z/NOTES.md) | `gemma-claims-7`: plus the two more ways above | 17 of 19 = 89% | 46 of 50 = 92% | 50 of 50 | 0 | pass |

All provisional as before: the expected facts and the support reading
are mine, not the owner's. The two missed critical facts are p05-1 and
p12-1 in every attempt.

**Why there are two new attempts.** Attempt 6 ran under the first form
of the fix. Ten minutes later I found the two more ways to the mistake
of finding 1 and closed them. A changed rule needs a new version, so
attempt 6 is kept as it was scored and attempt 7 is the one that counts.
No snapshot was made under `gemma-claims-6`: I stopped its compile at
155 of 500 mails. That partial store is in `data/memory/gemma-claims-6/`
and feeds nothing.

**Support fell from 51 of 52 to 46 of 50, and the rules are not why.**
No proposal was dropped in either attempt. The model worded 15 sentences
differently than ten minutes before, with the same question and the same
settings. Attempt 6 was the other way round: all 52 claims equal to
attempt 5 in sentence, kind and place. In attempt 7, four of the new
wordings are the rows of one table (`m-80bc470560`, columns "k#",
"Volume", "Delivery Receipt"), where the model now calls the volume a
"delivery receipt". I judged those four unsupported. The other 11 I read
as supported. 35 verdicts are taken over from attempt 6 for the same
sentence, kind and place.

So one pilot run is one sample, and the support share moved by six
points between two runs. The bar is met in both, with less room in the
second.

## The new snapshot

| | |
|---|---|
| Label, id | `dev-500-v7`, `ms-15e02c6e2aabdc09` |
| Digest | `15e02c6e2aabdc090ff2fb25aab0cf77b81424f11402d56ba3c6d4b073db64f2` |
| Mails | The same 500: ids sha256 `ea2bf10f3e6954dca7e60b3d26a93d59fed681c152cf0b7d2cd1abff43bd3962`, as `dev-500` and `dev-500-v5` |
| Compiler, scope | `gemma-claims-7`, `owner` |
| Claims | 1,277 (962 state, 236 request, 58 commitment, 21 decision). 40 mails with no claim |
| Links, aliases | 6 replace, 0 withdraw. 20 aliases |
| Compile | 500 completed, 0 reused, 0 failed. 541 requests, 0 retries. 1,548.6 s, 3.09 s a mail. [Report](../compilation/20261217T223726Z-dev-500-v7.json) |
| Dropped by the checks | 125: 57 quoted text only, 26 a number the mail lacks, 21 repeats, 15 quote not found, 4 ambiguous place, 1 over the limit, 1 empty |
| Files | [manifest](../snapshots/dev-500-v7.json), [plan](../snapshots/dev-500-v7.plan.json), [check report](../snapshots/dev-500-v7-check-20261217T230426Z.json) |

`make snapshot-check`: **14 of 14 passed**, exit 0.

| Check | Result on `dev-500-v7` |
|---|---|
| Plan, digest, saved copy, compile store, counts | the same 500 mails, the frozen digest, 0 problems, no link open |
| Stored sources | 1,277 of 1,277 spans are the stored text, 0 misplaced, 0 cut. 5 quotes stand whole in more than one place, each cited at the place its claim names |
| Search held to the snapshot | 850 hits by words and 850 by meaning for the 17 cases, 0 outside, 0 from the cutoff on, never the trigger. Not held, the same searches find 1,081 outside |
| Slices | every one from snapshot mail before the cutoff, in order, within 2,000 tokens, no repeat |
| A1 and E1 | the same slice, 36 entries, 1,966 tokens |
| Historical comparison | a memory cut at each cutoff gives the same eligible claims and slice, 17 of 17, with 769 later mails and 1,598 later claims in play |
| Asked again, loaded elsewhere | same slices on new connections, and the saved copy loads into an empty database as the same snapshot |

**The 4 ambiguous drops** are price lines such as "4.069" and
"JUL 3.801" from two market reports, where the same text stands more
than once. The claim names nothing that tells the places apart, so it
is refused.

**Corrections and conflicts on v7.** C1: the later decision is in the
slice at place 3, and the approval it replaced is out. C2: the claim at
the needed sentence and the claim at the sentence it replaced are both
in the slice (places 3 and 10).

**The six links, read by me.**

| Newer claim | Replaces | My reading |
|---|---|---|
| `c-e6fb92078788`, Ed's decision that the Dominion payment is not made | 4 claims: his earlier "Yes." and three requests for that payment | right. This is C1's correction |
| `c-ac2caef27606`, the term of contract 125008 | `c-9a8e33bcd635`, that the contract exists | debatable: it restates the older claim and adds the term. Also made on `dev-500` |
| `c-8622f2f2651a`, a sale of Conger gas to TXU for 4/26 | `c-54510fd6c4e9`, a sale by Lone Star to TXU for 4/18 | **wrong**: two sales. The error Codex named on v5, made again |

Control, as Codex ran it on v5: with the wrong link taken away in
memory, 0 of 17 slice digests change. The same for the debatable one.

## Why a needed sentence is absent, on v7

Literal counts first: a claim from the needed mail is in the slice for
**10 of 13**, a claim cited at the needed sentence for **6 of 13**.
On v5 these were 10 and 7.

| Case | Mail | Reason | Claim |
|---|---|---|---|
| A2 | `m-fcf735f9e9` | holds, and no key of the trigger finds it | `c-18257b208f85` |
| C1, the replaced mail | `m-4a22f7ea36` | replaced before the cutoff by `c-e6fb92078788` | `c-aa06681481de` |
| H1 | `m-ede411130e` | matched, and cut by the allowance: place 39 of 151, the slice holds 37 | `c-d66ea5f49db9` |
| H2 | `m-c32e04c0ae` | run out before the cutoff: valid to 2001-12-31 | `c-0d31b576c72c` |
| H3 | `m-d662670fd4` | no claim at the needed sentence | |
| H4 | `m-1b53682733` | run out before the cutoff: valid to 2002-03-31 | `c-d1fdc43546c0` |
| H5 | `m-195e83c6b0` | no claim at the needed sentence | |

Six of the seven are the six of v5, with the same reasons. The model
gave H2 and H4 the same end dates again.

**H1 is new, and it is the one count that got worse.** Its mail gives
three claims with the same words in both snapshots:

| Claim of `m-ede411130e` | Tokens | Place on v5 | Place on v7 |
|---|---|---|---|
| "Enron will not supply MCV 2." (the needed one) | 31 | 38, the last that fits | 39, cut |
| "Enron will supply MCV 1." | 30 | 39, cut | 37, in |
| "Ed McMichael requests that notices be forwarded ..." | 45 | 40, cut | 38, the first that does not fit |

The allowance ends inside this mail on both snapshots. Claims of one
mail found the same way are ordered by claim id. An id is a hash, and it
changes with the compiler version, so which of the three fits is chance.
On v5 it was the needed one. On v7 it is the other decision. Codex noted
the edge on v5 ("keeps the needed decision at 38 and cuts the next
decision at 39").

This is a loss at selection, not at extraction or source checking, and
the span rules of this recheck play no part in it. I did not change the
order: that is T05.2, which Codex verified, and a new order would change
every slice. It goes to T10 with the other selection losses.

## Considered and not built: the sign in the sentence

A claim can quote "(15930)" whole and still say "a volume of 15930".
The citation is sound and the sentence is wrong. A rule could refuse a
sentence that gives a quoted figure another sign than its quote. I
measured it first:

| Where | Sentences that differ from their quote in a sign | Of those, wrong |
|---|---|---|
| The 1,260 claims of `dev-500-v5` | 2 | 0. "a negative balance of 96,000" for "(96,000)", "a deduction of $388,116.00" for "($388,116.00)" |
| Pilot attempts 4 to 6 | 1 | 1. "a volume of 15930" for "(15930)" |
| The 1,277 claims of `dev-500-v7` | 4 | 1. That same row again, `c-46fce96f0ff4`. The other three say "negative balance" or "deduction" |

The right ones say the sign in words. Code cannot tell that from a
sign that was lost, so the rule would drop true claims about negative
amounts. I left it out. So the new snapshot holds one claim whose
sentence lost a sign. Its citation is the whole row with the
parentheses. It is in none of the 17 development slices and no trigger
of the 17 matches it. `make snapshot-check` prints such claims as a
note for a reader (`spans.other_sign`). Whether a sentence says what
its mail says stays with the support reading (T03.4) and the judge
(T08.5).

## Gates

`fnm exec --using=24 -- make check`, exit 0: ruff, pyright 0 errors,
import-linter, 962 tests passed with no skips (Postgres up), frontend
built, generated client unchanged. 890 before this recheck.

Deliberate breaks of the new rules, one at a time in a copy of the
source, 24 of 24 caught by a test: a decimal cut at its point accepted,
a quote beginning at a separator or without the point that begins its
number, digits inside ledger parentheses accepted at either end, a
percent in parentheses not part of the figure, a list number before a
digit or a currency sign, a quote ending at a currency sign or at a
sign, signs ignored when a place is chosen, a sign counted for a figure
the mail holds one way, parentheses or a leading minus or "(-" not read
as negative, amounts compared as digit strings, a place read only to
the end of its quote, a place taking its line from the next place, a
stored place not checked for cuts, the sign note reading the sentence
only, and four breaks of the reasons (a claim that no longer holds
called not matched, the order among the reasons twice, a claim not yet
observed counted).

## Not done here

- The owner has not reviewed the pilot's expected facts or the support
  reading. T03.2 and T03.4 stay unticked.
- The full mailbox is not compiled. T04.3 waits for CP2 PASS and the
  Friday rule.
- No arm has read a slice yet. T05.4 does that, after CP2.
- The wrong link between two sales, which Codex named on v5, is a model
  error and not a rule. The model made it again on v7 (see the links
  above). It is tracked for T10.
- The order of two claims from one mail at the edge of the allowance
  was not changed (see H1 above). That is T05.2, which Codex verified,
  and a change would move every slice.
- Held-out cases stayed sealed.
