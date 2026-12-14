# Contributing to Forkcast

Thanks for helping. Forkcast is a small project with a few firm rules: tests come first, the
model never supplies calorie numbers, and personal data stays private by default. This guide
covers setup, the daily commands, the workflow, and how to extend the agent safely.

- Architecture: [docs/architecture.md](docs/architecture.md)
- Why things are the way they are: [docs/adr/](docs/adr/README.md)
- What happened so far: [docs/devlog.md](docs/devlog.md)
- Security reports: [SECURITY.md](SECURITY.md), not public issues

## Setup

You need:

- Python 3.12 or 3.13 (`requires-python = ">=3.12,<3.14"`)
- [uv](https://docs.astral.sh/uv/)
- Node.js 22 for the browser helper tests (CI uses 22; `node --test` with a glob needs 21+)
- Chrome, for live sessions and the end-to-end test (which also needs Playwright:
  `cd e2e && npm install`)
- For live sessions only: a Gemini API key from Google AI Studio. A FoodData Central key from
  api.data.gov is optional but recommended; the shared `DEMO_KEY` ran out after about 30
  lookups an hour in our runs.

```bash
make setup        # uv sync: creates .venv with the pinned dependencies
make test         # offline tests: no keys, no network
```

For a live session, put your keys in a `.env` file in the project root (it is git-ignored and
must never be committed):

```bash
GEMINI_API_KEY=...
FDC_API_KEY=...
```

Then `make run` and open <http://localhost:8000> in Chrome. Every setting is listed in
[docs/architecture.md, Configuration](docs/architecture.md#9-configuration).

## Commands

Run `make help` for the list. CI runs the equivalent of `make check`.

| Command | What it does |
|---|---|
| `make setup` | Install the Python dependencies with uv |
| `make run` | Start the server on <http://localhost:8000> |
| `make test` | `test-py` and `test-web` |
| `make test-py` | Python tests (`uv run pytest -q`): offline, no API keys |
| `make test-web` | Browser helper tests (`node --test "tests/web/*.test.mjs"`) |
| `make lint` | `ruff check` and `ruff format --check` |
| `make format` | Fix lint issues and format the code |
| `make cov` | Python tests with a coverage report |
| `make check` | `lint` and `test`: run this before you push |
| `make eval-offline` | Offline evals: the FoodData Central matching golden set; no keys needed |
| `make eval` | Every eval suite, including the live-model ones (needs `GEMINI_API_KEY`) |
| `make eval-plates` | Generate the synthetic plate photos for the recognition eval (needs a `GEMINI_API_KEY` with image-model quota, which the free tier does not have) |
| `make e2e` | Live end-to-end smoke test in headless Chrome with fake media devices, against the real live model (needs `GEMINI_API_KEY` and Playwright) |
| `make screenshots` | Re-take the README screenshots in `docs/images/` from a live session (same needs as `make e2e`) |

CI (`.github/workflows/ci.yml` on `main`; `ci/github-actions.yml` on a submission snapshot) runs lint, the Python tests with a coverage gate of 85 %, and
the Node tests on every pull request and every push to `main`. The offline `matching` eval runs
inside the Python tests (`tests/test_evals_offline.py`) and fails them if it drops below its
baseline.

`make e2e` starts its own server on port 8011 (`E2E_PORT`) with a throwaway database and runs
three flows (`E2E_FLOWS`, default `voice,meal,camera`): voice onboarding, a meal described by
voice, and a plate shown to the camera. The camera flow plays a plate photo (`E2E_PLATE`,
default `evals/data/plates/dal-rice-plate.jpg`) that is not in the repository yet, so until
plate photos exist run `E2E_FLOWS=voice,meal make e2e`.

## Workflow

1. **Branch** from `main` with a short descriptive name.
2. **Write the failing test first.** Run it and watch it fail for the reason you expect.
3. **Make it pass** with the simplest change, then tidy up with the tests green.
4. **Run `make check`.** Tests must stay offline:
   - no network: fake HTTP with `httpx.MockTransport`, fake ADK runners and bridges in
     `tests/test_live.py` and `tests/test_server.py`;
   - no API keys: tests build their own `Settings`, and none of them needs a key;
   - no real clock: use `FakeClock` from `forkcast/clock.py`.
5. **Try it live** if you touched the agent, the bridge or the web app, and say what you saw in
   the pull request. Live behaviour is the part tests cannot prove.
6. **Update the docs** that your change makes wrong: `CHANGELOG.md` under `[Unreleased]`,
   `docs/architecture.md` for structure or contracts, a new ADR for a decision someone could
   reasonably have made differently, `docs/devlog.md` for what a live run taught you.
7. **Open a pull request** using the template.

### Commit messages

[Conventional Commits](https://www.conventionalcommits.org/): `type: summary` in the
imperative, lower case, no trailing period. Use the body to say *why*.

| Type | For |
|---|---|
| `feat` | New behaviour a user or the agent can see |
| `fix` | A bug fix; say what was wrong |
| `docs` | Documentation only |
| `test` | Tests only |
| `refactor` | No behaviour change |
| `chore` | Tooling, CI, dependencies |

Examples from the history:

```text
fix: pick the FoodData Central result that is the same food
fix: run gemini-4-live on ADK's newer live protocol so the model sees camera frames
feat: make a silent or wrong mic visible
```

### Code rules

- **Time is an input.** Take a `Clock`; only `SystemClock` reads the wall clock. Store methods
  take timestamps from the caller.
- **The model sees, the database counts.** Calorie numbers come from `lookup_nutrition`
  results and are computed in code, as ranges. The model's only number is its fallback kcal
  per 100 g, used when the database has no match and always marked as an estimate
  ([ADR 0003](docs/adr/0003-the-model-sees-the-database-counts.md)).
- **One module owns each outside thing.** SQL lives in `forkcast/store.py`, FoodData Central
  calls in `forkcast/nutrition.py`, ADK internals in `forkcast/adk_compat.py`.
- **User-facing copy** is warm and short, never shaming ("bad", "cheat", "junk", "guilty" are
  banned) and never medical advice.
- `google-adk` stays pinned to `2.16.0` while `forkcast/adk_compat.py` exists. Upgrading it
  means re-running `tests/test_adk_compat.py` and a live session with the camera
  ([ADR 0002](docs/adr/0002-adk-compat-shim-and-adk-pin.md)).
- Ruff settings are in `pyproject.toml` (line length 110). `make format` fixes most findings.

## How to add a tool

Tools are plain async functions built in `make_tools(...)` in `forkcast/tools.py`. ADK turns
the function name, type hints and docstring into the declaration the model sees, so those are
part of the interface.

1. **Test first** in `tests/test_tools.py`, with `FakeClock`, `Store(":memory:")` and a stub
   nutrition client: the happy path, invalid input, and anything the tool must refuse.
2. **Write the function** inside `make_tools` so it closes over the store, the clock and the
   session's user:
   - type every parameter; use pydantic models and `Literal[...]` for structured or enumerated
     input;
   - write the docstring for the model: when to call it, what each argument means, what it
     returns (`Args:` and `Returns:` sections);
   - validate input and return `{"error": "..."}` with a short reason instead of raising, so
     the model can recover in conversation;
   - read time from the clock, never `datetime.now()`;
   - never take calorie amounts or totals from the model; price from the session's lookups.
3. **Return it** from `make_tools`. `build_agent` wraps every tool as BLOCKING, so the model
   waits for the result ([ADR 0004](docs/adr/0004-blocking-tools-and-one-plate-lookup.md)).
4. **Update the declaration tests** (`test_tool_declarations` and the BLOCKING check in
   `tests/test_agent.py`).
5. **Tell the model when to use it** in the instruction in `forkcast/agent.py`, and test the
   phrase you rely on.
6. If the user should see it, add its activity labels (`activityLabel`, `toolDoneLabel`) in
   `forkcast/web/ui.js`, and add it to `refreshesToday` if it changes today's log or the
   profile; test them in `tests/web/`.
7. If its result carries calorie ranges Forkcast may quote, add it to `_RANGE_TOOLS` in
   `forkcast/observer.py`, or the guardrail will flag the numbers. If it saves something about
   the user, add it to `MEMORY_TOOLS` there.
8. Add the tool to the module table in `docs/architecture.md`.

## How to add a nudge rule

Nudge rules live in `forkcast/nudges.py` and are pure functions of a store snapshot and the
current time ([ADR 0009](docs/adr/0009-proactive-nudges-with-a-governor.md)).

1. **Write a replay test** in `tests/test_nudges.py` on a `FakeClock`: the rule fires when it
   should, stays silent when it should (quiet hours, recent nudge, caps reached), and never
   fires twice for the same situation, even on a repeated or late tick.
2. **Read only the snapshot** from `store.nudge_snapshot(user_id, now)`. If the rule needs a
   fact the snapshot lacks, add it to the snapshot in `forkcast/store.py` with its own test,
   rather than querying from the rule.
3. **Choose a stable dedupe key** that names the situation, not the time it was noticed, as
   the existing rules do: `checkin:{meal date}:{HHMM}`, `meal_gap:{day}:{HHMM or wake}`,
   `water:{day}:{2-hour block}`. The store refuses a second nudge with the same key for the
   same user.
4. **Return a `Nudge`** with its `kind`, `key`, a short template `text` that follows the copy
   rules, and its `actions` (the reply buttons).
5. **Go through the governor.** Never bypass quiet hours, the daily caps or the 45-minute gap.
   Add the rule to the order in `due_nudges`: a check returns at most one nudge.
6. If a new action does something (as `log_water` logs 250 ml), handle it in
   `POST /api/nudges/{id}/reply` and test it there, and give it a button label in
   `forkcast/web/ui.js`.

## How to add an eval case

Evals live in `evals/` and run with `uv run python -m evals.run <suite>`
([ADR 0011](docs/adr/0011-evals.md)).

- **Matching (offline).** Record the FoodData Central search with
  `uv run python -m evals.record_fdc "<food>"` (it writes `evals/data/fdc_fixtures.json` and
  adds an unlabelled case), or reuse a recorded search for a new phrasing. Then label the case
  in `evals/data/matching_cases.json`: the acceptable descriptions in `expected`, or
  `"estimate"` when no result is the same food, and a one-line `why`. Every real mismatch seen
  in a live run belongs here. Run `make eval-offline`; it also runs in CI.
- **Policy (live).** Add a scripted conversation to `evals/data/policy_cases.json` with what
  must and must not happen in it (`expect`) and what a good answer does (`judge`). Run
  `uv run python -m evals.run policy --only <case id>` with a Gemini key.
- **Recognition (live).** Add a plate spec to `PLATE_SPECS` in `evals/make_plates.py`, using
  foods from recorded searches; its label (foods, grams, expected calorie range) is computed
  from them. Run `make eval-plates` (needs image-model quota), then
  `uv run python -m evals.run recognition`.
- **Baselines.** Change `evals/baseline.json` only on purpose, and commit the new report from
  `evals/reports/` in the same pull request so reviewers can see the difference.

Details: [evals/README.md](evals/README.md).

## Privacy rules

These are not style preferences. A pull request that breaks one will not be merged
([ADR 0006](docs/adr/0006-privacy-and-network-defaults.md)).

- **Never store or log camera frames or audio.** Not to disk, not to the database, not to the
  log, not "temporarily".
- **Never log transcript text** unless `FORKCAST_LOG_TRANSCRIPTS=1` is set. Log lengths and
  counts instead. Food names and other personal details go at DEBUG level at most.
- **User ids, keys and tokens never go in URLs, logs or error messages.** Send them in headers
  (or, on the WebSocket, in the `hello`), and log `user_ref(user_id)` from `forkcast/ids.py`
  instead of an id. When a request fails, log the status code or exception class, not the
  exception text, which can contain the URL.
- **Only the server issues user ids.** Never derive one from a name or accept one the server
  did not issue ([ADR 0012](docs/adr/0012-server-issued-user-ids-and-no-secrets-in-urls.md)).
- **Errors shown to the browser are generic.** Log the detail on the server.
- **Every table with personal data has a `user_id`** and is cleared by
  `store.delete_user_data()`. Add a test for the deletion when you add a table.
- **Keep the defaults:** bind to `127.0.0.1`, trusted hosts only, same-origin WebSocket, access
  token required for any other bind address.
- **No new outside service** (API, analytics, model provider) without an ADR.
- **Test data is made up.** No real people's meals, photos or voices in fixtures.
- Never commit `.env` files or anything in `data/`.

## Reporting bugs and ideas

Use the issue templates: bug report, feature request, or eval regression. For anything that
could expose data or spend someone's API key, follow [SECURITY.md](SECURITY.md) instead.
