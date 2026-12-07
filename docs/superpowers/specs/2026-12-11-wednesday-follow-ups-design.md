# Wednesday (week 2): save the investigation, ask follow-up questions — design

Date: 2026-12-11 · Branch: `week2-wednesday-context-state`

## Intent

Week 2, Wednesday is "manage context and state". The bootcamp task "persist state across turns
or sessions if your product needs it" is needed here: the user wants **follow-up questions on a
finished investigation**. After the report, an on-call engineer asks things like "why do you
think it's not the database?" or "check the worker logs after 12:00", possibly hours later, and
the agent answers from what it already found instead of starting from zero.

Loop detection (the other Wednesday build) is a **separate design**, done after this one.

## What is true today

- `run.py` runs one investigation and saves a **trace** (`traces/<incident>-<time>.json`): a summary
  for people (steps with result previews). It is not the conversation, so nothing can continue from it.
- PydanticAI loop (`incident_agent/agent.py`): `agent.run(..., message_history=...)` accepts earlier
  messages; `ModelMessagesTypeAdapter` turns them into JSON and back. `instructions` (the system
  prompt) are re-sent on every run, not stored in the history.
- Raw loop (`incident_agent/loop.py`): keeps a list of OpenAI-format message dicts, already JSON.
  Tool calls are echoed whole, so Gemini's `thought_signature` is in them.
- Old tool results are shortened before each model call (PydanticAI: `ProcessHistory`; raw: by round).
- A Gemini conversation can't be continued by Claude and vice versa (signatures, formats differ);
  the two loops' message formats differ too.

## Goals

1. `run.py <incident>` saves the investigation as a **session** after the run.
2. `run.py --continue <session-id> "<question>"` loads it, asks the question, answers, and saves the
   session again. Any number of follow-ups, at any time later.
3. Follow-ups can **call tools** again, with their own step cap (default 8 model calls) and every
   Tuesday guard (timeouts, retries, error messages), and they are traced and costed like a run.
4. Works in **both loops**. Continuing with a different backend, model or loop is refused with a
   clear message naming what the session was made with.
5. Tests with the fake model, no network; one real follow-up per backend for the write-up.
6. DECISIONS.md also records two Wednesday decisions that need no code: what goes in the system
   prompt vs what is fetched on demand, and how old steps are shortened.

## Non-goals

- An interactive `Follow-up>` prompt in the terminal (option A; can be added on top later).
- Sessions in the eval runner: evals don't save sessions and don't grade follow-ups this week.
- A database, multiple users, or sharing sessions.
- Summarising long sessions (beyond the shortening that already exists).

## Anti-goals

- Saved sessions in git: they contain log excerpts. `sessions/` is gitignored, like `traces/`.
- A follow-up that silently starts a fresh investigation (loses the earlier findings).
- A broken or mismatched session that crashes with a stack trace instead of a clear message.

## Approaches considered (user picked 1)

- **1. Save the whole conversation (picked).** The exact messages, old results already shortened.
  The answer has everything the agent knew. Larger files; tied to the backend + loop that made it.
- **2. Save a short summary** (report + what was checked) and seed a fresh conversation. Small and
  backend-free, but loses the detail behind the report, so the agent re-runs searches and answers
  less precisely: the opposite of why the user wants this.
- **Dropped:** a database (one local user; files are enough).

How the engineer asks (user picked B): one command per question, any time later,
`run.py --continue <id> "<question>"`. Option A (interactive prompt) is not built.

## The design

### Session on disk (`incident_agent/session.py`, new)

```
sessions/<session-id>/
  session.json     who made it and what happened in it
  messages.json    the conversation, in the loop's own format
```

