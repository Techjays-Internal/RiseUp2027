#!/usr/bin/env bash
# PreToolUse hook: an AI agent may plan, but never apply or destroy infrastructure directly.
# Applies go through `infra-pilot apply`, which requires a human typing the approval in a terminal.
# Exit code 2 blocks the tool call and shows the message to the agent.
set -euo pipefail

cmd=$(jq -r '.tool_input.command // empty')

if printf '%s' "$cmd" | grep -Eq '(^|[;&|[:space:]])(terraform|tofu)([[:space:]]+-[^[:space:]]+)*[[:space:]]+(apply|destroy)([[:space:]]|$)'; then
  echo "Blocked by infra-pilot policy: AI agents must not run terraform/tofu apply or destroy." >&2
  echo "Prepare the change with 'infra-pilot plan --repo <path>' and ask the engineer to run 'infra-pilot apply --app <app>' in their terminal." >&2
  exit 2
fi

if printf '%s' "$cmd" | grep -Eq '(^|[;&|[:space:]])(aws|gcloud)[[:space:]].*(delete|terminate|remove|destroy)'; then
  echo "Blocked by infra-pilot policy: destructive cloud CLI commands require the engineer." >&2
  exit 2
fi

exit 0
