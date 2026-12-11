#!/usr/bin/env bash
# T-60 before the confirmatory attempt (truth session 7, the attempt's plan): every check the plan
# lists, read-only, each printed with PASS, WARN or STOP. It reads no drand round and dispatches
# nothing; at the end it prints the one dispatch command, for the operator's written yes. Run it
# again at T-5, just before the dispatch: GitHub's status and the runs are read afresh then.
#
#   bash scripts/attempt_ops/t_minus_60.sh <nonce> <record merge commit> <rehearsed workflow sha256>
#
# Run from a worktree of the repository (PY= names a Python for the small JSON reads; any 3.x).
# Exit 0 only when every check passes. A query that fails is a STOP, never an empty answer: an
# unread list must not pass for an empty one (the second A7 review, finding 6).
set -uo pipefail
NONCE="$1"; RECORD_MERGE="$2"; DIGEST="$3"
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="${PY:-python}"
# The repository and its owner, read from the origin remote (github.com/<owner>/<repo>): the
# owner's stored login supplies every token. No account is written into this file.
SLUG="$(git remote get-url origin)"; SLUG="${SLUG#*github.com[:/]}"; SLUG="${SLUG%.git}"
OWNER_LOGIN="${SLUG%%/*}"
# Every GitHub call names this repository (--repo, or its path in the API): none goes wherever the
# GitHub CLI's own repository context points (CodeRabbit's review of #142).
EARLIEST=1796947500  # 2026-12-11T00:05:00Z: R_C's emission plus the plan job's margin
failed=0
pass() { echo "PASS  $1"; }
warn() { echo "WARN  $1"; }
stop() { echo "STOP  $1"; failed=1; }
# A read that fails transiently (an HTTP 502 met here on 2026-12-03, a 429, a timeout, a dropped
# connection) is tried again, at most three times in all, after a Full Jitter wait (ADR-016). Any
# other failure, such as HTTP 404, is an answer and is not tried again (CodeRabbit's review of
# #142). Output is kept only from the try that succeeded.
TRANSIENT='HTTP (5[0-9][0-9]|429)|returned error: (5[0-9][0-9]|429)|[Tt]imed? ?out|deadline exceeded|[Cc]onnection (reset|refused)|forcibly closed|unexpected EOF|no such host|[Cc]ould not resolve'
# Full Jitter: a wait drawn from [0, min(60, 5 * 2^try)] seconds, scaled by PAUSE_SCALE (default
# 1; the tests set 0).
backoff() {
  local ceiling=$(( 5 * (1 << $1) ))
  [ "$ceiling" -gt 60 ] && ceiling=60
  sleep "$(( (RANDOM % (ceiling + 1)) * ${PAUSE_SCALE:-1} ))"
}
retry() {
  local n out err
  err="$(mktemp)"
  for n in 0 1 2; do
    if out=$("$@" 2>"$err"); then rm -f "$err"; printf '%s' "$out"; return 0; fi
    grep -Eq "$TRANSIENT" "$err" || break
    [ "$n" -lt 2 ] && backoff "$n"
  done
  rm -f "$err"
  return 1
}

now=$(date -u +%s)
if [ "$now" -ge "$EARLIEST" ]; then pass "the clock reads $(date -u +%FT%TZ), past 2026-12-11T00:05:00Z"
else stop "the clock reads $(date -u +%FT%TZ), before 2026-12-11T00:05:00Z"; fi

if gh auth token --user "$OWNER_LOGIN" > /dev/null 2>&1; then pass "the owner's stored login answers"
else stop "the owner's stored login does not answer: sign it in first"; fi
export GH_TOKEN
GH_TOKEN="$(gh auth token --user "$OWNER_LOGIN" 2>/dev/null)"

