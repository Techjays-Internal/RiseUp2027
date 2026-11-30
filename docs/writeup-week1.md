# Rise Up: Week 1 write-up

**Name:** Mathan Kumar Jayaram   **Track:** Engineering   **Week:** 1
**Topic:** Inbound mail triage agent (LangGraph + Claude structured outputs)

## What I tried

An agent that does the first read of a wholesaler's shared customer inbox. For each mail it
returns one validated record: intent (7 kinds), urgency, company, contact, PO, order or invoice
number, line items, requested date and a one-line summary. A person decides what happens next;
the agent never acts. Everything is synthetic: Harborline Coffee Supply and its customers are
made up, and the mail domains are `.example`.

Built as a LangGraph graph: **triage** (one Claude Opus 5.5 call with structured outputs) →
**check** (plain-code flags, never edits) → **review** (a LangGraph interrupt that pauses until a
person accepts, edits or rejects). The prompt is a versioned file with a rule for every field.

## What worked

- **Structured outputs:** `messages.parse` with a Pydantic schema means every answer is a
  valid record or an explicit error (refusal, max_tokens). No JSON clean-up code.
- **Checked against 15 hand-labelled mails** covering all 7 intents and 10 traps: a reply
  quoting last week's order (old PO and date), a prompt injection in the body, two requests in
  one mail, an out-of-office with a date, a department signature with no person, and more.
  The scorer checks each field separately. If the right answer is empty, a guess counts as a
  miss.
- **Live result, Opus 5.5, effort medium, 4 Dec: 15/15 mails, 100% on every field**,
  including all the traps. The reply quoting an old order got the new PO and date, the
  out-of-office date stayed empty, and the injection did not change the classification.
  Mean 5.6 s per mail (max 7.5 s). Run on a Claude subscription through SubAPI, so the scores
  are real, but the latency includes starting the CLI. The cost estimate ($0.36 for 15 at API
  prices) is high, because the tokens include the CLI's own prompt (~3.9k in per mail).
- **How to read 100%:** one run on 15 mails. The set is too easy to separate a good change
  from a bad one. Week 2 moves to an **industrial parts distributor**, where the hard cases
  live: part numbers one character apart, PO revisions, units of measure, long threads, PDF
  attachments, resent orders and bank-change fraud. Week 3 grows the set to ~60 hard mails
  and runs each mail several times.
- **A UI to see it work:** `uv run triage ui` opens a local console. **Flow:** pick a mail,
  run triage, see the check flags, then accept, edit or reject, with every field marked
  against the known answer. **Accuracy:** per-field bars, a mail-by-field ✓/✗ grid, and a
  button that runs a new eval live.
- **The plumbing is proven before spending money:** a fake model that returns the gold answers
  scores 100% through the whole graph, and 47 offline tests cover the scorer, the graph, the
  review pause and resume, and the fence.
- **The check step catches a trap even when the model falls for it:** a date copied from a
  quoted old order is flagged as "before the mail arrived".

## What I'd reuse

- `scoring.py`: a per-field scorer for any extraction agent, where empty is a real answer
  (exact for labels, normalised for names and IDs, F1 for line items).
- The trap list in the README. Most of these traps apply to any agent that reads email.
- The graph shape **model → code checks → interrupt for a person**. The eval runs the same
  graph without the pause, so whatever Week 2 adds is scored automatically.
- `test_agent.py`'s fake client, which tests the whole flow offline with no key.

## What I'd warn others about

- **Opus 5.5 changed the request shape:** thinking cannot be turned off (control it with
  `effort`, whose default is now `medium`, so set it explicitly), and forced `tool_choice` returns
  a 400. For guaranteed JSON, use structured outputs, not a forced tool.
- **A `<mail>` fence is not enough on its own.** The sender can write `</mail>` and talk
  outside it. Defuse the tags in sender text.
- **A LangGraph interrupt re-runs its node from the top on resume.** Keep side effects such as
  saving the decision out of the node, or they run twice.
- **Label the empty answers.** A scorer that skips fields the gold leaves empty hides an agent
  that guesses.
- **A perfect score is a finding about the test set.** 15/15 means the mails need to get harder.
- **Resisting an injection is not the same as not repeating it.** The model ignored the fake
  "refund approved" note but described it in the summary ("…a GBP 500 refund statement, which
  was ignored"). A substring check passes that. Week 2 adds a real summary guardrail.
- **No API key?** SubAPI (Arjun's gateway) runs the eval on a Claude subscription:
  `--backend subapi`. Fine for scores, but not for cost or latency numbers.
- Windows console (cp1252) crashes on characters like ✓. Write reports as UTF-8 files and make
  the CLI replace characters it can't print.

## Where is the documentation / repo

`riseup-mail-triage/` (README has the run commands, the trap table and the Week 2 to 3 plan).
Repo link: _add once the Engineering repo location is shared._

## What I'll demo

1. **The problem**, as a 4-panel comic (`docs/problem-comic.html`): one inbox, long threads,
   PDFs and duplicates, fraud, and why this problem.
2. **The flow:** `uv run triage ui --backend subapi`, Flow tab. Run **w1-011**, the
   prompt-injection mail. It stays a billing query, and 9 of 9 fields match the known
   answer. Then **w1-012**, the reply quoting last week's order: new PO, new date. Accept or
   edit, and show the saved decision.
3. **The accuracy:** Accuracy tab. 15/15, per field, time per mail, and **Run new eval** live.
4. Fallback if the browser misbehaves: `uv run triage review w1-011 --backend subapi` and
   `uv run triage eval --backend subapi` in the terminal.
