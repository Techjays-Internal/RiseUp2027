# Pilot attempt 4

Compiler `gemma-claims-4`, reference `pilot-ref-2`, model `gemma4-e4b-8k`, live run.

| Check | Count | Share | Bar |
|---|---|---|---|
| Critical facts recovered | 17 of 19 | 89% | 80% |
| Claims supported by their mail | 50 of 51 | 98% | 90% |
| Claims with valid references | 51 of 51 | 100% | 100% |
| Leaks of later mail | 0 | | 0 |
| Mails that failed | 0 of 20 | | 0 |

All four bars are met. Two things keep this provisional:

1. The expected facts were written by a model (Claude), not reviewed by the owner.
2. "Supported" is my own reading of the 51 claims, in `supported.json`. No second reader.

Missed critical facts:

- p05-1: "Ed wants out of the agency deal". The claim kept from that mail is only his question about what happens if the service stops.
- p12-1: the 35,679 Dth/d of contract 1250-08. The claim names the contract and the zeroed nomination, not the volume.

The one unsupported claim: a table entry written as (15930), a negative,
is stated as a plain volume of 15930.

Links: 1, and it is right. The refusal to pay Dominion replaces Ed's
earlier yes. The wire moved from Thursday to Friday was not linked: both
claims stay in view.

Model use: 22 requests, 20,892 input and 8,532 output tokens, 50.4 s of
model time for 20 mails (2.5 s a mail).
