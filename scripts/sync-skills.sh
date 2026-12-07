#!/usr/bin/env bash
# Copy the repository's skill pack to the Obsidian vault. The repository (skills/) is the source of truth;
# the vault keeps a read-only mirror so the skills stay linked from Vault/_PRIMARY.md.
# infra-deploy, infra-review, infra-triage and llmops are mirrored (terraform-modules is repo-specific; vault-keeper lives
# only in the vault). Nothing in the vault is deleted: files are copied over, extra files are left alone.
#
# Usage: scripts/sync-skills.sh [--dry-run] [VAULT_SKILLS_DIR]
#        default VAULT_SKILLS_DIR: ../Vault/skills (relative to the repository root)
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
dry_run=false
if [[ "${1:-}" == "--dry-run" ]]; then dry_run=true; shift; fi
vault_skills="${1:-$repo_root/../Vault/skills}"

if [[ ! -d "$vault_skills" ]]; then
  echo "vault skills folder not found: $vault_skills" >&2
  exit 1
fi

for skill in infra-deploy infra-review infra-triage llmops; do
  src="$repo_root/skills/$skill"
  dst="$vault_skills/$skill"
  [[ -f "$src/SKILL.md" ]] || { echo "missing $src/SKILL.md" >&2; exit 1; }
  if cmp -s "$src/SKILL.md" "$dst/SKILL.md" 2>/dev/null; then
    echo "unchanged  $skill"
    continue
  fi
  if $dry_run; then
    echo "would copy $skill -> $dst"
  else
    mkdir -p "$dst"
    cp -R "$src/." "$dst/"
    echo "copied     $skill -> $dst"
  fi
done
