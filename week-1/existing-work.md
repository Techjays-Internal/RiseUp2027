# My existing automation on the project (tester's words, 4 Dec)

Context for my CI answer: this is not a first workflow. On LifeWink I already run a Playwright suite on Dev:
- Web UI tests (64) and API tests (38): contract, security, cross-account, create/change/delete with clean-up.
- A GitHub Actions workflow in our QA repo (branch QA/Web-2026): the API suite on every push and on demand, UI suites on demand, never two runs at once, the secret named only.
- Proof tools: a fault switch (5 faked faults) and a stability check (3 runs per defect before reporting); a token clean-up for evidence.
- Mobile: a Patrol regression suite and Maestro flows for the installed app.

Correction (4 Dec, my words): the API suite runs on every push to QA/Web-2026 and on demand. The UI suite (chromium, edge or firefox) runs only when I start it by hand. Each run does one suite, and two runs never overlap because they share Dev data. Traces and video are off in CI there too. The scrub step is only a safety net in case a trace is ever made. So both workflows follow the same rule: no tokens in the evidence.

The bootcamp workflow reuses that pattern for the smoke folder (copied to project-context/existing-ci/). My evidence choice for CI: no traces or video (a trace holds the login token, a video can show the Dev code); failure screenshots and results.json only.
