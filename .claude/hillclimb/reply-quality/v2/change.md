Code fixes (not prompt): returns options carry their last day (`until`); the P3 message says "prepared, not a failure".

User decision after round 1 (2026-12-16): one prompt change can't clear the eval's noise, so fix the
two out-of-scope gaps the round-1 analyzer found instead.
- H-09: the case file never gave the return window, so the agent couldn't say how many days were left.
  `policy.evaluate` now records each allowed action's window; `returns/case.py` turns it into
  `Option.until` (delivery date + window, ISO).
- C-05 / K-04: a needs_confirmation result was described to customers as a failure ("didn't go
  through"). The P3 message now says it is prepared and not a failure; a second identical call in the
  same turn says "Already prepared in this turn ... don't call again".
Measured on the targeted cases only (H-09, C-05, K-04, W1-13, C-08) at 2 reps, paired with baseline.

Result (targeted cases, 2 reps, paired with baseline): reply_ok 5/10 -> 9/10, code_pass 7/10 -> 10/10.
H-09 now states the return-by date and days left in both reps. Not yet checked on the full set.
Note: change.patch is `git diff` against HEAD and includes earlier uncommitted work in these files.
