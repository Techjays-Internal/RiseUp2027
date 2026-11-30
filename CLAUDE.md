# CLAUDE.md

Read `AGENTS.md`, then `README.md`. For infrastructure work use the `bos-deploy` skill (`.claude/skills/bos-deploy/`).

Never run terraform apply or destroy, `make deploy-*`, `make destroy-*` or anything that changes AWS: a person
approves those. Before any AWS command, `bash scripts/preflight.sh <env>` must pass (sandbox account, region, not the
`bos` profile). Never ask for or handle AWS credentials.
