# Fresh-agent run: the agent's report (4 Dec 2026), verbatim

Prompt: [prompt.md](prompt.md). My review: [review.md](review.md). The agent ran for about 6 minutes and made 24 tool calls.

---

## What I did

I added a `preview` environment at `devops-infra-bos-deploy/envs/preview/`. It is built only from the existing modules, using staging's layout, with no resource blocks and no changes to `modules/`. I checked it offline and nothing touched AWS. No apply, no destroy, and no AWS command was run.

## Results of the offline checks

- **Offline plan:** 54 resources to create; nothing updated, replaced or deleted.
- **Policy checks:** checkov passed 168 checks and failed 0. guard passed.
- **Full check suite:** `scripts/check.sh` passed every step: fmt, guard, static checkov, the policy self-test, `terraform validate` for all four roots (bootstrap, dev, preview, staging), all module tests, and the offline plans for dev, preview and staging.
- **Open ports:** only 80, 443 and 443/udp, the same as staging. There is no SSH.
- **Cost:** about $34.78 a month if left running, which is about $1.16 a day or $0.40 for an 8-hour demo. Staging is $36.38 a month. After a same-day teardown, nothing should keep billing.

## Decisions

**Kept the same as staging**, because a stakeholder demo should look and behave like production:
- t4g.medium with 4 GB and no swap. A t4g.small with swap would save about $0.40 a day but risks a slow demo.
- `bos_env = prod`, so it runs the production branches.
- The host restarts itself on new hardware if it fails (`auto_recover`).
- `alarm_emails` is required.
- No scheduler.
- Detailed monitoring stays on. Turning it off saves $0.07 a day but fails checkov check CKV_AWS_126, and I didn't skip the check.

**Made cheaper than staging.** The hourly saving is small; the real saving is that nothing is left billing after teardown:
- **No final snapshot at teardown** (`final_snapshot = false`). Demo data is throwaway, and a final snapshot bills until someone deletes it by hand.
- **No 4-hourly snapshots** (`enable_frequent = false`). AWS keeps automatic snapshots after the environment is destroyed, so snapshots taken during the demo would be left over. The daily snapshot is kept for the production shape. It runs at 21:30 UTC, so it normally never fires before a same-day teardown; it is a safety net if the preview is left running overnight.
- **Data volume is 20 GB**, not 40. Dev runs in 20 GB, and the volume can be grown later without rebuilding.
- **Budget is $10 a month.** It works as an alert that a preview was forgotten: the 80% alert fires after about a week left running.
- **Flow logs are kept 7 days.** The log group is deleted with the environment anyway.

**Specific to preview:** network range `10.42.0.0/16` (dev uses 10.40, staging 10.41). The host check confirms that preview's host is refused when it tries to read staging's settings under `/bos-staging`.

## Script changes outside `envs/preview`

To make `make plan-preview`, `deploy-preview` and `destroy-preview` work, I added `preview` to the lists of allowed environments. That is `ENVS` and the help text in `Makefile`, the checks in `scripts/deploy.sh`, `scripts/app.sh` and `scripts/preflight.sh`, and the usage comments in `scripts/instance.sh` and `scripts/offline-plan.sh`. All scripts pass `bash -n`, and `make -n` shows each preview target calls the right script.

## What you should review

1. **The script changes above.** They go beyond "compose modules in a root", so you should agree to them.
2. **Things I left alone on purpose:**
   - `bootstrap/main.tf` still lists only `["dev","staging"]`, so there is no GitHub apply role for preview.
   - `.github/workflows/deploy.yml` doesn't offer preview.

   Both only matter once GitHub deploys are switched on (they are off today), and adding the role needs a bootstrap apply, which is yours to run. Until then, preview is deployed locally with `make deploy-preview`. README.md also still lists only dev and staging.
3. **The trade-offs:** 20 GB vs 40 GB of data disk, keeping the daily snapshot vs dropping backups completely, and the $10 budget. On budgets, a third AWS Budget in one account costs $0.02 a day; the cost estimate shows it as $0.
4. **Check after each teardown:** that no snapshots tagged `bos-preview` are left. One would exist if the preview ran past 21:30 UTC.
5. **The decision log:** add a `DECISIONS.md` entry for preview if you accept these choices. I didn't write one.
6. **Before the first real deploy:**
   - Copy `envs/preview/backend.hcl.example` to `backend.hcl` and fill in your state bucket.
   - Run `make plan-preview` against your sandbox. The offline plan can't catch the checks that only show up on a live environment's first update (D53).

## Files

New, in `envs/preview/`: `main.tf` (the environment spec is in its header comment), `variables.tf`, `outputs.tf`, `providers.tf`, `versions.tf`, `terraform.tfvars`, `backend.hcl.example`, and `.terraform.lock.hcl` (copied from staging).

Evidence, in `evidence/plans/preview/`: `summary.md`, `cost.md`, `checkov.txt`, `plan.txt`.

The full check run also rewrote the files in `evidence/checks/` and the dev and staging folders in `evidence/plans/`.
