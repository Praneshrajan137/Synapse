# scripts/attempt_ops: the confirmatory attempt's hour, and the steps before it

These are the operator's tools for truth session 7's plan: the blind sums and their timestamp
(Dec 9 and 10), the checks at T-60 and T-5, the one safe re-run, and the archive the moment the run
completes (`docs/truth/log/session-07.md`, "The attempt's plan, amended after the review"). They
were kept in a git-ignored scratch folder until a review of the record (CodeRabbit, PR #129) showed
that a successor with a clean checkout could not follow the plan without them. None of them is part
of the frozen runner, and none reads drand's round R_C: the attempt reads it only inside its own
workflow run.

No account is written in them. Each shell script reads the repository and its owner from the
`origin` remote (`github.com/<owner>/<repo>`), and takes every token from the owner's login stored in
the GitHub CLI, one command at a time (`gh auth token --user <owner>`). No token is printed or
written to a file.

| Script | When | What it does |
|---|---|---|
| `blind_sums.py <commit> <nonce> <out>` | Dec 9 | Writes `docs/truth/proof/SHA256SUMS-BLIND`: the sha256 of every blind artifact and of the attempt record, as git stores them at `<commit>`, as exact LF bytes. It refuses to overwrite. |
| `ots_stamp.py <file>` | Dec 9 | Stamps the file with OpenTimestamps through the library, asking only the four whitelisted calendars. It needs at least two of the four. |
| `ots_info.py <file> <file.ots>` | Dec 9, 10 | Shows the digest the proof commits to and its attestations. Before committing, compare it with `git cat-file blob :<file>`, the staged blob. |
| `ots_upgrade.py <file> <file.ots>` | Dec 10, T-60 | Upgrades a pending proof from the calendars once Bitcoin has confirmed it. |
| `btc_check.py <file.ots> [--before <time>]` | Dec 10, T-60 | Checks every attested block on two explorers: the header hash, the merkle root against the attested message, the work and the explorers' agreement. A block's header time is set by its miner and does not bound when the block existed. With `--before`, it requires every explorer to have served a verified block before the given time, by the server's own HTTP `Date`. So it can pass only when it runs before that time: on Dec 10, not at T-60 (CodeRabbit's review of #142). |
| `t_minus_60.sh <nonce> <record merge> <digest>` | T-60, T-5 | Runs every check before the dispatch, read-only, each line PASS, WARN or STOP. Among them: the repository is public, GitHub's status, an end-to-end probe of the hour's reads, `main`'s head, the record, the workflow's digest, no live run, and the blind words' block. A run counts as live unless GitHub has not updated it for a day: a job on GitHub's hosted runners runs at most 6 hours, and a re-run requested minutes earlier lists no open job, so the jobs cannot tell a stale record from a live run. The blind words' block counts only if the proof commits to the sums on `main`. At the end it names the one dispatch, `dispatch.sh`. |
| `dispatch.sh <nonce> <record merge>` | T, after the operator's yes | The one dispatch. It stops unless the owner's login gives a token and `main`'s head, read from GitHub just before, is the record's merge. It then finds the run that carries the nonce, for up to two minutes, even after an errored dispatch, and never dispatches a second time itself. If the run is on another commit, it prints the command that cancels it before any part starts. |
| `rerun_failed.sh <run id>` | If a job fails | Issues only `gh run rerun <id> --failed`, never a whole re-run, which deletes about half of a run's artifacts (E-TP-25). After an error, it reads the run's attempt before asking again, and stops if no read succeeds (E-TP-27). |
| `after_run.sh <run id> <nonce> <digest>` | The moment the run completes | Runs `python -m scripts.check_run` with `--archive` on a results branch, prints the verdict, and copies the results files. It may be run again after a transient failure. Each try archives into a folder of its own, and an earlier try's archive is kept beside the new one, never overwritten. |

The hour itself needs someone, or something proven, to start it. On 2026-12-11 an unattended start at
00:05Z was planned through a scheduled task that the app refused to create, and nothing else started
it (F-69, E-TP-30): the attempt ran at 06:27Z with the operator present. Arrange the start, and see
it fire on a harmless dry start, before the hour; a refused scheduler is a stop to report that day.
In Git Bash, `git show <rev>:<path>` needs `MSYS_NO_PATHCONV=1` (E-TP-29).

## The OpenTimestamps environment

The `ots_*` and `btc_check` helpers import `opentimestamps`, which is LGPL-3. Per E-TP-09 it is a
tool, never a dependency of this repository. Install it into a separate virtual environment, at
the pins sessions 6 and 7 used, with Python 3.11 or later (`btc_check.py` uses `datetime.UTC`):

```
py -3.11 -m venv "<dir>"
"<dir>/Scripts/python" -m pip install opentimestamps==0.4.5 python-bitcoinlib==0.12.2 pycryptodomex==3.24.2
```

On Linux and macOS, use `python3.11 -m venv <dir>`, and `bin/python` in place of `Scripts/python`.
Run the helpers with that Python and `-I`. `t_minus_60.sh` finds it through `OTS_PY`, which must
reach the script: `export OTS_PY="<dir>/Scripts/python.exe"` first (`"<dir>/bin/python"` on Linux
and macOS; the quotes keep a path with spaces whole), or put the assignment on the same line as the
command. Unset, the script warns and skips the stamp.
The `ots` command-line tool is not used: on Windows it does not start (E-TP-09).

## The runner's environment, for the Dec 10 `check_attempt`

`scripts/confirm/run.py` imports NumPy when loaded. Use a Python 3.11 with the run's hash-locked
packages, either the repository's `.venv` or a fresh one:

```
python -m pip install --require-hashes --only-binary :all: -r .github/confirm/requirements.txt
```
