# docs/truth/confirm/rehearsals - the runs before the confirmatory round, archived

GitHub deletes a public repository's workflow runs, logs and artifacts after at most 90 days. These
are the runs that rehearsed the confirmatory run before its round (truth session 7, A4), kept here
by `python -m scripts.check_run` (`scripts/check_run/`). Every file is the run's own bytes or a
deterministic extract of GitHub's records, and `.gitattributes` keeps them out of line-ending
conversion, so every digest below checks on any checkout.

| Run | What it was | What was checked | Folder |
|---|---|---|---|
| 46677810878 | `confirm rehearse`, `.github/workflows/confirm.yml` on `main` at `761b61b`, 2026-12-01T15:20:02Z to 15:21:26Z. The preflight on past round 34052212 | Every check of the run checker passes; all three relays verified the round | `archive/46677810878/` |
| 46677876666 | `confirm dry-run`, the same workflow and commit, 15:20:21Z to 15:46:36Z. 100 parts and the merge on PREREG-1's development seeds D3 | Every check passes, all 103 attestations included. Its results equal freeze C's frozen dry-run records in every computed field | `archive/46677876666/` |
| 46564305741 | Session 6's dry run, the one freeze C's records cite: `.github/workflows/session6-launch.yml` on `compute/s6-launch` at `cc512e2`, 2026-12-01T02:52:10Z to 03:04:18Z | Gathered only (`--archive-only`), every zip GitHub's recorded one. Its 100 parts are exactly the 100 whose sha256 freeze C's records list, and its merge results equal those records in every field | `archive/46564305741/` |

The dry run through the confirmatory workflow (46677876666) is also the stand-in from which the map
(`docs/truth/proof/map/`) is drawn until the confirmatory run exists.

## What each folder holds

- `report.json`: the checker's verdict on every check, with its detail.
- `run.json`, `jobs.json` (every job attempt and its steps), `artifacts.json` (each artifact's
  GitHub digest and expiry). Who dispatched is recorded only as whether it was the repository's
  owner; no account is named as a person.
- `workflow.yml`: the workflow file at the run's commit.
- `logs/<job id>.txt.gz`: every job's log, from which each job's launcher command was read.
- `parts/<part>.json.gz`: every part as the run uploaded it, gzipped (the sha256s are of the
  uncompressed bytes).
- `results/`: the merge's results files; `rehearsal.json`: the preflight's report.
- `attestations/<subject>.jsonl`: each subject's Sigstore bundle, the one the checker verified;
  `attestations.json`: each verification's result; `trusted_root.jsonl`: the trusted root it was
  verified against.

## Check it yourself

- **A part against the results.** Decompress a part and take its sha256; it is in its world's
  results file, in `parts[].sha256`.
- **An attestation, with no network.** From the run's folder, for a results file, or a part
  decompressed under its own name:

  ```
  gh attestation verify <file> -R <owner>/<repository> \
    --bundle attestations/<file name>.jsonl --custom-trusted-root trusted_root.jsonl \
    --signer-workflow <owner>/<repository>/.github/workflows/confirm.yml \
    --source-ref refs/heads/main --source-digest 761b61bcbf44046b112ff0f88fb3b21e5669af77 \
    --deny-self-hosted-runners
  ```

- **The dry run against freeze C's records.** From the repository's root,
  `python -m scripts.check_run.compare
  docs/truth/confirm/rehearsals/archive/46677876666/results/dry-run-W.json
  docs/truth/composition/dry-run-W.json` reports equality in every computed field, and likewise for
  W-d1.
- **The whole run again, while GitHub still keeps it** (until about 2027-03-01), from the
  repository's root:
  `python -m scripts.check_run --run 46677876666 --mode dry-run --workflow-sha256
  3a41a4ea19a592572aa225b3780858b4ab045f57958741925bdeb56151ada9a8`.
