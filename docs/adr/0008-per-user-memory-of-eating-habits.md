# 0008. Per-user memory of eating habits

- **Status:** Accepted
- **Date:** 2026-12-04
- **Implemented in:** the uplift (`forkcast/store.py`, `forkcast/tools.py`, `forkcast/agent.py`,
  `forkcast/observer.py`, `forkcast/server.py`)
- **Amended by:** [ADR 0012](0012-server-issued-user-ids-and-no-secrets-in-urls.md), before the
  uplift merged: user ids are issued by the server, not derived from the name. The section
  below describes what was built.

## Context

In 0.1.0 there was one hard-coded user (`demo-user`), and the only context the model got was
today's meals. The author's decision 4: in voice mode Forkcast learns the user's eating
habits, and anything worth remembering goes into that user's memory and comes back in later
sessions.

Constraints:

- More than one person may try Forkcast on the same server, so data must be kept apart.
- Real accounts and authentication are a non-goal (blueprint section 2).
- Users must be able to see what Forkcast remembers about them and delete it.
- Tests run offline with no model.

## Decision

**Users.** The web app asks for a name and calls `POST /api/users`, which creates the profile
row and returns a random, server-issued id (`u-` and 24 hex characters). The app keeps
`{"id","name"}` in `localStorage` under `forkcast.user` and sends the id in the
`X-Forkcast-User` header on REST calls and in the `hello` that opens a live session. Only issued
ids of existing users are accepted: HTTP 400 or 404 on REST, close code 1008 on the WebSocket
([ADR 0012](0012-server-issued-user-ids-and-no-secrets-in-urls.md)).

**Storage** (`forkcast/store.py`). Every user table has a `user_id` column and every store
method takes `user_id` first.

- `profile`: `name`, `water_goal_ml` (default 2000), `wake_time` (default `07:00`),
  `sleep_time` (default `23:00`), `diet`, `allergies`.
- `memories`: `kind` (`habit`, `preference`, `allergy`, `goal`, `fact`), `text` (at most 200
  characters), `created_at`. The same text twice (ignoring case) is kept once.

**Tools** (`forkcast/tools.py`): `update_profile(...)`, `remember(text, kind)`,
`forget(memory_id)`.

**Learning.** The instruction (`forkcast/agent.py`) adds:

- voice-first onboarding for a new user, one question at a time: name, usual meal times, foods
  they enjoy or avoid, allergies, water goal; answers are saved with `update_profile` and
  `remember` as soon as they are heard, and Forkcast must not say it noted anything unless the
  call succeeded. A user is new while nothing has been learned about them: no memories, no
  diet and no allergies (`is_new_user`). Every user has a name from the moment they are
  created, so a name alone does not make them known;
- during normal chat, anything worth keeping (a habit, a preference, an allergy, a goal, a
  useful fact) is saved with `remember` as one short third-person sentence. Guesses are not
  saved, and neither are sensitive things (health conditions, weight, mood, religion) unless
  the user asks.

The prompt alone was not enough: a live run showed Forkcast saying "I've noted that" without
calling a tool. The session's observer (`forkcast/observer.py`) now watches each turn, and when
Forkcast claims to have noted, saved or remembered something but neither `remember` nor
`update_profile` was called in that turn, it sends the model a cue to make the call now (one of
the at most 4 correction cues a session gets, [ADR 0010](0010-guardrails-in-code.md)).

**Recall.** `build_agent(tools, settings, store, clock, user_id)` gives ADK an instruction
provider that composes the fixed rules, the user's profile, their 40 newest memories
(`MEMORY_LIMIT`; older ones stay in the store) with their ids, and today's summary.

**User control.** `GET /api/profile` returns the profile and every memory, and the web app
lists them with a delete button each; `DELETE /api/memories/{id}` deletes one (404 if it
belongs to someone else); `DELETE /api/data` deletes every row for the user, profile included.

### Why not ADK's memory service yet

ADK 2.16 ships `InMemoryMemoryService`, `SqliteMemoryService` and two Vertex AI services
(Memory Bank and RAG), used through the `load_memory` and `preload_memory` tools. We chose not
to use them for now (checked against the installed 2.16.0 source):

- The two local services ingest session events (`add_session_to_memory`,
  `add_events_to_memory`) and search them by keyword. Direct writes of a single fact
  (`add_memory`) are implemented only by the Vertex AI Memory Bank service. Using the local
  services means keeping conversation content, which our privacy default avoids
  ([ADR 0006](0006-privacy-and-network-defaults.md)). We want short, typed facts the model
  chose to save, not a searchable transcript.
- The interface has `search_memory` but no way to list everything stored for a user, and in
  2.16.0 only `InMemoryMemoryService` implements `delete_memory`. We need the user to see every
  memory and delete any one of them, and "delete my data" to clear everything in one place.
  Our own table makes each of these one SQL statement.
- `InMemoryMemoryService` is lost on restart; the Vertex AI services need a Google Cloud
  project and send the data off the laptop.
- A user has tens of memories, not thousands. Injecting them into the instruction (the 40
  newest) is simpler and more predictable than retrieval, and it is testable offline.

## Consequences

- What Forkcast knows about a user is a short list they can read and edit.
- The instruction grows with every memory, up to the 40 newest. That is fine for tens of
  entries; past 40 the oldest drop out of the prompt, and retrieval will be needed if a user
  collects hundreds.
- **The instruction is a snapshot taken when the live connection opens.** ADK 2.16 runs request
  preprocessing, which calls the instruction provider, once per `run_live` call. Within a
  session the model learns about new memories, profile changes and meals from tool results,
  not from a refreshed instruction. `GeminiLlmConnection.send_context_update()` could push a
  new instruction mid-session; it is not used yet.
- A user id is a bearer credential. It is random, so it cannot be guessed from a name, but
  anyone who holds it (and the access token, when one is set) can read and delete that user's
  data, and a user who loses it (cleared browser storage, another device) cannot get back to
  their data.
- The model decides what is worth remembering. A wrong or unwanted memory is fixed by asking
  Forkcast to forget it, or by deleting it through the API.

## Alternatives considered

| Option | Why not |
|---|---|
| ADK memory service with `preload_memory` | See above: the local services keep conversation content and cannot list or delete single memories; direct writes need Google Cloud. |
| Keep one demo user | Two people trying the demo would share a log and a memory. |
| Accounts with passwords | A non-goal; the access token gates the server ([ADR 0006](0006-privacy-and-network-defaults.md)). |
| Summarise each session into memory automatically | Keeps more than the user agreed to share and needs a model call after every session. |

## Revisit when

Memories per user outgrow the instruction, Forkcast moves to Google Cloud (where Memory Bank
becomes cheap to adopt), or mid-session context updates become necessary.
