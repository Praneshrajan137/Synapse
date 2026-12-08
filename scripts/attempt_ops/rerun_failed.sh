#!/usr/bin/env bash
# Re-run the failed jobs of a confirmatory run, and nothing else (truth session 7, the "now"
# investigation, C1 and C3). For the hour of the attempt.
#
#   bash scripts/attempt_ops/rerun_failed.sh <run id>
#
# - It only ever issues `gh run rerun <id> --failed`. A whole re-run ("Re-run all jobs", or
#   `gh run rerun <id>` without --failed) is never offered: it deletes about half of the run's
#   earlier artifacts as it starts, and they do not come back (F-65, E-TP-25).
# - It refuses a run that is not complete, or that succeeded.
# - Every call runs with the token of the owner's stored login, or the script stops: it never acts
#   through whichever account the GitHub CLI has active (CodeRabbit's review of #142).
# - A read is tried again only after a transient failure (HTTP 5xx or 429, a timeout, a dropped
#   connection), at most three times, after a Full Jitter wait (ADR-016). Any other answer, such as
#   HTTP 404, is an answer.
# - A failed request may have taken effect: `gh run rerun` answered HTTP 502 twice on 2026-12-03 and
#   both re-runs had begun (E-TP-27). So after a transient error it reads the run before anything
#   else, and asks again only if a read shows the same attempt, still complete and unsuccessful.
#   If no read succeeds, the run has moved on, or the request was refused outright, it stops: an
#   unread attempt is not an unmoved one (CodeRabbit's review of #142).
set -uo pipefail
RUN="${1:?usage: rerun_failed.sh <run id>}"
TRANSIENT='HTTP (5[0-9][0-9]|429)|[Tt]imed? ?out|deadline exceeded|[Cc]onnection (reset|refused)|forcibly closed|unexpected EOF|no such host|[Cc]ould not resolve'
# Full Jitter: a wait drawn from [0, min(60, 5 * 2^try)] seconds, scaled by PAUSE_SCALE (default
# 1; the tests set 0).
backoff() {
  local ceiling=$(( 5 * (1 << $1) ))
  [ "$ceiling" -gt 60 ] && ceiling=60
  sleep "$(( (RANDOM % (ceiling + 1)) * ${PAUSE_SCALE:-1} ))"
}
# The repository and its owner, read from the origin remote (github.com/<owner>/<repo>): the
# owner's stored login supplies every token. No account is written into this file.
SLUG="$(git remote get-url origin)"; SLUG="${SLUG#*github.com[:/]}"; SLUG="${SLUG%.git}"
REPO="$SLUG"
export GH_TOKEN
GH_TOKEN="$(gh auth token --user "${SLUG%%/*}" 2>/dev/null)" || GH_TOKEN=""
if [ -z "$GH_TOKEN" ]; then
  echo "STOP  the owner's stored login gave no token: sign it in to the GitHub CLI first"
  exit 1
fi
read_state() {  # prints "<attempt> <status> <conclusion>"; a transient failure is tried again
  local n out err
  err="$(mktemp)"
  for n in 0 1 2; do
    if out=$(gh run view "$RUN" --repo "$REPO" --json attempt,status,conclusion \
        --jq '"\(.attempt) \(.status) \(.conclusion // "none")"' 2>"$err"); then
      rm -f "$err"; printf '%s' "$out"; return 0
    fi
    grep -Eq "$TRANSIENT" "$err" || break
    [ "$n" -lt 2 ] && backoff "$n"
  done
  echo "      the read's last error: $(tail -1 "$err")" >&2
  rm -f "$err"
  return 1
}

state=$(read_state) || { echo "STOP  the run's state could not be read"; exit 1; }
read -r attempt status conclusion <<< "$state"
echo "run $RUN: attempt $attempt, $status, $conclusion"
if ! [[ "$attempt" =~ ^[0-9]+$ ]]; then echo "STOP  the run's attempt read as '$attempt'"; exit 1; fi
if [ "$status" != completed ]; then echo "STOP  the run is $status: a re-run waits until it completes"; exit 1; fi
if [ "$conclusion" = success ]; then echo "STOP  the run succeeded: there is nothing to re-run"; exit 1; fi
echo "its jobs that did not succeed (attempt $attempt):"
gh run view "$RUN" --repo "$REPO" --json jobs \
  --jq '.jobs[] | select(.conclusion != "success") | "  \(.conclusion // .status)  \(.name)"' 2>/dev/null \
  || echo "  (the job list could not be read; the re-run decides from GitHub's own record)"

asked="$(mktemp)"
if gh run rerun "$RUN" --repo "$REPO" --failed 2>"$asked"; then
  echo "requested: gh run rerun $RUN --failed"
else
  cat "$asked"
  if ! grep -Eq "$TRANSIENT" "$asked"; then
    echo "STOP  the request was refused, not lost: read the error above, and the run on GitHub, before anything else"
    exit 1
  fi
  echo "the request errored; reading the run's attempt before anything else"
  backoff 1
  if ! now=$(read_state); then
    echo "STOP  the run's attempt could not be read after the error, so the request may have begun a re-run:"
    echo "      read the run on GitHub before anything else, and ask again only if its attempt is still $attempt"
    exit 1
  fi
  read -r now_attempt now_status now_conclusion <<< "$now"
  if ! [[ "$now_attempt" =~ ^[0-9]+$ ]]; then
    echo "STOP  the run's attempt read as '$now_attempt': read the run on GitHub before anything else"
    exit 1
  fi
  if [ "$now_attempt" -gt "$attempt" ]; then
    echo "the re-run had begun anyway: attempt $now_attempt. Asking again would be refused."
  elif [ "$now_status" != completed ] || [ "$now_conclusion" = success ]; then
    # The same attempt, but no longer complete and failed: a request may still be settling. Asking
    # again is safe only for a run that is still complete and unsuccessful (CodeRabbit's review of
    # #142).
    echo "STOP  the attempt did not move ($attempt), but the run is now $now_status, $now_conclusion: a request"
    echo "      may still be settling. Read the run on GitHub before anything else."
    exit 1
  else
    echo "the attempt did not move ($attempt), and the run is still complete and unsuccessful; asking once more"
    gh run rerun "$RUN" --repo "$REPO" --failed || { echo "STOP  it errored again: read the run on GitHub before anything else"; exit 1; }
  fi
fi
rm -f "$asked"
backoff 0
final=$(read_state) && echo "now: attempt ${final%% *} ($final). Watch jobs' status only; open nothing they produce."
