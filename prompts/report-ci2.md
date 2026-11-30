Task: update ../week-1/report.html in 6 places for CI level 2. Change nothing else.

Material (my words):

CI level 2 reached on 4 Dec. Branch QA/Bootcamp is in my QA repository (commit e2be832). I added the 5 secrets in GitHub, and BASE_URL was added as a repository variable. First run 47361398785, started by the push: 10 passed, 2 failed (introspection and Allow-share, the 2 known findings), 0 skipped, 0 flaky, the same as my local rehearsal. The 10 passed include the 2 login set-up steps and the 2 seed tests, so the smoke tests are 6 passed, 2 failed. The job shows green because it is non-blocking (continue-on-error), but the test step is red. Report checked: 0 trace or video files, 0 tokens, no Dev code.
Break-it: 5 of 6 API tests went red with a wrong value. The introspection break proved nothing because it was already red.

The 6 changes:

1. Section 2: "Level 1 CI" becomes "Level 2 CI: first real run in GitHub Actions".
2. Section 2: "6 of 6 API tests went red" becomes "5 of 6 API tests went red (introspection was already red)".
3. Section 3, GitHub Actions: "written, not run yet" becomes "first run done on 4 Dec, 6 passed, 2 failed on the known findings (10 with the set-up steps)".
4. Section 4: keep the Level 1 quote and add one line after it: "Afternoon: level 2 reached, first run 6 passed, 2 failed on the known findings (10 with the set-up steps); the job is green only because it is non-blocking."
5. Section 7, Request 2 (DM): "I created the branch in my own QA repository and added the secrets myself on 4 Dec. The DM's answer on the branch is still open."
6. Section 8, CI next step: "The dev lead approves before the run ever blocks a deploy. The workflow file goes to main so the Run workflow button appears. Do not run it at the same time as my main suite, because they share test accounts."

Rules: take numbers only from the material above. Do not change sections 5 and 6, and add nothing else.

Hand back: the report path and each changed line, before and after.
