#!/usr/bin/env bash
# envs: which environments exist. An environment is any envs/<name>/ folder with a terraform.tfvars, so adding one is a
# new folder of module calls; no script lists environments by name (D56). Sourced by the other scripts.

_envs_repo() { cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd; }

list_envs() { # space-separated names, sorted
  local repo f names=()
  repo=$(_envs_repo)
  for f in "$repo"/envs/*/terraform.tfvars; do
    [ -f "$f" ] && names+=("$(basename "$(dirname "$f")")")
  done
  echo "${names[*]}"
}

require_env() { # require_env <name>: exit 2 unless it is a valid, existing environment
  local name=${1:-}
  # The same shape the modules accept in a resource prefix (bos-<name>), and no path tricks such as "../bootstrap".
  if ! [[ "$name" =~ ^[a-z][a-z0-9-]{1,20}$ ]] || [ ! -f "$(_envs_repo)/envs/$name/terraform.tfvars" ]; then
    echo "unknown environment '$name' (environments: $(list_envs))" >&2
    exit 2
  fi
}
