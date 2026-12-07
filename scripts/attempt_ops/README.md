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
| `btc_check.py <file.ots> [--before <time>]` | Dec 10, T-60 | Checks every attested block on two explorers: the header hash, the merkle root against the attested message, the work and the explorers' agreement. With `--before`, it requires the earliest block's time, plus Bitcoin's two hours of tolerance, to be before the given time. |
| `t_minus_60.sh <nonce> <record merge> <digest>` | T-60, T-5 | Runs every check before the dispatch, read-only, each line PASS, WARN or STOP. Among them: the repository is public, GitHub's status, an end-to-end probe of the hour's reads, `main`'s head, the record, the workflow's digest, no live run, and the blind words' block. At the end it prints the one dispatch command. |
| `rerun_failed.sh <run id>` | If a job fails | Issues only `gh run rerun <id> --failed`, never a whole re-run, which deletes about half of a run's artifacts (E-TP-25). After an error, it reads the run's attempt before asking again (E-TP-27). |
| `after_run.sh <run id> <nonce> <digest>` | The moment the run completes | Runs `python -m scripts.check_run` with `--archive` on a results branch, prints the verdict, and copies the results files. It may be run again after a transient failure. |

## The OpenTimestamps environment

The `ots_*` and `btc_check` helpers import `opentimestamps`, which is LGPL-3. Per E-TP-09 it is a
tool, never a dependency of this repository. Install it into a separate virtual environment, at
the pins sessions 6 and 7 used:

```
python -m venv <dir>
<dir>/Scripts/python -m pip install opentimestamps==0.4.5 python-bitcoinlib==0.12.2 pycryptodomex==3.24.2
```

(`bin/python` in place of `Scripts/python` on Linux and macOS.) Run the helpers with that Python and
`-I`. `t_minus_60.sh` finds it through `OTS_PY=<dir>/Scripts/python.exe`, and warns if it is unset.
The `ots` command-line tool is not used: on Windows it does not start (E-TP-09).

## The runner's environment, for the Dec 10 `check_attempt`

`scripts/confirm/run.py` imports NumPy when loaded. Use a Python 3.11 with the run's hash-locked
packages, either the repository's `.venv` or a fresh one:

```
python -m pip install --require-hashes --only-binary :all: -r .github/confirm/requirements.txt
```
