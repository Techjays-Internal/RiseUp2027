# Reviewing cases and splitting them

A **case** is one trigger mail with an answer key: which earlier mail
must be known, which mail was replaced, which mail only looks related,
and whether a good brief names a gap or a conflict. The arms are graded
against that key. A wrong key grades the wrong thing, so a person has to
confirm each case.

There are two sets, and they are kept apart:

- **Development.** The 17 cases already seen (12 golden, 5 search-hard).
  Arms are built and tuned on these.
- **Held out.** New cases nobody tuning the arms has read. They are run
  once, at the end (task T10.4).

## Part 1: the 17 development cases

```
make review-sheet
```

writes [review/development.md](review/development.md). Each case shows
its goal, the trigger, every mail it names in full with the line that
matters, and under "A good brief must" exactly what the grader checks.

The owner ticks one box per case, in that file:

```
- [x] accept
- [ ] reject, because:
```

or

```
- [ ] accept
- [x] reject, because: m-1234 is not needed, the trigger says it itself
```

Running `make review-sheet` again rewrites everything except the ticks.
`make review-status` prints how many cases are accepted, rejected and
open.

A development case stays a development case whatever its mark: it has
been seen. A rejected one is fixed or dropped from scoring in T08.2. It
is never moved to the held-out set.

## Part 2: new cases

New cases are **sealed**: they live in [held_out/](held_out/README.md),
and the commands below print counts and fingerprints of them and
nothing else. No case id, no mail id, no text.

1. **Write candidates.** One case per line in
   `evals/held_out/candidates.jsonl`, in the format of
   `evals/cases.jsonl`. A case that is the same case as another with
   evidence withheld is named in `evals/held_out/variants.json`, as
   `{"its id": "the id of the case it varies"}`. Who writes the
   candidates is decided in T08.2. Whoever it is must not be the one
   tuning the arms, and must not paste them into a development prompt.
2. **`make review-new`** checks every candidate against the mailbox with
   the rules the development cases are held to: the trigger exists and
   `as_of` is its sent time, every named mail exists and was sent
   before it, every quote is in its mail word for word, and the
   expectations fit together. A candidate that breaks a rule is left
   out and listed in `evals/held_out/problems.txt`. The others go onto
   the sheet `evals/held_out/review.md`.
3. **The owner ticks** accept or reject per case in that sheet, as in
   part 1. Only accepted cases are used.
4. **`make review-split`** puts every accepted case into its split by
   the rule below. It writes the held-out set to
   `evals/held_out/cases.jsonl`, the new cases that turned out to belong
   to development to `evals/development_extra.jsonl`, and the record
   [splits.json](splits.json): counts, review status, how many cases
   test a gap, a conflict, replaced mail, mail to leave out or no
   lookup, and fingerprints. The record holds no held-out case id.
5. **`make review-status`** says whether the held-out file is still the
   one recorded.

## The split rule

Related cases go to the same split, whole groups at a time. Two cases
are related when one of these holds:

- one is a variant of the other,
- they have the same trigger,
- they share a decisive mail: the trigger of one, or a mail one names as
  needed or as replaced, is such a mail of the other,
- a decisive mail of one is in the same thread as a decisive mail of
  the other.

Being related carries over: if A is related to B and B to C, the three
are one group.

A group that holds a development case goes to development, all of it.
Every other group is held out.

Why the thread counts: a change made in development to get one thread
right would otherwise be measured again on a held-out case about the
same thread.

Mail a case names only as "looks related and is not" relates nothing.

The rule is `gathering/domain/splits.py`. Its tests
(`tests/unit/test_splits.py`, `test_case_review.py`,
`test_review_cases_script.py`) check on made-up cases that no group is
ever in both splits, that a held-out case shares no trigger, decisive
mail or thread with a development case, that the order of the cases
changes nothing, and that nothing of a new case is printed.

## Part 3: labels for the judge

A local model judges whether each claim of a brief is stated by the mail
it cites. To know how far to trust it, the owner labels a small sample
by the same rubric and the two are compared.

1. Open `evals/judge/labels.md`. It holds 18 claims, each with the mail
   it cites and three boxes. The rubric is at the top.
2. Tick one box per claim: `- [x] supported`, `partly` or `unsupported`.
3. Do not open `evals/judge/verdicts-*.json` or `origins.json` before
   you are done. The first holds the judge's answers, the second which
   run each claim comes from. The sheet shows neither on purpose.
4. Run `make judge-agreement`. It prints how many labels match and
   lists every claim where you and the judge differ.

`make judge-sheet` writes the sheet again and keeps your ticks. A
changed rubric gets a new version, and the labels are made again.

## What was done on 2026-12-18, and where it departs from the above

- **Who wrote the candidates.** Five model sessions that had not seen
  the arms, their prompts or their results. Each wrote its own file,
  `evals/held_out/candidates-<n>.jsonl`. `make review-new` reads every
  such file. With `SNAPSHOT=dev-500-v7` it also refuses a case that
  names mail outside that snapshot, because the arms can only find
  mail of it. 49 cases passed the checks.
- **A second reader, not the owner.** Three more sessions read each
  case against its mail and voted keep or drop
  (`evals/held_out/crosscheck-<n>.json`, reasons next to it). A case
  with a drop, or with no keep, is left out. 44 were kept.
- **Step 3 did not happen.** No person has ticked the sheet.
  `make review-split UNREVIEWED=1` splits the cases a person has not
  ticked (never a rejected one), and [splits.json](splits.json) says
  how many: `taken_without_a_persons_review`.
- **The split.** The rule below, unchanged. All 44 are held out: the
  writers were kept away from the threads of the development cases.
- **The seal was opened** by the one held-out run. See
  [held_out/README.md](held_out/README.md).

Why, and what it costs: DECISIONS.md, 2026-12-18.

## What this does not do yet

- No person has reviewed the 44 new cases or the 17 development cases.
- `evals/development_extra.jsonl` is empty: no new case turned out to
  be related to a development case.
