# AI Bootcamp 2026 — Rise Up, DevOps track

Neville's individual DevOps build for Rise Up (Dec 2026). One local stack that grows over three weeks:
Terraform delivery (Wk 1) → LLMOps (Wk 2) → AgenticOps (Wk 3).

## Load first
Before reasoning about any task here, read `../Vault/_PRIMARY.md`, then only the linked notes relevant
to the task. The vault is the source of truth for program facts, decisions and lessons. Do not rely
on recollection when the vault has the answer.

@../Vault/_PRIMARY.md

Every day, read `../Vault/DAILY-WORK.md` first (status, plan vs actual, waiting-on list), and update it at the end of each work block.

## Layout
- **The plan:** `PROPOSAL.md` in this folder.
- `AI Bootcamp 2026/Infra Pilot Agent/` — **project root** (code, git repo). Work happens here.
- `AI Bootcamp 2026/Vault/` — knowledge base (Obsidian vault): memory, decisions, lessons, journal, skills.
- `Infra Pilot Agent/.claude/skills` → symlink to `../Vault/skills`.

## Running infra-pilot
- Neville runs the `infra-pilot` command (installed by `make install`; `scripts/infra-pilot` auto-rebuilds when code changes). Never ask him to build manually. The whole flow is one command: `infra-pilot deploy <repo-path|app>` (starts Docker/emulators, plans, opens the review, asks for approval, deploys, checks health, diagnoses failures).

## Hard rules (permanent)
1. **No real customer data, client names or secrets** in code, vault, commits or write-ups.
   Synthetic or public data only. Test repos live in `../test-repos/` (outside git); cs-academy-v2
   is a local, read-only test target and is never committed (see `../Vault/decisions/ADR-0005-public-test-repos.md`).
2. **Secrets live in `.env` only** (git-ignored). The vault and `.env.example` hold variable NAMES only.
3. **Local-first.** All infrastructure targets the Floci emulators on localhost (AWS :4566, GCP :4588) until a decision
   note says otherwise. Never point Terraform at a real cloud account without explicit approval.
4. **Human owns the apply.** The AI writes and reviews Terraform; `terraform apply` happens only
   after a human approves the reviewed plan.
5. **Claude subscription only.** No paid API keys for now. Automation uses Claude Code
   (interactive or `claude -p` headless). See ADR-0003.
   infra-pilot reaches the model through the local SubAPI gateway (`http://127.0.0.1:8787/v1`,
   `~/Work/subAPI`), which runs the Claude Code / Codex CLIs on the same subscriptions, so still no
   API key. Check it with `subapi status`. See ADR-0021.
6. **DevOps track only.** Ignore Engineering-track mechanics (`bootcamp-submit`, Engineering repo rules).

## Keep the vault current (Learn step — always run)
After any meaningful piece of work, follow the `vault-keeper` skill: update today's journal,
record decisions as ADRs, add lessons to `../Vault/lessons/recurring-mistakes.md`, bump `updated:`
on touched notes, append to `../Vault/CHANGELOG.md`, and run `python3 ../Vault/_tools/vault_lint.py`.