# GitHub's status: each of the four components the run needs must be listed, and operational.
# Degraded, an outage and maintenance all stop; so does a status page that does not answer.
if raw=$(retry curl -fsS -m 20 https://www.githubstatus.com/api/v2/components.json); then
  if said=$(printf '%s' "$raw" | "$PY" -I -c "
import json, sys
want = ('Actions', 'API Requests', 'Git Operations', 'Webhooks')
seen = {c['name']: c['status'] for c in json.load(sys.stdin)['components'] if c['name'] in want}
missing = [n + ' not listed' for n in want if n not in seen]
bad = [n + ' ' + s for n, s in sorted(seen.items()) if s != 'operational']
print('; '.join(missing + bad))
sys.exit(1 if missing or bad else 0)
"); then pass "GitHub lists Actions, API Requests, Git Operations and Webhooks as operational"
  else stop "GitHub's status: ${said:-unreadable}"; fi
else stop "githubstatus.com did not answer: read it in a browser"; fi
if raw=$(retry curl -fsS -m 20 https://www.githubstatus.com/api/v2/incidents/unresolved.json) \
   && incidents=$(printf '%s' "$raw" | "$PY" -I -c "
import json, sys
print('; '.join(i['name'] + ' (' + i['impact'] + '; ' + (', '.join(c['name'] for c in i.get('components') or []) or 'no component named') + ')' for i in json.load(sys.stdin)['incidents']))
"); then
  if [ -z "$incidents" ]; then pass "GitHub lists no unresolved incident"
  else warn "GitHub lists unresolved incident(s); read each before the dispatch: $incidents"; fi
else stop "githubstatus.com's unresolved incidents could not be read"; fi

# The reads the hour depends on, end to end (the "now" investigation, C5). On 2026-12-03 GitHub's
# status page listed every component operational while its API answered HTTP 502 and 503 and job
# listings ran past its ~11 s gateway timeout. So the newest completed dry run of confirm.yml is read
# as the run checker will read the attempt: one page of 32 jobs, one job's log, one artifact's zip.
# A read that fails three tries, or takes over 8 s, warns: the checker retries and pages, so this
# predicts a slow hour, not a failed one.
timed() {  # "<seconds> <ok|failed>" for the command; a transient failure is tried again, as above
  local start n err
  err="$(mktemp)"
  start=$(date +%s%N)
  for n in 0 1 2; do
    if "$@" > /dev/null 2>"$err"; then
      rm -f "$err"; echo "$(( ($(date +%s%N) - start) / 1000000000 )) ok"; return 0
    fi
    grep -Eq "$TRANSIENT" "$err" || break
    [ "$n" -lt 2 ] && backoff "$n"
  done
  rm -f "$err"
  echo "$(( ($(date +%s%N) - start) / 1000000000 )) failed"
}
probe_run=$(retry gh run list --repo "$SLUG" --workflow confirm.yml --status completed --limit 30 \
  --json databaseId,displayTitle --jq '[.[] | select(.displayTitle | startswith("confirm dry-run"))][0].databaseId')
if [ -n "$probe_run" ] && [ "$probe_run" != null ]; then
  probe_job=$(retry gh api "repos/$SLUG/actions/runs/$probe_run/jobs?filter=all&per_page=1&page=1" --jq '.jobs[0].id')
  probe_artifact=$(retry gh api "repos/$SLUG/actions/runs/$probe_run/artifacts?per_page=1" --jq '.artifacts[0].id')
  slow=""
  for read in "jobs page|repos/$SLUG/actions/runs/$probe_run/jobs?filter=all&per_page=32&page=1" \
              "job log|repos/$SLUG/actions/jobs/$probe_job/logs" \
              "artifact zip|repos/$SLUG/actions/artifacts/$probe_artifact/zip"; do
    label=${read%%|*}; path=${read#*|}
    result=$(timed gh api "$path"); seconds=${result% *}; outcome=${result#* }
    if [ "$outcome" != ok ] || [ "$seconds" -gt 8 ]; then slow="$slow $label (${seconds}s, $outcome);"; fi
  done
  if [ -z "$slow" ]; then pass "GitHub's API answers the hour's reads (run $probe_run: a page of jobs, a log, a zip), each in 8 s or less"
  else warn "GitHub's API is slow or failing on the hour's reads, though its status page may say operational:$slow the checker retries and pages, so expect a slow hour"; fi
else warn "no completed dry run of confirm.yml to probe the hour's reads with"; fi

# The repository must be public at T (S7-D-10). GitHub's documentation says artifact attestations in
# a private repository need GitHub Enterprise Cloud, and every part attests before its upload: in a
# private repository each part would read the round and then fail. Read anonymously, as a stranger.
if raw=$(retry curl -fsS -m 20 "https://api.github.com/repos/$SLUG"); then
  if printf '%s' "$raw" | "$PY" -I -c "import json,sys; sys.exit(0 if json.load(sys.stdin).get('visibility') == 'public' else 1)"; then
    pass "the repository reads anonymously, and is public"
  else stop "the repository is not public: attestations would fail after each part reads the round"; fi
else stop "the repository does not read anonymously: it may be private (S7-D-10)"; fi

if git fetch -q origin; then
  head=$(git rev-parse origin/main)
  if [ "$head" = "$(git rev-parse "$RECORD_MERGE" 2>/dev/null)" ]; then pass "main's head is the record's merge, ${head:0:7}"
  else stop "main's head is ${head:0:7}, not the record's merge ${RECORD_MERGE:0:7}"; fi
else stop "git fetch failed: main's head is unknown"; fi

record=$(MSYS_NO_PATHCONV=1 git show "origin/main:docs/truth/confirm/attempts/$NONCE.json" 2>/dev/null)
if printf '%s' "$record" | "$PY" -I -c "
import json,sys
r=json.load(sys.stdin)
assert r['nonce']==sys.argv[1] and r['round']==34714612
assert r['freeze_c_sums_sha256']=='9a56c70c3f739cab6d8465fe8cb233481e64026a11f7f2f9c2a3b286f88ac6d6'
" "$NONCE" 2>/dev/null; then pass "the record is on main and names this nonce, R_C and freeze C's sums"
else stop "the record docs/truth/confirm/attempts/$NONCE.json is missing on main or names something else"; fi

workflow=$(MSYS_NO_PATHCONV=1 git show origin/main:.github/workflows/confirm.yml | sha256sum | cut -d' ' -f1)
if [ "$workflow" = "$DIGEST" ]; then pass "the workflow on main is the rehearsed one, ${DIGEST:0:12}"
else stop "the workflow on main is $workflow, not the rehearsed $DIGEST"; fi

# A run GitHub still shows queued can be a stale record: the outage of 2026-12-02 stranded a re-run
# request of dry run 46932691411, every job of which was complete, and a rehearse ran past it on
# 2026-12-03, so it held no concurrency slot.
# - Its jobs cannot tell it from a re-run requested minutes earlier: neither lists a job that is not
#   complete (CodeRabbit's review of #142). So the jobs are not read at all. A slow page of jobs
#   answers HTTP 502 (E-TP-26), and an unread page would stop the dispatch for nothing.
# - The run's last update tells them apart. A run GitHub has not updated for a day has had no job
#   start, finish or change in that day, and a job on GitHub's hosted runners runs at most 6 hours
#   (GitHub's documented limit). Such a run is a stale record.
# - Any other run that is not complete is live, and stops the dispatch.
# - The stranded run was last updated at 2026-12-02T17:23:37Z, and all 102 jobs of its one attempt
#   are complete (read 2026-12-08).
if rows=$(retry gh run list --repo "$SLUG" --workflow confirm.yml --limit 200 --json databaseId,status,updatedAt \
    --jq '.[] | select(.status != "completed") | "\(.databaseId) \(.updatedAt)"'); then
  live=""; stale=""; unread=""
  clock=$(date -u +%s)
  while read -r id updated; do
    [ -n "$id" ] || continue
    if ! updated_at=$(date -u -d "$updated" +%s 2>/dev/null); then unread="$unread $id"; continue; fi
    if [ $(( clock - updated_at )) -ge 86400 ]; then stale="$stale $id"; else live="$live $id"; fi
  done <<< "$rows"
  if [ -n "$unread" ]; then stop "the last update of run(s)$unread could not be read"; fi
  if [ -n "$live" ]; then stop "run(s)$live of confirm.yml are queued or running"; fi
  if [ -z "$unread$live" ] && [ -z "$stale" ]; then pass "no run of confirm.yml is queued or running"
  elif [ -z "$unread$live" ]; then pass "no live run of confirm.yml; stale record(s), untouched for a day:$stale"; fi
else stop "the runs of confirm.yml could not be listed, three tries"; fi

# Every workflow shares the account's ~20 concurrent hosted jobs. Scheduled ones start far from their
# cron times (the 04:00Z integration run began at 03:18Z on 2026-12-03), and each runs a few minutes.
# Another run at T only slows the attempt's parts, so it warns; it does not stop.
if others=$(retry gh run list --repo "$SLUG" --limit 100 --json status,workflowName \
    --jq '[.[] | select(.status != "completed" and .workflowName != "Confirmatory run") | .workflowName] | join(", ")'); then
  if [ -z "$others" ]; then pass "no other workflow is running in the repository"
  else warn "other workflows running, sharing the runners: $others"; fi
else stop "the repository's runs could not be listed, three tries"; fi

if carried=$(retry gh run list --repo "$SLUG" --workflow confirm.yml --limit 200 --json displayTitle \
    --jq "[.[] | select((.displayTitle | split(\" \") | map(select(. != \"\")) | join(\" \")) == \"confirm attempt $NONCE\")] | length"); then
  if [ "$carried" = "0" ]; then pass "no run has carried this nonce"
  elif [[ "$carried" =~ ^[0-9]+$ ]]; then
    # The plan job refuses a nonce only if another run carrying it started a part (#127, #138). A run
    # refused before any part leaves the nonce usable, and the plan's recovery dispatches it again
    # (CodeRabbit's review of #142). This check cannot tell the two apart without reading jobs, so
    # it stops, and says what to read.
    # What it says is decided at the end, once every other check has run (below).
    carried_runs="$carried"
  else stop "the runs that carried this nonce could not be counted (read: '$carried')"; fi
else stop "the runs of confirm.yml could not be listed to look for this nonce, three tries"; fi

# The blind words' own timestamp (the second A7 review, finding 5). The page claims only that the
# words were committed before the round, which GitHub's merge time and the Software Heritage save
# witness; the Bitcoin block is a third witness. A copy of the proof is upgraded from the calendars
# (the repository is not touched), then each attested block is checked on two explorers. Nothing at
# T-60 can move that block, so a late or missing one warns and is recorded; it does not stop.
# - The proof must commit to these very bytes first: an older proof beside changed sums would verify
#   its own block (CodeRabbit's review of #142).
# - That the block existed before the round is shown by the check run before the round
#   (`btc_check.py --before`, on 2026-12-10, in the record). A block's header time is no bound, and
#   at T-60 the explorers serve it after the round, so this check says only that it is in Bitcoin.
work=$(mktemp -d)
if MSYS_NO_PATHCONV=1 git show origin/main:docs/truth/proof/SHA256SUMS-BLIND > "$work/SHA256SUMS-BLIND" 2>/dev/null \
   && MSYS_NO_PATHCONV=1 git show origin/main:docs/truth/proof/SHA256SUMS-BLIND.ots > "$work/SHA256SUMS-BLIND.ots" 2>/dev/null; then
  # OTS_PY: a Python with opentimestamps 0.4.5, in its own environment, never a dependency of
  # the repository (E-TP-09; scripts/attempt_ops/README.md).
  OTSPY="${OTS_PY:-}"
  # The helpers reach calendars and block explorers, never GitHub, so they run without the owner's
  # token: it is exported above for gh, and a child inherits it otherwise (CodeRabbit's sixth
  # review of #142).
  otspy() { env -u GH_TOKEN "$OTSPY" -I "$@"; }
  if [ -z "$OTSPY" ] || ! otspy -c "import opentimestamps" 2> /dev/null; then
    warn "the blind words' stamp was not checked: set OTS_PY to a Python with opentimestamps 0.4.5 (scripts/attempt_ops/README.md)"
  elif ! otspy "$HERE/ots_info.py" "$work/SHA256SUMS-BLIND" "$work/SHA256SUMS-BLIND.ots" > "$work/info.txt" 2>&1; then
    warn "the blind words' proof on main does not commit to SHA256SUMS-BLIND on main ($(grep -m1 '^File sha256' "$work/info.txt")): its block would witness other bytes; record it"
  else
    otspy "$HERE/ots_upgrade.py" "$work/SHA256SUMS-BLIND" "$work/SHA256SUMS-BLIND.ots" > "$work/upgrade.txt" 2>&1
    upgraded=$?
    if [ "$upgraded" != 0 ] && [ "$upgraded" != 2 ]; then
      warn "the blind words' proof could not be upgraded (exit $upgraded: $(tail -1 "$work/upgrade.txt")): record it"
    elif ! otspy "$HERE/ots_info.py" "$work/SHA256SUMS-BLIND" "$work/SHA256SUMS-BLIND.ots" > "$work/info.txt" 2>&1; then
      warn "the upgraded proof no longer commits to SHA256SUMS-BLIND on main: record it"
    elif otspy "$HERE/btc_check.py" "$work/SHA256SUMS-BLIND.ots" > "$work/btc.txt" 2>&1; then
      pass "the blind words' stamp commits to SHA256SUMS-BLIND on main and is in Bitcoin: $(grep '^EARLIEST' "$work/btc.txt"). The record's check before the round shows it was there before the round"
    else
      warn "the blind words' stamp is not shown in Bitcoin ($(tail -1 "$work/btc.txt")): record it"
    fi
  fi
else stop "SHA256SUMS-BLIND or its proof is missing on main"; fi

# A carried nonce's recovery is offered only when every other check passed, this one excepted, the
# blind words' block included: dispatch.sh looks for neither a live run nor the proof again, so a
# nonce left usable by a refused run must never invite a dispatch past another check's stop
# (CodeRabbit's sixth review of #142, and its review of #148).
if [ -n "${carried_runs:-}" ]; then
  if [ "$failed" = 0 ]; then
    stop "$carried_runs run(s) already carried this nonce. If no part job of any of them started, the plan job allows the nonce again: confirm that on GitHub, then run dispatch.sh. If one did, the nonce is spent. Read the plan before anything else"
  else
    stop "$carried_runs run(s) already carried this nonce, and another check stopped too. Clear that check first: whether the nonce is still usable is weighed only when every other check passes. Read the plan before anything else"
  fi
fi

echo
if [ "$failed" = 0 ]; then
  echo "Every check passes. Run this script again at T-5 (04:25Z), just before the dispatch."
  echo "The one dispatch, after the operator's written yes:"
  echo "  bash scripts/attempt_ops/dispatch.sh $NONCE $head"
  echo "It stops unless the owner's login gives a token and main's head, read from GitHub just before, is still"
  echo "the record's merge. Then it finds the new run and checks its head commit (CodeRabbit's review of #142)."
  echo "If the dispatch errors, it looks for the run for two minutes and never dispatches again itself (E-TP-27)."
  echo "Watch jobs' status only. If a job fails, re-run with: bash scripts/attempt_ops/rerun_failed.sh <run id>"
  echo "NEVER 'Re-run all jobs' (the first choice in GitHub's re-run menu): it deletes about half the run's artifacts (F-65)."
  echo "The moment the run completes: bash scripts/attempt_ops/after_run.sh <run id> $NONCE $DIGEST"
else
  echo "A check stopped the attempt. Nothing was dispatched; R_C does not expire."
fi
exit "$failed"
