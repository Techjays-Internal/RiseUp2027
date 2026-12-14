# Pilot attempt 5

Compiler `gemma-claims-5`, reference `pilot-ref-2`, model `gemma4-e4b-8k`, live run.

Run after the [CP2 review](../../../../progress.md#cp2-review-2026-12-18).
The question the model is asked is the one of attempt 4. Three rules in
code changed:

1. **Where a quote is cited.** It may not begin or end inside a word or
   a number, and when it stands in several places it is cited at the
   place whose heading holds what the claim names. A claim that does not
   tell the places apart is dropped.
2. **A claim's id keeps the signs of its sentence.** "$100" and "-$100"
   from one mail are two claims.
3. **A critical fact counts only through a claim judged supported.**

| Check | Count | Share | Bar |
|---|---|---|---|
| Critical facts recovered, each by a supported claim | 17 of 19 | 89% | 80% |
| Claims supported by their mail | 51 of 52 | 98% | 90% |
| Claims with valid references, the place included | 52 of 52 | 100% | 100% |
| Leaks of later mail | 0 | | 0 |
| Mails that failed | 0 of 20 | | 0 |

All four bars are met. The same two things keep this provisional:

1. The expected facts were written by a model (Claude), not reviewed by the owner.
2. "Supported" is my own reading, in `supported.json`. 44 of the 52
   claims have the same sentence, kind and source span as a claim I
   judged in attempt 4, and take that verdict. I read the other 8
   against their mail for this attempt.

What changed against attempt 4 in the claims:

- The claim about contract 1250-08 in `m-0c36349fa2` is now cited at
  body 195 to 273, under the heading "1250-08 (35,679 Dth/d):". In
  attempt 4 it was cited at 91 to 169, under "1250-05".
- No proposal was dropped: none of the 52 quotes was cut or ambiguous.
- Seven other claims differ in wording or in where the quote starts.
  The model does not give the same answer twice.

Missed critical facts, the same two as in attempt 4:

- p05-1: "Ed wants out of the agency deal". The claim kept from that mail is only his question about what happens if the service stops.
- p12-1: the 35,679 Dth/d of contract 1250-08. The claim names the contract and the zeroed nomination, not the volume.

The one unsupported claim is the one of attempt 4: a table entry written
as (15930), a negative, is stated as a plain volume of 15930.

Model use: 22 requests for 20 mails.
