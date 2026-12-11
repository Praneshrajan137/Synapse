#!/usr/bin/env bash
# The one dispatch of the confirmatory attempt (truth session 7, the attempt's plan), after T-5 has
# passed and the operator has said yes in writing.
#
#   bash scripts/attempt_ops/dispatch.sh <nonce> <record merge commit>
#
# A workflow dispatch names a branch, not a commit, so the run takes whatever commit `main` holds at
# that moment (CodeRabbit's review of #142). So:
# - Every call names the repository read from `origin`, whose head it checks (`--repo`): none goes
#   wherever the GitHub CLI's own repository context points.
# - It stops unless the owner's stored login gives a token: the dispatch never runs through
#   whichever account the GitHub CLI has active.
# - It reads `main`'s head from GitHub itself (`git ls-remote`), right before dispatching, and stops
#   unless it is the record's merge.
# - Before dispatching it lists the runs that already carry the nonce. A run refused before any part
#   started leaves the nonce usable (#127, #138), and such a run is never taken for the new one.
# - After dispatching, it looks for the new run that carries the nonce, for up to two minutes, and
#   compares its head commit with the record's merge. On a mismatch it prints the one command that
#   cancels the run. Cancelled before any part starts, the run has read no round, and the plan job
#   allows the nonce again.
# - A dispatch that errors may still have started a run (E-TP-27). So the same two-minute look
#   follows an error, and it never dispatches a second time itself.
set -uo pipefail
NONCE="${1:?usage: dispatch.sh <nonce> <record merge commit>}"
RECORD="${2:?usage: dispatch.sh <nonce> <record merge commit>}"
LOOK_TRIES="${LOOK_TRIES:-12}"  # a timed look, not a retry: twelve looks ten seconds apart (tests: fewer)
pause() { sleep "$(( $1 * ${PAUSE_SCALE:-1} ))"; }
SLUG="$(git remote get-url origin)"; SLUG="${SLUG#*github.com[:/]}"; SLUG="${SLUG%.git}"
REPO="$SLUG"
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
carrying() {  # "<run id> <head sha>" for each run of confirm.yml whose title carries the nonce
  gh run list --repo "$REPO" --workflow confirm.yml --limit 50 --json databaseId,headSha,displayTitle \
    --jq ".[] | select((.displayTitle | split(\" \") | map(select(. != \"\")) | join(\" \")) == \"confirm attempt $NONCE\") | \"\(.databaseId) \(.headSha)\""
}
if ! before=$(carrying 2>/dev/null); then
  echo "STOP  the runs of confirm.yml could not be listed. Nothing was dispatched."
  exit 1
fi
known=" $(printf '%s\n' "$before" | awk 'NF {print $1}' | tr '\n' ' ')"
[ -n "${before//[[:space:]]/}" ] && echo "runs that already carry the nonce, never taken for the new one:${known% }"
echo "main's head is the record's merge, ${record:0:12}: dispatching confirm.yml, mode attempt, nonce $NONCE"
if gh workflow run confirm.yml --repo "$REPO" --ref main -f mode=attempt -f "nonce=$NONCE"; then
  echo "dispatched"
else
  echo "the dispatch errored; it may still have started a run (E-TP-27). Looking for it; never dispatching again here."
fi
runs=""
for n in $(seq 1 "$LOOK_TRIES"); do
  if listed=$(carrying 2>/dev/null); then
    runs=$(printf '%s\n' "$listed" | awk -v known="$known" 'NF && index(known, " " $1 " ") == 0')
    [ -n "$runs" ] && break
  fi
  runs=""
  [ "$n" -lt "$LOOK_TRIES" ] && pause 10
done
if [ -z "$runs" ]; then
  echo "STOP  no new run carrying the nonce appeared in two minutes. Look at the runs on GitHub, and read the plan, before dispatching again."
  exit 1
fi
count=$(printf '%s\n' "$runs" | wc -l)
if [ "$count" -gt 1 ]; then
  echo "STOP  $count new runs carry this nonce:"; printf '      %s\n' "$runs"
  echo "      The plan job refuses the nonce in every run but one. Read the plan before anything else."
  exit 1
fi
read -r run run_head <<< "$runs"
if [ "$run_head" != "$record" ]; then
  echo "STOP  run $run is on ${run_head:0:12}, not the record's merge ${record:0:12}."
  echo "      Cancel it at once, before any part starts. No part has read the round then, and the plan job allows the nonce again:"
  echo "        GH_TOKEN=\"\$(gh auth token --user ${SLUG%%/*})\" gh run cancel $run --repo $REPO"
  exit 1
fi
echo "run $run, on the record's merge ${record:0:12}. Record its id now."
echo "Watch jobs' status only. If a job fails, re-run with: bash scripts/attempt_ops/rerun_failed.sh $run"
echo "NEVER 'Re-run all jobs': it deletes about half the run's artifacts (F-65)."
echo "The moment the run completes: bash scripts/attempt_ops/after_run.sh $run $NONCE <rehearsed workflow sha256>"
