#!/usr/bin/env bash
# The one dispatch of the confirmatory attempt (truth session 7, the attempt's plan), after T-5 has
# passed and the operator has said yes in writing.
#
#   bash scripts/attempt_ops/dispatch.sh <nonce> <record merge commit>
#
# A workflow dispatch names a branch, not a commit, so the run takes whatever commit `main` holds at
# that moment (CodeRabbit's review of #142). So:
# - It stops unless the owner's stored login gives a token: the dispatch never runs through
#   whichever account the GitHub CLI has active.
# - It reads `main`'s head from GitHub itself (`git ls-remote`), right before dispatching, and stops
#   unless it is the record's merge.
# - After dispatching, it looks for the run that carries the nonce, for up to two minutes, and
#   compares its head commit with the record's merge. On a mismatch it prints the one command that
#   cancels the run. Cancelled before any part starts, the run has read no round, and the plan job
#   allows the nonce again.
# - A dispatch that errors may still have started a run (E-TP-27). So the same two-minute look
#   follows an error, and it never dispatches a second time itself.
set -uo pipefail
NONCE="${1:?usage: dispatch.sh <nonce> <record merge commit>}"
RECORD="${2:?usage: dispatch.sh <nonce> <record merge commit>}"
LOOK_TRIES="${LOOK_TRIES:-12}"  # twelve looks ten seconds apart: two minutes (the tests set fewer)
pause() { sleep "$(( $1 * ${PAUSE_SCALE:-1} ))"; }
SLUG="$(git remote get-url origin)"; SLUG="${SLUG#*github.com[:/]}"; SLUG="${SLUG%.git}"
export GH_TOKEN
GH_TOKEN="$(gh auth token --user "${SLUG%%/*}" 2>/dev/null)" || GH_TOKEN=""
if [ -z "$GH_TOKEN" ]; then
  echo "STOP  the owner's stored login gave no token: sign it in to the GitHub CLI first. Nothing was dispatched."
  exit 1
fi
if ! record=$(git rev-parse --verify -q "$RECORD^{commit}"); then
  echo "STOP  $RECORD is not a commit here: git fetch, and give the record's merge. Nothing was dispatched."
  exit 1
fi
if ! head=$(git ls-remote origin refs/heads/main | cut -f1) || [ -z "$head" ]; then
  echo "STOP  main's head could not be read from GitHub. Nothing was dispatched."
  exit 1
fi
if [ "$head" != "$record" ]; then
  echo "STOP  main's head is ${head:0:12}, not the record's merge ${record:0:12}: main moved. Nothing was dispatched."
  echo "      Read the plan before anything else."
  exit 1
fi
echo "main's head is the record's merge, ${record:0:12}: dispatching confirm.yml, mode attempt, nonce $NONCE"
if gh workflow run confirm.yml --ref main -f mode=attempt -f "nonce=$NONCE"; then
  echo "dispatched"
else
  echo "the dispatch errored; it may still have started a run (E-TP-27). Looking for it; never dispatching again here."
fi
runs=""
for n in $(seq 1 "$LOOK_TRIES"); do
  if runs=$(gh run list --workflow confirm.yml --limit 30 --json databaseId,headSha,displayTitle \
      --jq ".[] | select((.displayTitle | split(\" \") | map(select(. != \"\")) | join(\" \")) == \"confirm attempt $NONCE\") | \"\(.databaseId) \(.headSha)\"" 2>/dev/null) \
     && [ -n "$runs" ]; then
    break
  fi
  runs=""
  [ "$n" -lt "$LOOK_TRIES" ] && pause 10
done
if [ -z "$runs" ]; then
  echo "STOP  no run carrying the nonce appeared in two minutes. Look at the runs on GitHub, and read the plan, before dispatching again."
  exit 1
fi
count=$(printf '%s\n' "$runs" | wc -l)
if [ "$count" -gt 1 ]; then
  echo "STOP  $count runs carry this nonce:"; printf '      %s\n' "$runs"
  echo "      The plan job refuses the nonce in every run but one. Read the plan before anything else."
  exit 1
fi
read -r run run_head <<< "$runs"
if [ "$run_head" != "$record" ]; then
  echo "STOP  run $run is on ${run_head:0:12}, not the record's merge ${record:0:12}."
  echo "      Cancel it at once, before any part starts. No part has read the round then, and the plan job allows the nonce again:"
  echo "        GH_TOKEN=\"\$(gh auth token --user ${SLUG%%/*})\" gh run cancel $run"
  exit 1
fi
echo "run $run, on the record's merge ${record:0:12}. Record its id now."
echo "Watch jobs' status only. If a job fails, re-run with: bash scripts/attempt_ops/rerun_failed.sh $run"
echo "NEVER 'Re-run all jobs': it deletes about half the run's artifacts (F-65)."
echo "The moment the run completes: bash scripts/attempt_ops/after_run.sh $run $NONCE <rehearsed workflow sha256>"
