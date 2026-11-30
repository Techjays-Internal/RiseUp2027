Task: make our CI workflow from ci/github-actions/smoke.yml for our project, and write ci/CI-PLAN.md.
Material: @../project-context/existing-ci/web-tests.yml (our existing LifeWink QA workflow) and these answers:
- Tool: GitHub Actions, in the QA repository.
- What starts a run: after a Dev deploy the developers post the changes in the team channel; I start the run by hand (workflow_dispatch). Also on push to the branch.
- Environment: Dev web app and APIs, reachable without VPN.
- Branch and folder: QA/Bootcamp, bootcamp/smoke-tests (waiting on the DM; keep them easy to change).
- Secrets (names only): TEST_USER, TEST_PASSWORD, TEST_USER_2, TEST_PASSWORD_2, COGNITO_CLIENT_ID. Who adds them: waiting on the DM.
- Who approves: the DM for the branch; the dev lead before it ever blocks a deploy.
- Where results go: the run's artifacts in GitHub Actions.
Rules:
- Secrets by name only, never a value. Non-blocking at first (continue-on-error: true). Node 24 (proven on my laptop).
- Never two runs at once: concurrency group lifewink-dev-smoke, cancel-in-progress false (shared Dev data).
- My choice on evidence: in CI make no traces and no video (set trace 'off' and video 'off' when CI is set). Upload the HTML report with failure screenshots only, plus last-run/results.json.
- Do not commit or push. Do not review it or list its risks: I review it.
Hand back: the workflow file, CI-PLAN.md, the list of secret names someone must add, and the playwright.config.ts lines you changed for CI.