`<session-id>` = `<incident folder name>-<YYYYmmdd-HHMMSS>` (same as the first trace's name).

`session.json`:
```json
{
  "id": "worker-hang-20261211-103000",
  "incident": "fixtures/incidents/worker-hang",
  "backend": "gemini", "model": "gemini-4-hydrogen", "loop": "pydantic",
  "created": "2026-12-11T10:30:00",
  "turns": [
    {"kind": "investigation", "question": "<report.txt or --report text>", "trace": "traces/worker-hang-20261211-103000.json",
     "cost_usd": 0.27, "stop_reason": "answered"},
    {"kind": "follow-up", "question": "why not the database?", "trace": "traces/worker-hang-20261211-103000-followup-1.json",
     "cost_usd": 0.03, "stop_reason": "answered"}
  ]
}
```

- `incident` is the fixture path as given on the command line, so `--continue` can rebuild the
  `Incident` for tool calls. If that folder is gone, `--continue` refuses with a clear message.
- `messages.json`: PydanticAI → `ModelMessagesTypeAdapter` JSON of `result.all_messages()`
  (or the captured messages when the report was forced); raw → the message list as JSON. The raw
  loop's list includes its system message; PydanticAI's doesn't (instructions are re-sent).
- Writes are atomic (write to a temp file in the same folder, then rename), so a crash never leaves a
  half-written session.

### Continuing (both loops)

`continue_session(session_dir, question, config, loop, max_steps=8) -> Trace`:
1. Load `session.json`; refuse (clear one-line error, exit code 2 in `run.py`) if backend, model or
   loop differ from the current `.env`, or the incident folder is missing.
2. Load the messages; append the follow-up as a user message, prefixed with a short instruction
   (`FOLLOW_UP_PROMPT`): answer this question about the investigation above; use what you already
   found first, call tools only for evidence you don't have; quote evidence as before; answer
   directly (no need to repeat the full report format unless asked).
3. Run the same loop (same tools, guards, harness settings, trace, cost) with `max_steps`; at the
   cap, one forced answer with tools off (`FOLLOW_UP_FINALISE_PROMPT`).
4. Save: the new full message list replaces `messages.json`; a turn is appended to `session.json`;
   the follow-up's trace goes to `traces/<session-id>-followup-<n>.json`.

**Decided after the builder check (builder's calls):**
- **Both loops answer follow-ups with today's system prompt and `system.md`.** PydanticAI re-sends
  `instructions` anyway; the raw loop replaces the saved system message on load. So both loops behave
  the same, and prompt changes this week apply to old sessions too. The session does not store the prompt.
- **A session is saved whenever the run returns a trace**, including a forced or empty report, so
  "why did you stop?" can be asked. If the saved messages end on a request with no reply (the forced
  report call failed), that last request is dropped before the follow-up is added. A run that raises
  (backend error) saves nothing, as today.
- **The raw loop adds the final report (normal or forced) to its messages** before saving; today it
  breaks out of the loop without it, so a raw session would not contain the report.
- **Paid calls:** the real run below is 2 investigations + 4 follow-ups (≈ $0.40 on Gemini); asked
  before running, as always.

Raw loop: the loaded tool results are treated as old (shortened like any result older than
`KEEP_FULL_ROUNDS`). PydanticAI: `ProcessHistory` already shortens old results on every request.

The trace of a follow-up has `kind: "follow-up"`, the session id and the question, so it reads on
its own.

### `run.py`

- `run.py <incident> [--report ...] [--max-steps N]`: as today, then saves the session and prints
  `Session saved: sessions/<id>  (ask a follow-up: run.py --continue <id> "your question")`.
- `run.py --continue <id> "<question>" [--max-steps N]` (default 8): prints the steps and the answer
  like a run, plus the cost of this follow-up and of the session so far.
- `<id>` may be the id or the folder path.

### `.gitignore`

Add `sessions/`.

## Tests (no network)

- Session save/load round trip for each loop's message format (including a Gemini-style tool call
  with `extra_content`, which must come back unchanged).
- A scripted run then a scripted follow-up, in each loop: the follow-up request sent to the model
  contains the earlier tool results and report, plus the question; the session ends with 2 turns.
- The follow-up can call a tool and answers; its step cap forces an answer.
- Mismatch refusals: other backend / model / loop, missing incident folder, missing session.
- Atomic write: a failure during save leaves the old files intact.
- `run.py` prints the session id and the continue hint (fake run).

## Real run (ask before running)

One investigation + 2 follow-ups on SubAPI and on Gemini (`worker-hang`; follow-ups: "why do you
think it's not a deploy?" and "check the worker logs after 2026-11-20 06:00"). Write up in
DECISIONS.md with the cost of follow-ups vs a fresh run.

## Left to the builder

- Exact wording of the two follow-up prompts, within the rules above.
- How each loop's `investigate` is split so that a run and a follow-up share code.
- Folder layout inside `incident_agent/` (new module vs additions).
