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
# exists, and the checker rewrites the archive in place (the second A7 review, finding 7). It
# commits nothing. It prints the checker's verdict first, then copies the results, and leaves the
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
LOGS="$(mktemp -d)"
echo "checking run $RUN ($MODE ${NONCE:-}) against the rehearsed workflow ${DIGEST:0:12}..."
set +e
"$PY" -m scripts.check_run --run "$RUN" --mode "$MODE" "${NONCE_ARGS[@]}" \
  --workflow-sha256 "$DIGEST" --archive "$ARCHIVE" > "$LOGS/report.out" 2> "$LOGS/report.err"
verdict=$?
set -e
if [ ! -f "$ARCHIVE/report.json" ]; then
  echo "the checker wrote no archive (exit $verdict); its error:"; tail -5 "$LOGS/report.err"
  echo "a transient error (an HTTP 5xx, a timeout) is retried by running this script again"
  exit 1
fi
"$PY" -I -c "
import json,sys
r=json.load(open(sys.argv[1], encoding='utf-8'))
print('run checker:', 'PASSES IN FULL' if r['ok'] else 'DOES NOT PASS')
for c in r['checks']: print(' ', 'ok ' if c['ok'] else 'NO ', c['name'], '|', c['detail'][:150])
" "$ARCHIVE/report.json" || echo "the report could not be read as JSON: read $ARCHIVE/report.json"
mkdir -p docs/truth/confirm/results
for world in W W-d1; do
  source="$ARCHIVE/results/$LABEL-$world.json"
  if [ -f "$source" ]; then
    cp "$source" "docs/truth/confirm/results/$LABEL-$world.json"
  else
    echo "no results file $source: the merge's artifact is not in the archive; read the report"
  fi
done
echo "files: $(find "$ARCHIVE" -type f | wc -l) in $ARCHIVE; results in docs/truth/confirm/results/"
echo "next: read the report; commit the archive and results; open the results pull request;"
echo "      before it merges, re-run the checker with --results docs/truth/confirm/results"
exit "$verdict"
