#!/usr/bin/env bash
# One-time setup for the Week 2 LLMOps pipeline on a fresh machine.
#
#   1. creates a Python 3.12 virtualenv outside the repo (LLMOPS_VENV, default ~/.cache/infra-pilot/llmops-venv)
#   2. installs the pinned requirements (requirements.txt; MLX only on Apple Silicon)
#   3. checks out llama.cpp at tag b13004 into LLAMA_CPP_DIR (default ~/.cache/infra-pilot/llama.cpp-b13004)
#      for convert_hf_to_gguf.py, the same release as the AWS model image
#   4. checks that llama-server and llama-quantize are on PATH
#   5. prints a summary of what will and will not work on this machine
#
#   ./setup.sh            # or: make llmops-setup (from the repository root)
#   PYTHON=python3.12 LLMOPS_VENV=/tmp/venv ./setup.sh
set -euo pipefail
cd "$(dirname "$0")"

LLAMA_CPP_TAG=b13004
LLMOPS_VENV="${LLMOPS_VENV:-$HOME/.cache/infra-pilot/llmops-venv}"
LLAMA_CPP_DIR="${LLAMA_CPP_DIR:-$HOME/.cache/infra-pilot/llama.cpp-$LLAMA_CPP_TAG}"
PYTHON="${PYTHON:-$(command -v python3.12 || command -v python3 || true)}"
problems=()

say() { printf '==> %s\n' "$*"; }

# 1. Python + virtualenv
[ -n "$PYTHON" ] || { echo "python3 not found: install Python 3.12 (brew install python@3.12 / apt install python3.12-venv)" >&2; exit 1; }
"$PYTHON" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' \
  || { echo "$PYTHON is $("$PYTHON" -V 2>&1); Python 3.12+ is required (set PYTHON=...)" >&2; exit 1; }
if [ ! -x "$LLMOPS_VENV/bin/python" ]; then
  say "creating virtualenv ($("$PYTHON" -V 2>&1)) in ${LLMOPS_VENV/#$HOME/~}"
  "$PYTHON" -m venv "$LLMOPS_VENV"
else
  say "reusing virtualenv ${LLMOPS_VENV/#$HOME/~}"
fi
PY="$LLMOPS_VENV/bin/python"

# 2. Pinned requirements
say "installing pinned requirements (requirements.txt)"
"$PY" -m pip install --quiet --upgrade pip
"$PY" -m pip install --quiet -r requirements.txt

# 3. llama.cpp checkout at the pinned tag (only the Python converter is used from it)
if [ -d "$LLAMA_CPP_DIR/.git" ]; then
  have="$(git -C "$LLAMA_CPP_DIR" describe --tags --exact-match 2>/dev/null || echo unknown)"
  if [ "$have" != "$LLAMA_CPP_TAG" ]; then
    say "llama.cpp checkout is at $have; switching to $LLAMA_CPP_TAG"
    git -C "$LLAMA_CPP_DIR" fetch --quiet --depth 1 origin tag "$LLAMA_CPP_TAG"
    git -C "$LLAMA_CPP_DIR" checkout --quiet "$LLAMA_CPP_TAG"
  else
    say "llama.cpp $LLAMA_CPP_TAG already checked out in ${LLAMA_CPP_DIR/#$HOME/~}"
  fi
else
  say "cloning llama.cpp $LLAMA_CPP_TAG into ${LLAMA_CPP_DIR/#$HOME/~}"
  git clone --quiet --depth 1 --branch "$LLAMA_CPP_TAG" https://github.com/ggml-org/llama.cpp "$LLAMA_CPP_DIR"
fi
[ -f "$LLAMA_CPP_DIR/convert_hf_to_gguf.py" ] || problems+=("convert_hf_to_gguf.py missing in the llama.cpp checkout")

# 4. llama.cpp binaries (serving and quantisation)
hint="install with 'brew install llama.cpp' (macOS/Linux) or build the checkout: cmake -S \"$LLAMA_CPP_DIR\" -B \"$LLAMA_CPP_DIR/build\" && cmake --build \"$LLAMA_CPP_DIR/build\" -j --target llama-server llama-quantize, then add build/bin to PATH"
for bin in llama-server llama-quantize; do
  command -v "$bin" >/dev/null || problems+=("$bin not on PATH: $hint")
done

# 5. Summary
platform="$(uname -s)-$(uname -m)"
mlx=no; [ "$platform" = Darwin-arm64 ] && "$PY" -c 'import mlx_lm' 2>/dev/null && mlx=yes
server_version="$(grep -m1 -i version <<<"$(llama-server --version 2>&1)" || echo 'not installed')"
cat <<EOF

LLMOps setup summary
  platform        $platform
  python          $("$PY" -V 2>&1) (${LLMOPS_VENV/#$HOME/~})
  MLX training    $mlx$( [ $mlx = yes ] || echo " (Apple Silicon only; use launch_sagemaker.py for training elsewhere)")
  llama.cpp src   $LLAMA_CPP_TAG (${LLAMA_CPP_DIR/#$HOME/~})
  llama-server    $server_version
  AWS profile     ${AWS_PROFILE:-default} (needed only for hosted scoring, SageMaker and the live benchmark)

Next: make llmops-test   (unit tests, no network)
      make llmops        (data -> baselines -> train/convert/score -> hosted -> report)
EOF
if [ ${#problems[@]} -gt 0 ]; then
  printf '\nProblems:\n'; printf '  - %s\n' "${problems[@]}"
  exit 1
fi
