# Week-1 review and what week 2 did about it

**Week-1 score: 93 / 100** (first submission 42; the judge-driven fixes D-050 to D-060 took it to 93).

Where the 7 points went:

1. **The default reader is shallow.** The keyword reader (the default) read "confused" and "swollen" weakly:
   neither word is a known symptom, so the agent only says "Reply not understood".
2. **No hands-on spike of a second framework.** We compared LangGraph with a hand-written loop (D-044) and
   argued against CrewAI and the OpenAI Agents SDK on paper (D-036), but never built the Q&A in one.
3. **Tool choice was exercised on one question only.** The model chose tools in the family Q&A (D-043), but
   the live evidence was a single question, with no golden set and no handling of a bad tool call or a
   cut-off reply.

## Top 3 issues this week, and what was done

### 1. Tool choice exercised on one question only — done

- **D-075**: a family Q&A golden set (`evals/qa_golden.json`): which tools must be called and which facts
  must and must not be stated, including a question no tool can answer and a request for dose advice. Live
  9/9 at the time.
- **D-062, D-063, D-064**: only a normal end of turn is an answer (a cut-off, refusal, error or the step
  limit ends as an honest "stopped" run); a failed tool call goes back to the model with `is_error`; rate
  limits are retried in one place.
- **D-072, D-077**: the answer is checked in code before it reaches the family (no dose advice, no
  diagnosis).
- **D-076**: tool calls are recorded in the eval, and `python -m sukhamano trace` summarises each run.
- **This change (`h2/evals2`)**: the Q&A set grew to 12 (two tools in one question, a nonsense question, a
  day with no record); every failure gets a category (`wrong_tool`, `bad_arguments`, `gave_up_early`,
  `looped`, `hallucinated`, plus `blocked_not_sent`); each case runs on a fresh demo week so the family's
  daily cap cannot hide an answer. Live: 11/12, the one failure an expectation bug (see `FAILURES.md`);
  12/12 in the later runs, including the final one after the week-2 judge fixes.
- **After the week-2 judge (D-099)**: a guard-blocked answer is its own outcome (`guarded`) and never
  passes; if the model's own answer was correct, the case fails as `guard_false_positive`.

### 2. The default keyword reader is shallow — partly done

- **D-065**: the model reader falls back to keywords on any cut-off reply, so a model reply is either whole
  or not used.
- **This change**: the review's two words are now golden cases (`confused-not-all-good`,
  `swollen-not-all-good`, source `week1-review`). Both readers decide follow up (safe); the model reader names
  the symptom (`general_unwell`), the keyword reader still says "not understood". Building the set also found
  a new keyword miss, "tabiyat theek nahi hai" read as all good (`FAILURES.md`).
- **Not done**: the default reader is still keywords. The plan from the talk track stands: the model reader
  by default when a backend is available, keywords as the offline fallback and red-flag safety net. The
  golden set now shows both readers agree on all 45 decisions (final run: 45/45 each, 42 model calls), which
  is the evidence that switch needs. The week-2 judge added two reader fixes (D-101): "can't keep water
  down" is a red flag, and replies that try to instruct the agent are read as unclear.

### 3. No hands-on spike of a second framework — not done

- **D-061** wrote the harness design down (`HARNESS.md`), including the parts deliberately left out, but
  no row from D-061 to D-078 and no commit on this branch builds the Q&A in a second framework. The only
  hands-on comparison is still LangGraph against the hand-written loop (D-044; the eval runs both with
  `--loop graph|raw`).
- **Next**: the same 12-question Q&A set run through the OpenAI Agents SDK, scored by the same
  `check_qa` and categories, so the comparison is on numbers, not on paper.
