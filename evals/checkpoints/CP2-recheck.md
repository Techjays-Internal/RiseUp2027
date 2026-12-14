# CP2 recheck: three findings, a new compiler version, a replacement snapshot

Marked READY by Claude on 2026-12-18. It answers the
[CP2 review](../../progress.md#cp2-review-2026-12-18). The first bundle,
[CP2.md](CP2.md), and its verdict stay as they were. Only Codex records
the verdict, in [progress.md](../../progress.md#codex-checkpoints).

The code under review is commit `addc77b` on `main` (the first review
was of `b596200`). The databases, the compile stores and `runs/` are
not in git, so review in this working tree.

Prompt to paste into Codex (from [tasks.md](../../tasks.md#codex-reviews)):

```text
Review CP2 for quality only per tasks.md. Check recall, support, provenance, corrections, conflicts and leakage. Record the verdict in progress.md.
```

## The short answer

| Finding | What was wrong | Now |
|---|---|---|
| Wrong contract cited | A quote was cited at the first place it stood, even inside a longer word or under another heading | Cited only where it stands whole, and at the place the claim names. A claim that does not tell the places apart is dropped |
| Opposite amounts collapse | Claim ids and the slice's repeat rule ignored signs: "$100" and "-$100" were one claim | Signs and separators are kept. Both amounts stay, in either order |
| Unsupported claims earn recall | A claim that said the opposite of its mail still counted as finding the fact | A fact counts only through a claim judged supported |

Because the first two change what is stored, the compiler is now
`gemma-claims-5`. The pilot was run again (attempt 5), and the same 500
mails were compiled and frozen again under the label `dev-500-v5`.

**What was preserved.** The reviewed snapshot `ms-9fae0eedbf19abe6`
(label `dev-500`), its manifest, its saved copy, its compile store and
pilot attempts 1 to 4 are untouched. `make snapshot-check LABEL=dev-500`
still reads it: the saved copy matches its digest, A1 and E1 get the
same 36 entries at 1,942 tokens. That check now ends with exit code 2,
on purpose: the new place check names the two claims of the finding.

## Run these

All need `make db`. Only the first needs the embedding model. None
needs the chat model.

| Command | What it shows |
|---|---|
| `make snapshot-check` | The new snapshot (now the default label): 14 checks, exit 0 |
| `make snapshot-check LABEL=dev-500` | The control: the reviewed snapshot fails on exactly the two claims of the finding, exit 2 |
| `make compile-check` | The `gemma-claims-5` store: 500 mails, 1,260 claims, 1,260 valid references |
| `cd backend && uv run python scripts/run_pilot.py score ../evals/pilot/attempts/20261217T195816Z` | Pilot attempt 5, rescored without a model |
| `cd backend && uv run python scripts/run_pilot.py score ../evals/pilot/attempts/20261217T172237Z` | Attempt 4 under today's checks: prints, and writes nothing into its folder |
| `cd backend && uv run pytest -q tests/unit/test_spans.py tests/unit/test_extraction.py tests/unit/test_memory.py tests/unit/test_pilot.py tests/unit/test_snapshots.py` | The focused tests below, fakes only |

## Finding 1: the place of a source

**Example.** Mail `m-0c36349fa2` lists two contracts. Under each
heading stands the same sentence:

```
1250-05 (2,017 Dth/d):
"jcollins" zeroed out the nom on 12/04/01 ...        <- body 91 to 169

1250-08 (35,679 Dth/d):
"jcollins" zeroed out the nom on 12/04/01 ...        <- body 195 to 273
```

The claim about 1250-08 was cited at 91 to 169, under 1250-05.

**The rule now** (`gathering/domain/spans.py`, used by
`application/extraction.py` when a claim is made and by
`domain/pilot.py` when a stored claim is checked):

1. A quote counts only where it stands whole: not inside a longer
   word, a longer number or an amount with a sign. "RTS1" is not found
   in "RTS12", "100" is not found in "-100".
2. When it stands whole in several places, code reads what is above
   each place, back to the place before it and at most 400 characters.
   The place wins whose reading holds the most of the numbers and ids
   the claim states, then the most of the names stored with the claim.
3. If no place wins, the claim is dropped (`ambiguous_quote`). The
   model is not asked again.

**The two claims of the finding, in the new snapshot:**

| Mail | Claim says | Reviewed snapshot | New snapshot |
|---|---|---|---|
| `m-0c36349fa2` | nom activity for 1250-08 | `c-40d506114fbf` at body 91 to 169, under "1250-05 (2,017 Dth/d):" | `c-f07fd7b93915` at body 195 to 273, under "1250-08 (35,679 Dth/d):" |
| `m-9ac44207af` | contract 125008 has rate schedule RTS1 | `c-8936a5b3b921` at body 259 to 278, inside "RTS12" of contract 125005 | `c-1d2dbd888c1e` at body 440 to 459, under "ENA Contract 125008" |

The spans are the ones Codex named. The claim about 1250-05 in the first
mail stays at 91 to 169, and "RTS12" of contract 125005 stays at 259 to
279.

**Over every stored claim.**

| | Reviewed, `gemma-claims-4` | New, `gemma-claims-5` |
|---|---|---|
| Claims | 1,286 | 1,260 |
| Quote stands whole in more than one place | 4 | 5 |
| Cited at the wrong place | 2 | 0 |
| Of those, cutting a word or number | 1 | 0 |

The new check is part of what makes a snapshot sound, so a snapshot
with a misplaced source cannot be frozen.

**In the recompile**, 3 proposals were dropped as ambiguous, all from
one mail (`m-5854138ba2`, a price table that appears twice). 144
proposals were dropped in all against 114 before. Most of the
difference is in the reasons the rule did not touch (text found only in
the quoted part 62 against 52, a number not in the mail 34 against 23).
The model does not give the same answer twice, and I did not separate
that from the rule's own effect.

**Tests** (`test_spans.py` 44, `test_extraction.py` 44):
`test_one_sentence_under_two_headings_is_cited_under_the_right_one`,
`test_a_fact_that_does_not_say_which_heading_is_dropped`,
`test_a_quote_that_only_stands_cut_is_not_found`,
`test_a_bare_amount_is_not_cited_inside_the_amount_with_a_sign`. The
fixtures are shaped like the two real mails.

## Finding 2: signs

**The rule now** (`gathering/domain/memory.py`): a claim's id and the
slice's repeat rule compare sentences with their signs and separators.
Only case and white space are ignored. Ids of `gemma-claims-1` to
`gemma-claims-4` are still made the old way, so the reviewed snapshot
still checks against its own ids.

**Codex's check, as tests:**

| Check | Test |
|---|---|
| "$100" and "-$100" in one mail: both kept, two ids | `test_extraction.py::test_a_plus_and_a_minus_amount_in_one_mail_are_both_kept` |
| The same pair from two mails: both reach the slice, in either arrival order | `test_memory.py::test_two_amounts_that_differ_in_their_sign_both_stay_in_either_order` |
| An exact repeat still collapses | `test_memory.py::test_the_exact_sentence_with_its_sign_is_still_a_repeat` |
| Other pairs: 1.5 and 15 percent, 35,465 and 35.465, (100) and 100, 5 and -5 | `test_memory.py::test_sentences_that_differ_in_a_sign_or_separator_are_not_repeats` |
| Earlier versions keep their ids | `test_memory.py::test_ids_of_the_earlier_compiler_versions_are_made_as_they_were` |

**In the real 500 mails** no two claims differ only in a sign or a
separator, in either snapshot. So the defect lost nothing in this data,
and the fix is shown on made-up pairs only. C2 still keeps both dates
and the change: its needed and its replaced mail are both in the slice
(places 1 and 9 of 64 matched).

## Finding 3: support and recall

**The rule now** (`gathering/domain/pilot.py`): once the claims of an
attempt are judged, a critical fact counts as recovered only through a
claim judged supported. A claim nobody judged counts as unsupported.
Another supported claim for the same fact still recovers it.

**Codex's check, as tests on the saved attempt 4:**

| Check | Result | Test |
|---|---|---|
| Attempt 4 as judged, the control | 17 of 19, 50 of 51 supported | `test_pilot.py::test_attempt_4_as_judged_keeps_its_17_of_19` |
| The decisions of p03-1 and p04-1 reversed and judged unsupported | 15 of 19 (79%), 48 of 51, pilot fails | `test_pilot.py::test_two_unsupported_decisions_fail_the_pilot` |
| Another supported claim recovers the fact | allowed | `test_pilot.py::test_another_supported_claim_may_recover_the_fact` |

The control also finds one invalid reference in attempt 4 now:
`c-40d506114fbf`, the misplaced claim of finding 1. So attempt 4, scored
with today's checks, has 50 of 51 valid references and does not pass.
Its saved `score.json` is left as it was reviewed.

## Pilot attempt 5

Folder: [evals/pilot/attempts/20261217T195816Z](../pilot/attempts/20261217T195816Z/NOTES.md).
Live Gemma, compiler `gemma-claims-5`, the same 20 mails, the same
question to the model.

| Check | Count | Bar |
|---|---|---|
| Critical facts recovered, each by a supported claim | 17 of 19 (89%) | 80% |
| Claims supported by their mail | 51 of 52 (98%) | 90% |
| Claims with valid references, the place included | 52 of 52 | 100% |
| Leaks of later mail | 0 | 0 |
| Mails that failed | 0 of 20 | 0 |

**Provisional, as before.** The expected facts and the support reading
are Claude's, not the owner's. 44 of the 52 claims have the same
sentence, kind and span as a claim judged in attempt 4 and take that
verdict. The other 8 were read against their mail for this attempt.

The claim about 1250-08 is cited at body 195 to 273 here too. The two
missed facts are the ones attempt 4 missed (p05-1, p12-1).

## The replacement snapshot

| | |
|---|---|
| Label, manifest | `dev-500-v5`, [evals/snapshots/dev-500-v5.json](../snapshots/dev-500-v5.json) |
| Snapshot id | `ms-009a107fbda4b79b` |
| Digest | `009a107fbda4b79b0a40b9904fbb86bacac0b27ccdef45464f3599ba8f913f1a` |
| Mails | 500, ids sha256 `ea2bf10f3e6954dca7e60b3d26a93d59fed681c152cf0b7d2cd1abff43bd3962`: the same as `dev-500` |
| Compiler | `gemma-claims-5` |
| Claims | 1,260 (947 state, 233 request, 58 commitment, 22 decision). 42 mails with no claim |
| Links, aliases | 4 replace, 0 withdraw. 24 aliases |
| Compile | 500 of 500 completed, 0 failed, 0 reused, 545 requests, 1,465.7 s, 2.93 s a mail. [Report](../compilation/20261217T195959Z-dev-500-v5.json) |

The plan `dev-500-v5.plan.json` was made with
`make snapshot-plan LABEL=dev-500-v5 SAME_AS=dev-500`: it takes the
members of the older plan and names the present compiler. The same 500
ids are checked by the digest above.

**`make snapshot-check`, 14 of 14 passed**
([report](../snapshots/dev-500-v5-check-20261217T203021Z.json)):

- Digest, saved copy, compile store and counts agree. 0 problems.
- In SQL: 1,260 of 1,260 spans are the text of their mail, every claim
  is dated as its source, no source is outside the snapshot.
- Search held to the snapshot: 850 hits by words and 850 by meaning
  over the 17 cases, 0 outside, 0 from the cutoff on, the trigger
  never found.
- Slices: 0 sources outside, 0 from the cutoff on, in order, within
  2,000 tokens, of claims that hold, with no repeat.
- A1 and E1 get the same slice: 37 entries, 1,982 tokens.
- Cutoffs: for all 17 cases, a memory that ends at the cutoff gives
  the same eligible claims and the same slice as the whole snapshot
  (769 later mails and 1,566 later claims removed in total, 0
  differences).

## Development observations, tracked apart

Not blockers. Codex asked to track selection and extraction losses
separately, so the snapshot check now prints, for each thing a case
needs, what the slice holds: of any claim from the needed mail, and of
a claim cited at the needed sentence. It is a measure, not a check.

| | A claim from the mail | A claim at the needed sentence |
|---|---|---|
| In the slice | 10 of 13 | 7 of 13 |
| Compiled, and not matched by the trigger's keys (selection) | 3 | 3: A2, H2, H4 |
| No such claim (extraction) | 0 | 3: C1's replaced mail, H3, H5 |

The numbers are the same on both snapshots.

- **H1, selection.** The claim at the needed sentence is the last
  entry that fits: place 38 of 38 kept, of 154 matched. It was the same
  on the reviewed snapshot, where the next decision, at place 39, was
  cut. One more token ahead of it and it is gone.
- **H5, extraction.** The needed mail has a claim in the slice, and no
  claim at the needed sentence. It is pilot fact p05-1, missed in
  attempts 4 and 5.
- No needed claim was cut by the allowance in this run. The slice ends
  at the first claim that does not fit, so this depends on the order.

These go to T10 (improvement on development cases), not into this
checkpoint.

The check was run several times in this session while the measure was
added. Every run of a label gave the same passes and failures. The
last report of each label is the one kept.

## Gates

`fnm exec --using=24 -- make check`, exit 0: ruff, pyright 0 errors,
import-linter, 770 tests passed with no skips (Postgres up), frontend
built, generated client unchanged.

Deliberate breaks of the three fixes, 10 of 10 caught by a test, then
restored: an unsupported claim recovers a fact, signs dropped in the
slice rule and in ids, a cut quote accepted, the first place taken, a
tie not refused, a sign ignored at the edge of a quote, words of a
shortened row ignored, the extractor taking the first place, a stored
place left unchecked.

## Not done here

- The owner has not reviewed the pilot's expected facts or the support
  reading. T03.2 and T03.4 stay unticked.
- The full mailbox is not compiled. T04.3 waits for CP2 PASS and the
  Friday rule.
- No arm has read a slice yet. T05.4 does that, after CP1 and CP2.
- Held-out cases stayed sealed.
