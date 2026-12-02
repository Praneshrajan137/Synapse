"""The run checker: a finished confirmatory run, checked and archived (truth session 7, A3).

``python -m scripts.check_run --run <id> --mode <rehearse|dry-run|attempt> [--nonce <n>]
[--workflow-sha256 <digest>] [--results <dir>] [--archive <dir>]``

Freeze C fixes the command every part and merge of an attempt starts with, and states that nothing
inside a process can tell which script started it (truth session 6, F-60). So the command is checked
where it is decided: in the run's public log, before any number is published (S6-D-20). GitHub
deletes a public repository's runs, logs and artifacts after at most 90 days, so this also writes an
archive that outlives them. It reads the run through GitHub's API (``gh``) and checks:

- **the run:** the workflow file, ``main``, a hand dispatch, completion, the title naming the mode
  and nonce, and the commit on ``origin/main``;
- **the workflow file at that commit:**
  - its digest, equal to the rehearsed one when given;
  - every invariant of ``.github/confirm/shape.py``;
  - freeze C's sums there, equal to the digest anchored in Bitcoin;
- **every job, every attempt included:** its command, read from its log, equal to the fixed command
  with the arguments its matrix entry implies; freeze C's checker before it; nothing else running
  Python but the hash-locked install and the workflow's helpers; a re-run allowed only where the
  earlier attempt failed before its upload; the runner image;
- **every artifact:** the zip's digest equal to GitHub's record of it, and each part's sha256 among
  the results' own record of its parts, exactly;
- **every part and the merge:** imported as the frozen launcher arranges, with the imports digest
  recomputed from the sums at the run's commit; numpy 2.4.4; CPython 3.11.18; this run, this commit,
  this repository; this attempt's nonce, round and signature;
- **every attestation:** verified by ``gh attestation verify``, pinned to the workflow, ``main``,
  the commit and GitHub's runners, and its certificate naming this repository by its numeric id;
- **no other run carrying the nonce started a part.**

Each check is shown failing on a planted mismatch of its kind in ``tests/check_run``.
"""
