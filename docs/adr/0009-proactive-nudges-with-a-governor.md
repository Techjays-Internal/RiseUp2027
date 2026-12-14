# 0009. Proactive nudges decided by rules, limited by a governor

- **Status:** Accepted
- **Date:** 2026-12-04
- **Implemented in:** the uplift (`forkcast/nudges.py`, wired up in `forkcast/server.py` and
  `forkcast/observer.py`)

## Context

Health apps wait to be opened, so long gaps without food or water go unnoticed. Forkcast should
speak first when it matters, and the blueprint (section 7) lists three nudges: a meal gap, an
after-meal check-in, and water pace. The biggest risk is nagging: an assistant that interrupts
too often gets switched off. The blueprint's design rules apply:

1. Rules decide, the model only words.
2. Time is an input.
3. Silence is the default.
4. Ticks are idempotent: a late or repeated tick never produces a duplicate nudge.

## Decision

**Rules in plain code.** `due_nudges(snapshot, now) -> list[Nudge]` is a pure function.
`Nudge` is a frozen dataclass with `kind`, `key` (the dedupe key), `text` and `actions`. The
rules follow blueprint section 7.2:

| Nudge | Fires when | Quiet | Dedupe key | Actions |
|---|---|---|---|---|
| After-meal check-in (`checkin`) | 90 minutes to 3 hours after the last meal | | `checkin:{meal date}:{HHMM}` | `fine`, `bloated`, `tired`, `dismiss` |
| Meal gap (`meal_gap`) | More than 5 h since the later of the last meal and wake time | in the last hour before sleep | `meal_gap:{day}:{HHMM of the meal, or wake}` | `log_meal`, `dismiss` |
| Water pace (`water`) | At least one glass (250 ml) behind pace, and no water logged for 2 h (counted from wake when nothing is logged); pace is `goal × (t − wake) ÷ (sleep − wake)` | in the last hour before sleep | `water:{day}:{start hour of the 2-hour block}` | `log_water`, `dismiss` |

`{day}` is the date the waking day started, so a sleep time after midnight keeps the day
together. The check-in follows any logged meal, snacks included.

**Governor** (applied inside `due_nudges`):

- quiet outside the user's wake and sleep times (profile defaults 07:00 and 23:00);
- at most 6 nudges a day, of which at most 3 are water nudges;
- one nudge per dedupe key;
- no two nudges within 45 minutes;
- at most one nudge per check, the first due in the order of the table, so two never land
  together.

**Snapshot, not queries.** Rules read only `store.nudge_snapshot(user_id, now)`: the profile,
`last_meal_at`, `meals_today`, `water_ml_today`, `last_water_at`, and `nudges_today` (kind,
key, created time). They never touch the database or the clock themselves.

**Scheduler.** `NudgeScheduler(store, clock, interval_s=300)` runs inside the server process:
the FastAPI lifespan starts `run()` as a background task and cancels it on shutdown. Each
`tick()` walks `store.known_users()` (users with a profile row), computes due nudges and
stores them with `store.add_nudge(...)`, which returns `None` when the key already exists for
that user. That makes a late or repeated tick harmless. A failed check for one user is logged
and the tick goes on.

**Red flags pause nudges.** When the user mentions a red flag in a live session
([ADR 0010](0010-guardrails-in-code.md)), the session's observer calls
`scheduler.pause(user_id, now + 24 h)`, and ticks skip that user until then.

**Delivery.** Nudges are never pushed into a live Gemini session: with proactive audio on, the
model could reword or skip them, which would break rule 1. The web app fetches
`GET /api/nudges` (user id in the `X-Forkcast-User` header) every 60 seconds and when the tab
becomes visible, and shows each pending nudge as a card with its action buttons. If the user
allowed notifications (the page asks once, when they press Start), a nudge that arrives while
the tab is hidden also shows as a browser notification. A tap sends
`POST /api/nudges/{id}/reply` with the action, which must be one of that nudge's actions
(otherwise HTTP 400); `log_water` also logs 250 ml, and the other actions are only recorded.
The answer is stored on the nudge with `store.answer_nudge(...)`; water it logged is in the
next snapshot.

**Wording.** In this uplift the nudge text comes from fixed templates in `forkcast/nudges.py`,
written to the same copy rules as the agent (warm, short, never shaming, never medical
advice).

Not in this uplift (blueprint section 7, still open): merging two nudges due within
15 minutes (the one-per-check rule only keeps them apart), backoff after repeated dismissals,
model-written wording with a template fallback, notifications when the app is closed (Web
Push), and the blueprint's fasting window.

## Consequences

- Whether to nudge is deterministic and testable on a `FakeClock`: a scripted day can be
  replayed and every nudge checked for "fires when it should, never twice".
- A nudge reaches the user only while the page is open, and up to one tick interval
  (5 minutes) plus the page's poll interval (60 seconds) after it becomes due.
- Every user created through `POST /api/users` has a profile row, so the scheduler checks them
  from the start, whether or not they ever open a live session.
- The red-flag pause lives in the scheduler's memory, so a server restart lifts it early.
- The after-meal check-in answers (`fine`, `bloated`, `tired`) are stored on the nudge row;
  nothing reads them yet, and the Week 1 `symptoms` table stays empty.
- Without backoff, a user who keeps answering "Not now" still gets the capped number of
  nudges each day.
- Template wording is predictable but repetitive.

## Alternatives considered

| Option | Why not |
|---|---|
| Let the live model decide when to speak up | Needs an open live session all day, costs tokens, and puts the decision in the model (rule 1). |
| Push nudges into the live session as text | The model could reword or drop them. |
| One timer per user | More moving parts than one tick over all users, and harder to make idempotent. |
| Web Push when the app is closed | Parked in the blueprint; needs service workers and, on iPhone, a Home Screen install. |

## Revisit when

Users dismiss the same kind of nudge repeatedly (time for backoff), or nudges need to reach a
closed app.
