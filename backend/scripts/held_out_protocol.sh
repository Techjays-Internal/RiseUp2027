#!/usr/bin/env bash
# The held-out run: one fixed protocol, run once.
#
#   backend/scripts/held_out_protocol.sh <run id>    the run
#   backend/scripts/held_out_protocol.sh --dry       the same steps on one
#                                                    development case, no record
#
# What is run: the plain RAG baseline (arm A), the best arm as it is
# compared (arm C), and arm C with the change that was kept (FINAL).
# Three repetitions each. The order rotates between repetitions, because
# the local model's reply depends on what it served just before.
#
# The runner writes each step into evals/held_out_run.json before the step
# starts and refuses to start a step twice (scripts/run_evals.py). So a
# step that dies stays on record as started and is not made again.
set -u
cd "$(dirname "$0")/../.." || exit 2

SNAPSHOT=dev-500-v7
# The change of the final configuration, fixed before the run: the one
# change that was kept (DECISIONS.md, 2026-12-18).
FINAL=no_memory_when_nothing_planned

if [ "${1:-}" = "--dry" ]; then
  WHICH="SET=golden CASE=B1"
  LOGS=$(mktemp -d)
elif [ -n "${1:-}" ]; then
  WHICH="SET=held_out HELD_OUT_RUN=$1"
  LOGS="evals/held_out/run-$1"
  mkdir -p "$LOGS"
else
  echo "usage: $0 <run id> | --dry"
  exit 2
fi

failed=0
step() { # repetition, name, arm, changes
  if make evals ARM="$3" SNAPSHOT=$SNAPSHOT REPETITION="$1" $WHICH \
      ${4:+CHANGE=$4} > "$LOGS/rep$1-$2.txt" 2>&1; then
    echo "rep $1 $2: done"
  else
    echo "rep $1 $2: exit $? (see $LOGS/rep$1-$2.txt)"
    failed=1
  fi
}

step 1 A A
step 1 C C
step 1 final C "$FINAL"
step 2 C C
step 2 final C "$FINAL"
step 2 A A
step 3 final C "$FINAL"
step 3 A A
step 3 C C

if [ "${1:-}" != "--dry" ]; then
  make evals HELD_OUT_RUN="$1" HELD_OUT_CLOSE=1 | tail -1
fi
exit $failed
