# Held-out cases: opened by run ho-53e8deb

This folder was sealed until the one held-out run. That run started on
2026-12-18 at 18:07 IST on commit `53e8deb` and closed at 18:46 IST:
nine steps, none crashed. Its record is
[../held_out_run.json](../held_out_run.json), its report is in
[EVALS.md](../../EVALS.md).

**The cases here are spent.** Do not tune anything on them, and do not
run them again as a held-out result: the runner refuses a second run
id and a repeated step. A change made after the run needs new held-out
cases, written and sealed the same way
([REVIEW_PROCESS.md](../REVIEW_PROCESS.md)).

| File | What it is |
|---|---|
| `cases.jsonl` | The 44 held-out cases, as run |
| `candidates-1.jsonl` to `candidates-5.jsonl` | The 49 cases as written, one file per writer |
| `crosscheck-1.json` to `crosscheck-3.json`, `*-reasons.md` | The second readers' votes, keep or drop, and one line of reason per case |
| `review.md` | The owner's review sheet for the new cases. No box is ticked |
| `problems.txt` | Cases the code checks refused. Empty: none was |
| `run-ho-53e8deb/` | What each step of the run printed |

Nobody who built or tuned the arms read a file of this folder before
the run closed. The writers and second readers were model sessions
that were given the mail and the case format, not the arms.
