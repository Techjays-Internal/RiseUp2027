Agent states only what its own tool calls show; each act result (prepared / done / failed) spelled out.

Analyzer (train traces only): the commonest train reply_ok failure is the agent describing its own work
in ways no tool call in that turn supports: "I've checked again" with no new call (B-02 x2, W1-10),
"it didn't go through" for a second needs_confirmation (C-05), "couldn't prepare it" with no act call
(K-04), "on its way" for an order that was only created (W1-13). 6 of 68 train conversations, all
reply_ok fails: at most +8.8 points on train, realistic +6-7.

Change: a Facts rule that the agent's own actions are facts too, and CASE_CONFIRM_IN_CODE rewritten to
say what each act result means, that an offer must be prepared in the same turn, and what to do when the
yes-call still returns needs_confirmation (ready, not failed; ask again, don't hand over).
Expected regressions: low; watch for jargon ("prepared") reaching customers and colder replies in
pressure cases.

Out of scope, flagged for the user: H-09 needs the return window or a return-by date in
skills/returns/case.py; the P3 needs_confirmation message could say "this is not a failure".
Grader fix applied before this round: the judge now sees the store date (H-04 "today" was failing grounded).

Result (2026-12-16): test reply_ok 77.9% -> 80.9% (paired +2.9 +/- 13.7), train 86.8% -> 86.8%, test
code_pass 97.1% -> 91.2% (-5.9 +/- 9.0). status_honest fails 6 -> 9 (the targeted behavior did not
improve), clear_confirm 5 -> 1, reason_given 16 -> 11. REVERTED: no gain outside noise, guardrail worse.
