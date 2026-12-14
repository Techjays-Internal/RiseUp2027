## Summary

<!-- What changes and why, in a few sentences. Link the issue or ADR if there is one. -->

## Changes

<!-- The main changes, one line each. -->

-

## How it was tested

- [ ] `make check` passes (lint, Python tests, browser helper tests)
- [ ] New or changed behaviour has a test that failed before the change
- [ ] Tests stay offline: no network, no API keys, `FakeClock` instead of the real clock
- [ ] `make eval-offline` passes, if matching or nutrition code changed
- [ ] Tried live in Chrome or with `make e2e`, if the agent, the bridge or the web app changed (say what you saw below)
- [ ] Live evals run and the report is attached, if the baseline changed

<!-- Live run notes: model, what you said or showed, what Forkcast did. -->

## Privacy and safety checklist

- [ ] Camera frames and audio are not stored or logged anywhere
- [ ] Transcript text is logged only when `FORKCAST_LOG_TRANSCRIPTS=1`, and food names only at DEBUG
- [ ] No user id, key or token in a URL, a log line or an error message (logs use `user_ref(user_id)`)
- [ ] User ids are only ever issued by the server, never derived from a name
- [ ] Errors shown in the browser are generic
- [ ] Any new table with personal data has a `user_id` and is cleared by `delete_user_data`
- [ ] Calorie numbers still come from lookups, computed in code, as ranges
- [ ] New user-facing copy is warm and short, with no shaming words and no medical advice
- [ ] No new outside service, or an ADR explains it

## Docs

- [ ] `CHANGELOG.md` updated under `[Unreleased]`
- [ ] `docs/architecture.md` updated, if structure or a contract changed
- [ ] New ADR in `docs/adr/`, if this makes a decision someone could have made differently
- [ ] `docs/devlog.md` updated, if a live run taught us something
