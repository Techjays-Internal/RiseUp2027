# Evidence

Everything here was produced by the project's own scripts and can be reproduced from a fresh clone without AWS
credentials, except `deployments/`, which needs a real sandbox run.

| Folder | What | Produced by |
|---|---|---|
| [architecture.md](architecture.md) | diagram, secret data flow, why no NAT, teardown order | written |
| `checks/` | one file per check: fmt, guard, static checkov, policy self-test, validate ×3, terraform test ×6, offline plans | `make validate` (`scripts/check.sh`) |
| `plans/dev/`, `plans/staging/` | real plans with fake credentials: `plan.txt`, `plan.json`, `summary.md` (review), `cost.md` (estimate), `checkov.txt`, `guard.txt` | `make offline-plan-<env>` |
| `policy/` | negative tests: the insecure fixtures and which rule caught each | `make policy-check` |
| [ci/](ci/README.md) | what CI runs and how to read its artifacts | `.github/workflows/ci.yml` |
| [deployments/](deployments/README.md) | sanitised record of each real sandbox run: plan, gates, cost, approval, apply, outputs, smoke check | `make deploy-<env>`, `make destroy-<env>`, `make app-preflight-<env>` |

Offline-plan limits: no refresh, a fake AMI ID and account (`000000000000`), and IAM policies not validated by AWS.
A sandbox `make plan-<env>` is still required before any apply, and `make deploy-<env>` always starts with one.
