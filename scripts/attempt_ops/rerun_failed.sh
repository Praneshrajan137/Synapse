#!/usr/bin/env bash
# Re-run the failed jobs of a confirmatory run, and nothing else (truth session 7, the "now"
# investigation, C1 and C3). For the hour of the attempt; git-ignored like t_minus_60.sh.
#
#   bash scripts/attempt_ops/rerun_failed.sh <run id>
#
# - It only ever issues `gh run rerun <id> --failed`. A whole re-run ("Re-run all jobs", or
#   `gh run rerun <id>` without --failed) is never offered: while one is in progress GitHub hides a
#   large share of the run's earlier uploads (measured 2026-12-03: 45 and 40 of 100 parts launched
#   again under the old guard). The guard now asks the job records too, but the merge's download
#   still reads the artifact list, so a whole re-run stays a mistake.
# - It refuses a run that is not complete, or that succeeded.
# - A failed request may have taken effect: `gh run rerun` answered HTTP 502 twice on 2026-12-03 and
#   both re-runs had begun. So after an error it reads the run's attempt before anything else, and
#   asks again only if the attempt did not move.
set -uo pipefail
RUN="${1:?usage: rerun_failed.sh <run id>}"
# The repository and its owner, read from the origin remote (github.com/<owner>/<repo>): the
# owner's stored login supplies every token. No account is written into this file.
SLUG="$(git remote get-url origin)"; SLUG="${SLUG#*github.com[:/]}"; SLUG="${SLUG%.git}"
REPO="$SLUG"
export GH_TOKEN
GH_TOKEN="$(gh auth token --user "${SLUG%%/*}")"
read_state() {  # prints "<attempt> <status> <conclusion>", three tries
  local n out
  for n in 1 2 3; do
    if out=$(gh run view "$RUN" --repo "$REPO" --json attempt,status,conclusion \
        --jq '"\(.attempt) \(.status) \(.conclusion // "none")"' 2>/dev/null); then
      printf '%s' "$out"; return 0
    fi
    sleep 5
  done
  return 1
}

state=$(read_state) || { echo "STOP  the run's state could not be read, three tries"; exit 1; }
read -r attempt status conclusion <<< "$state"
echo "run $RUN: attempt $attempt, $status, $conclusion"
if [ "$status" != completed ]; then echo "STOP  the run is $status: a re-run waits until it completes"; exit 1; fi
if [ "$conclusion" = success ]; then echo "STOP  the run succeeded: there is nothing to re-run"; exit 1; fi
echo "its jobs that did not succeed (attempt $attempt):"
gh run view "$RUN" --repo "$REPO" --json jobs \
  --jq '.jobs[] | select(.conclusion != "success") | "  \(.conclusion // .status)  \(.name)"' 2>/dev/null \
  || echo "  (the job list could not be read; the re-run decides from GitHub's own record)"

if gh run rerun "$RUN" --repo "$REPO" --failed; then
  echo "requested: gh run rerun $RUN --failed"
else
  echo "the request errored; reading the run's attempt before anything else"
  sleep 10
  for n in 1 2 3; do
    now=$(read_state) && break
    sleep 10
  done
  read -r now_attempt _ _ <<< "${now:-0 unknown none}"
  if [ "${now_attempt:-0}" -gt "$attempt" ]; then
    echo "the re-run had begun anyway: attempt $now_attempt. Asking again would be refused."
  else
    echo "the attempt did not move ($attempt); asking once more"
    gh run rerun "$RUN" --repo "$REPO" --failed || { echo "STOP  it errored again: read the run on GitHub before anything else"; exit 1; }
  fi
fi
sleep 5
final=$(read_state) && echo "now: attempt ${final%% *} ($final). Watch jobs' status only; open nothing they produce."
