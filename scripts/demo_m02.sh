#!/usr/bin/env bash
# make demo-M02: record a call through the proxy, replay it offline, show a strict 404
# (see docs/plan/M02-proxy-replay.md "Module demo"). Local only: mock provider, no API key.
set -euo pipefail
cd "$(dirname "$0")/.."
exec uv run python -m telltale_proxy.demo
