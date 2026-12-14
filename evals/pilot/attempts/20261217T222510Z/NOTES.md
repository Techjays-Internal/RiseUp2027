# Pilot attempt 6

> Kept as a scored attempt. Ten minutes later two more rules were added
> for the same mistake, and the compiler became `gemma-claims-7`:
> see [attempt 7](../20261217T223618Z/NOTES.md). No snapshot was made
> under `gemma-claims-6`.

Compiler `gemma-claims-6`, reference `pilot-ref-2`, model `gemma4-e4b-8k`, live run.

Run after the [CP2 revalidation](../../../../progress.md#cp2-revalidation-2026-12-18).
The question the model is asked is the one of attempts 4 and 5. Two
rules in code changed, both about where a quote may be cited:

1. **A number is whole with its decimals and its sign.** "$5." is not a
   quote of "$5.50". "2110" is not a quote of "(2110)", which is how a
   ledger writes a negative amount. "08 (35,679 Dth/d):" is not a quote
   from inside the contract number "1250-08", also when that number
   starts its line.
2. **An amount and its opposite are two headings.** When one line
   stands under "-$100" and under "$100", a claim is cited under the
   amount with the sign it states. A name above one of the rows no
   longer decides between them.

| Check | Count | Share | Bar |
|---|---|---|---|
| Critical facts recovered, each by a supported claim | 17 of 19 | 89% | 80% |
| Claims supported by their mail | 51 of 52 | 98% | 90% |
| Claims with valid references, the place included | 52 of 52 | 100% | 100% |
| Leaks of later mail | 0 | | 0 |
| Mails that failed | 0 of 20 | | 0 |

All four bars are met. The same two things keep this provisional:

1. The expected facts were written by a model (Claude), not reviewed by the owner.
2. "Supported" is my own reading, in `supported.json`. I read no claim
   anew for this attempt: all 52 claims have the same sentence, kind and
   source span as a claim of attempt 5, and take its verdict. Label,
   validity and keys are the same too. Only the ids differ, because an
   id holds the compiler version.

What changed against attempt 5 in the claims: nothing. No proposal was
dropped. The new rules refuse none of the 52 quotes of this pilot. What
they refuse is shown on made-up mail and on copies of real mail in the
tests (`test_spans.py`, `test_pilot.py`).

Missed critical facts, the same two as in attempts 4 and 5:

- p05-1: "Ed wants out of the agency deal". The claim kept from that mail is only his question about what happens if the service stops.
- p12-1: the 35,679 Dth/d of contract 1250-08. The claim names the contract and the zeroed nomination, not the volume.

The one unsupported claim is the one of attempts 4 and 5,
`c-08f3c19fbc76`: a table entry written as (15930), a negative, is
stated as a plain volume of 15930. Its quote is the whole row, with the
parentheses, so the citation is sound and the sentence is wrong. The
new rules do not catch that, and are not meant to: see the note on
signs in words in [CP2-recheck-2.md](../../../checkpoints/CP2-recheck-2.md).

Model use: 22 requests for 20 mails, 20,892 input and 8,509 output tokens, 63.8 s.
