# Workflow

Work in this order.

## 1. Understand the app

Call `scan_repo` first. Then read what you need with `read_repo_file`, `list_repo_dir`,
`search_repo` and, for Compose files, `read_compose`: the README and any file that says
"read this first" (BOOTCAMP.md, CLAUDE.md, AGENTS.md), architecture docs, the hosting
config (Compose files, Dockerfile, vercel.json, trigger.config.ts, deploy scripts), CI
workflows, and the code behind any setting whose purpose is unclear.

Where the app runs TODAY is the strongest signal. Deploy it to the platform it already
uses; never move it to another platform to fit our modules. Then read the matching file
in `platforms/`.

If `envs/<app>/dev` (or any existing environment of the app) exists, read it with
`read_env_files` before writing a new one: it is the reviewed reference for this app.
Keep the same shape and change only what must differ between environments, and list
every difference in the review with the reason.

## 2. Treat the repo's rules as requirements

`scan_repo` returns `deploy_rules` quoted from the repo (regions, branches, tenants or
accounts never to touch, what must stay private). Each one shapes the Terraform or
becomes a condition in your review. Quote them with path:line. A file that says it
overrides the rest of the repo (for example BOOTCAMP.md) wins over everything else in it.

## 3. Decide and record

Write `apps/<app>/profile.yaml` with `write_profile`: app, platform, repo, components
(each piece of infrastructure and what it is for), regions, per-environment sizing,
settings (each with its source: terraform, generated, manual or plain, and evidence),
not_managed (steps Terraform doesn't own, each with its command), evidence
(`{decision, source: path:line}`), assumptions, unsupported.

- Include a setting only if app code needs it at runtime; skip ones read only by tests,
  evals and scripts, and list them as skipped.
- Before making a setting manual, check whether the code has a default (`?? 120`,
  `|| "production"`, a flag that is off when unset). If it does, leave it unset and list
  it under "Left at code default" with path:line. (Run 2 on Irona asked a person to fill
  29 values, several of them flags with defaults.)
- Find how users sign in and configure exactly that, or say why the environment doesn't
  need it. (Run 1 on Irona produced an environment nobody could sign in to.)

## 4. Write the Terraform

With `write_env_file`, into `envs/<app>/<env>/`: versions.tf, variables.tf, main.tf,
outputs.tf. Call `list_modules` and `read_module` first and compose library modules
(`source = "../../../modules/<name>"`). Follow `03-conventions.md` and the platform file.

## 5. Check and fix

Run `terraform_validate` and fix every diagnostic, then `policy_check` and fix every
error. Warnings listed in `policy/EXCEPTIONS.md` are the lead's to decide: report them,
don't work around them. Re-run after each fix; after 5 rounds still failing, stop and
report what fails.

## 6. Plan

Call `terraform_plan`. If it reports missing credentials or config, don't retry: list
what the person must provide. Never ask for credential values.

## 7. Review

Write `envs/<app>/<env>/REVIEW.md` (format in `04-review.md`) and return it as your
final answer.
