# AGENTS.md

For any AI agent working in this repository (Claude Code reads `CLAUDE.md`, which points here).

1. BOS's `BOOTCAMP.md` overrides everything: never the BOS AWS account or the `bos` profile, no real mail, no staff
   addresses, internal material stays internal. BOS lives at `$BOS_REPO_DIR` (see `.env.example`); read it there and
   never copy it into this project.
2. For any infrastructure work, follow the skill pack in `.claude/skills/bos-deploy/SKILL.md` and its `reference/`
   files: conventions, module catalog, hard rules.
3. You never apply, destroy or change AWS. You write code and run `terraform fmt`, `scripts/offline-plan.sh <env>`,
   `policies/guard.py` and `scripts/check.sh`. With the person's sandbox, and only after `scripts/preflight.sh`
   passes, you may run the read-only `make whoami`, `make plan-<env>`, `make output-<env>`,
   `make app-preflight-<env>` and `make app-status-<env>`, and `make release` (local packaging, no AWS). Uploading a
   release and `make app-deploy-<env>` are the person's. A person approves every apply and teardown by typing it into `scripts/deploy.sh`.
4. Never ask for, accept or handle AWS access keys, secret keys, passwords or session tokens.
