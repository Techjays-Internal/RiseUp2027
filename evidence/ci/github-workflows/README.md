# GitHub Actions workflows (not active)

ci.yml (offline checks: fmt, guard, checkov, policy self-test, validate, terraform test, offline plans) and deploy.yml
(OIDC plan role, reviewer approval, hash-checked apply). They live here, not in .github/workflows/, because there is no
private repository to run them in yet (evidence/ci/README.md), and GitHub refuses workflow files pushed without the
workflow token scope. To activate: move both back to .github/workflows/ in a private repository.
