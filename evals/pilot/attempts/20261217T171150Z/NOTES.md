# Pilot attempt 1

Compiler `gemma-claims-1`, reference `pilot-ref-1`, model `gemma4-e4b-8k`, live run.

- `score.json` here was written with reference `pilot-ref-1`. It counts
  critical recall as 17/19. One of those 17 is wrong: fact `p05-1`
  ("Ed wants out of the agency deal") was matched by a claim that only
  asks what happens if the service stops. The key words of `p05-1` were
  too loose ("stop" matched). The honest count is 16/19 = 84%.
- Reference `pilot-ref-2` tightens `p05-1`. Nothing else changed.
- `supported.json` is my reading of all 52 claims: 47 supported, 5 not
  (four misread one table, one names the wrong sender).

Weaknesses seen, which led to compiler `gemma-claims-2`:

1. Claim text left out the figure its quote holds (both E1 amounts).
2. No change link was made (C1 approval then refusal, C2 Thursday then Friday).
3. Keys held mail addresses as names, and words as contract ids.
4. Validity dates were used for the date something happened.
