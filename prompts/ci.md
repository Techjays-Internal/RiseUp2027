**Task:** Create a Level 1 CI workflow for the Conduit smoke tests using the GitHub Actions template `ci/github-actions/smoke.yml`. Also create `ci/CI-PLAN.md`.

**Material:** Use the existing smoke tests and the information available in the project. DevOps has not answered the CI questions yet.

Mark every unknown answer as: **"Not known yet, asked DevOps on 30 Nov."**

**Rules:**
- Use GitHub Actions as a starting template only; do not claim it is confirmed by DevOps.
- Keep secrets by name only. Never include actual passwords, tokens, or secret values.
- Make the workflow non-blocking initially.
- Configure it for the branch `qa/smoke-tests`.
- Do not commit or push anything.
- Do not guess the CI environment, VPN access, secret storage, approver, or result location.
- Do not review the workflow or list its risks. I will review it.

**Hand back:**
1. The workflow file at `ci/github-actions/smoke.yml`.
2. The CI plan at `ci/CI-PLAN.md`.
3. A list of secret names that someone must add to the CI tool.
4. A list of questions still waiting for DevOps confirmation.
