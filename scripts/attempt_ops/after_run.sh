#!/usr/bin/env bash
# As soon as the confirmatory run completes (truth session 7, stage B; F-65: until the archive is
# taken the parts exist only on GitHub, and one "Re-run all jobs" deletes about half): check the run
# and archive it on a results branch, and place its results files where the frozen runner's
# "used" rule finds them. It opens the attempt's own output, which the pushed record allows; it
# asks no relay for any round.
#
#   bash scripts/attempt_ops/after_run.sh <run id> <nonce> <rehearsed workflow sha256>
#
# MODE=dry-run with an empty nonce tests it on a past dry run; PY= names the Python that runs the
# checker (the repository's .venv). Run from a clean worktree. It may be run again after a
# transient failure (the checker met an HTTP 502 in #133): it reuses the results branch when it
# exists (the second A7 review, finding 7). Each try writes its archive into a folder of its own,
# and only a complete one takes the archive's place. So an earlier try's report is never shown as
# this try's verdict, and an earlier try's archive is never overwritten: it is kept beside the new
# one, since it may hold parts that GitHub has deleted since (F-65; CodeRabbit's review of #142).
# It commits nothing. It prints the checker's verdict first, then copies the results, and leaves the
# archive and the results for the operator to read, commit and push.
set -euo pipefail
RUN="$1"; NONCE="$2"; DIGEST="$3"
MODE="${MODE:-attempt}"
PY="${PY:-python}"
case "$MODE" in attempt|dry-run) ;; *) echo "MODE is attempt or dry-run, not $MODE"; exit 2 ;; esac
export GH_TOKEN
# The repository and its owner, read from the origin remote (github.com/<owner>/<repo>): the
# owner's stored login supplies every token. No account is written into this file.
SLUG="$(git remote get-url origin)"; SLUG="${SLUG#*github.com[:/]}"; SLUG="${SLUG%.git}"
GH_TOKEN="$(gh auth token --user "${SLUG%%/*}")"
if [ "$MODE" = attempt ]; then LABEL="$NONCE"; NONCE_ARGS=(--nonce "$NONCE"); else LABEL=dry-run; NONCE_ARGS=(); fi

git fetch -q origin
BRANCH="confirm/results-${LABEL:0:8}-$RUN"
if [ "$(git branch --show-current)" = "$BRANCH" ]; then
  echo "on $BRANCH already"
elif git rev-parse -q --verify "refs/heads/$BRANCH" > /dev/null; then
  git switch -q "$BRANCH"; echo "switched to $BRANCH, made by an earlier try"
else
  git switch -q -c "$BRANCH" origin/main; echo "created $BRANCH from origin/main"
fi
ARCHIVE="docs/truth/confirm/archive/$RUN"
TRY="$(date -u +%Y%m%dT%H%M%SZ)-$$"
STAGE="docs/truth/confirm/archive/.try-$RUN-$TRY"
LOGS="$(mktemp -d)"
echo "checking run $RUN ($MODE ${NONCE:-}) against the rehearsed workflow ${DIGEST:0:12}..."
set +e
"$PY" -m scripts.check_run --run "$RUN" --mode "$MODE" "${NONCE_ARGS[@]}" \
  --workflow-sha256 "$DIGEST" --archive "$STAGE" > "$LOGS/report.out" 2> "$LOGS/report.err"
verdict=$?
set -e
# The checker writes its archive last, from what it checked, and says so on its last line: without
# that line this try's archive is missing or incomplete, whatever its exit status.
if [ ! -f "$STAGE/report.json" ] || ! grep -q '^archived [0-9]* files under ' "$LOGS/report.err"; then
  echo "this try wrote no complete archive (exit $verdict); its error:"; tail -5 "$LOGS/report.err"
  if [ -d "$STAGE" ]; then
    mv "$STAGE" "$ARCHIVE.incomplete-$TRY"
    echo "its partial archive is kept at $ARCHIVE.incomplete-$TRY: never commit it"
  fi
  if [ -d "$ARCHIVE" ]; then
    echo "$ARCHIVE is an earlier try's archive, left as it was: its report is not this try's verdict"
  fi
  echo "a transient error (an HTTP 5xx, a timeout) is retried by running this script again"
  exit 1
fi
if [ -d "$ARCHIVE" ]; then
  mv "$ARCHIVE" "$ARCHIVE.earlier-$TRY"
  echo "an earlier try's archive is kept at $ARCHIVE.earlier-$TRY: compare it, and never commit it"
fi
mv "$STAGE" "$ARCHIVE"
"$PY" -I -c "
import json,sys
r=json.load(open(sys.argv[1], encoding='utf-8'))
print('run checker:', 'PASSES IN FULL' if r['ok'] else 'DOES NOT PASS')
for c in r['checks']: print(' ', 'ok ' if c['ok'] else 'NO ', c['name'], '|', c['detail'][:150])
" "$ARCHIVE/report.json" || echo "the report could not be read as JSON: read $ARCHIVE/report.json"
mkdir -p docs/truth/confirm/results
# The results folder holds only this try's copies, since it is what gets committed: an earlier
# try's copies are moved aside first, never left beside this try's (CodeRabbit's review of #142).
for world in W W-d1; do
  copy="docs/truth/confirm/results/$LABEL-$world.json"
  if [ -f "$copy" ]; then
    mkdir -p "docs/truth/confirm/results.earlier-$TRY"
    mv "$copy" "docs/truth/confirm/results.earlier-$TRY/"
    echo "an earlier try's $copy is kept in docs/truth/confirm/results.earlier-$TRY: never commit it"
  fi
done
for world in W W-d1; do
  source="$ARCHIVE/results/$LABEL-$world.json"
  if [ -f "$source" ]; then
    cp "$source" "docs/truth/confirm/results/$LABEL-$world.json"
  else
    echo "no results file $source: the merge's artifact is not in the archive; read the report"
  fi
done
echo "files: $(find "$ARCHIVE" -type f | wc -l) in $ARCHIVE; results in docs/truth/confirm/results/"
if [ "$verdict" = 0 ]; then
  echo "next: read the report; commit the archive and results; open the results pull request;"
  echo "      before it merges, re-run the checker with --results docs/truth/confirm/results"
else
  echo "the run checker does not pass: read the report before anything else. Nothing here is ready to"
  echo "commit; the plan says what to do (a re-run of failed jobs, or a deviation)."
fi
exit "$verdict"
