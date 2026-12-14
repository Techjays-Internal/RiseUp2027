# bos-staging: human review of the agent's output

- **Prompt:** [`bos-staging-prompt.md`](bos-staging-prompt.md) (five lines)
- **Agent output:** `envs/bos/staging/*.tf` and its review, kept as
  [`bos-staging-agent-review-run1.md`](bos-staging-agent-review-run1.md)
- **Agent run:** 19 tool calls; `agent/runs/bos-staging-1/run.log`
- **Reviewed by:** the DevOps lead, 2026-12-02 (draft prepared with Claude; the lead
  confirms each verdict)

## The Terraform: accepted, with one correction

The agent read `envs/bos/dev` and changed only what should differ for a production
shape: `t4g.medium`, `bos_env = "prod"`, 4-hourly snapshots (keep 12), termination
protection, detailed monitoring, no office-hours schedule, alarms for an always-on host,
its own CIDR (`10.41.0.0/16`), prefix (`/bos-staging`) and `env` tag. Validate and
policy passed on its first attempt.

| Change | Verdict |
|---|---|
| `allow_start = true` on the deploy role, copied from dev | **Corrected** to `false`. Staging never stops, so the deploy role never needs to start it (least privilege). |
| $50 budget | Accepted as an assumption; the agent flagged it as one. |

## The review: rejected as written

Every citation was checked against the files.

| # | The agent wrote | The files say | Impact |
|---|---|---|---|
| 1 | "No real mail: **enforced** by the fake model" (`BOOTCAMP.md:12`) | `docker-compose.server.yml:128-129` turns the Gmail reader **on** for servers (`profiles: !reset []`). The fake model does not stop mail being read. | High. BOS's deploy on staging would start the reader against BOOTCAMP.md's rule. Not a Terraform setting: a deploy-time condition (keep `salesops-reader` off with a staging override). |
| 2 | `BOSM_AUTH_MODE: dev`, "left at code default" (`docker-compose.yml:66`) | The server file sets `google` (`docker-compose.server.yml:89`), and SalesOps refuses the dev sign-in header on a served host. The bootcamp forbids adding Google sign-in. | High. As specified, **nobody can sign in to staging**. Open question for the lead: what does "shaped like production" mean for sign-in in the sandbox? |
| 3 | "At least 4 GB RAM (`docs/AWS-ACCESS.md:10`)" | Line 10 is about never printing keys; the 4 GB rule is line 35. | Wrong evidence. |
| 4 | `aws ssm put-parameter --name … --type SecureString --value <value>` | The parameters exist already (created as `unset`), so this fails without `--overwrite`. | The person's first step would fail. |
| 5 | Cites `platforms/aws-compose-host.md:40` for several decisions | That is our own skill file, not the repo. | Evidence must come from the app repo. |
| 6 | (missing) | Termination protection makes `make bos-staging-down` fail at apply. | Teardown needs a step first. |
| 7 | Never called `read_compose` | The skill says to read both Compose files with it. | Root cause of 1 and 2. |

## What changed so this can't recur

| Lesson | Now enforced by |
|---|---|
| Citations must be real and from the app repo | `write_env_file` checks every `path:line` in a review exists in the app repo and refuses citations of our own skill files |
| Parameter commands must work | `write_env_file` refuses `aws ssm put-parameter` without `--overwrite` |
| Read the Compose spec before deciding | `write_profile` refuses an `aws-compose-host` profile until both Compose files were read with `read_compose` |
| Server overrides change what runs (reader, auth mode) | `skills/platforms/aws-compose-host.md`: a section on what `docker-compose.server.yml` switches on, and the two bootcamp conditions |
| Teardown of a protected host | `skills/platforms/aws-compose-host.md` and `scripts/aws/tf.sh down` (refuses with instructions while protection is on) |

## Run 2, after the gates (2026-12-03)

Same five-line prompt, same model, run against a throwaway copy of the repo with staging
removed (the live `envs/bos/staging` was not touched). 20 tool calls; log in
`agent/runs/bos-staging-2/run.log`; review in
[`bos-staging-agent-review-run2.md`](bos-staging-agent-review-run2.md).

| # | Run-1 error | Run 2 |
|---|---|---|
| 1 | "Reader off is enforced by the fake model" | Fixed: a condition on the deploy, citing the server file |
| 2 | Missed that nobody can sign in | Fixed: raised as an open question |
| 3 | 4 GB cited at `docs/AWS-ACCESS.md:10` | **Still wrong.** The citation gate checks the line exists, not what it says. Human review only |
| 4 | `put-parameter` without `--overwrite` | Fixed (gate) |
| 5 | Cited our own skill file | Fixed (gate) |
| 6 | Teardown with termination protection | Fixed: listed as a difference from dev |
| 7 | `allow_start = true` | Fixed: its `main.tf` equals the human-corrected live root |

Six of seven fixed, by gates in code (1, 4, 5 via `read_compose`-first and review checks)
and the skill-pack lessons (2, 6, 7). The one left is the kind only a reader catches.
