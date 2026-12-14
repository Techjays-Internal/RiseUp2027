#!/usr/bin/env bash
set -euo pipefail

NODE22_BIN="/opt/homebrew/opt/node@22/bin"
if [[ -x "$NODE22_BIN/node" ]] && "$NODE22_BIN/node" --version >/dev/null 2>&1; then
  export PATH="$NODE22_BIN:$PATH"
elif [[ -x /opt/homebrew/bin/node ]]; then
  export PATH="/opt/homebrew/bin:$PATH"
fi

major="$(node -p 'process.versions.node.split(".")[0]')"
if (( major < 22 )); then
  echo "subAPI needs Node 22+, found $(node --version). Install it with: brew install node@22" >&2
  exit 1
fi

cd "$(dirname "$0")/../subAPI"
exec npm start
