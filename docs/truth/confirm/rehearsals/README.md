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
| 46932670441 | `confirm rehearse` on `main` at `110c5cc`, the workflow with the guard against a second read (sha256 `45c5c4b1...`), 2026-12-02T17:16:55Z to 17:17:21Z | Every check passes; all three relays verified the round | `archive/46932670441/` |
| 46932691411 | `confirm dry-run` at `110c5cc`, 2026-12-02: cancelled after 40 parts. Its re-run of the failed jobs was stranded by GitHub's Actions outage and never became an attempt; GitHub still shows it queued | Gathered only: its job listing is the record of how GitHub lists a cancelled run (jobs cancelled while queued have no steps and no log) | `archive/46932691411/` |
| 47029854670 | `confirm rehearse` at `110c5cc`, 2026-12-03T03:43:43Z to 03:44:06Z, dispatched to learn whether the stranded run held the concurrency group: it ran at once | Every check passes | `archive/47029854670/` |
| 47030019669 | `confirm dry-run` at `69dced2`, 2026-12-03T03:45:04Z to 04:24:50Z: cancelled after 40 parts and completed with `gh run rerun --failed` (attempt 2) | Every check of the repaired checker (#130) passes, reading GitHub's copies and ghost records of a re-run. Its results equal freeze C's frozen records in every computed field | `archive/47030019669/` |
| 47099126680 | `confirm rehearse` on `main` at `ab0e55b`, the workflow whose every job first asks whether the run holds its artifact (#135; sha256 `b2b5a907...`), 2026-12-03T11:46:18Z to 11:48:04Z | Every check passes (the checker at `ab0e55b`); all three relays verified the round | `archive/47099126680/` |
| 47099664734 | `confirm dry-run` at `ab0e55b`, 2026-12-03T11:49:46Z to 12:08:15Z | Every check passes (#137's checker, `9e9242f`, which pins this run's `plan.py`), after three checks of the earlier checker could not finish on GitHub's transient errors. Its results equal freeze C's frozen records in every computed field, though its jobs ran on two runner images | `archive/47099664734/` |
| 47102719313 | `confirm dry-run` at `38215f5`, the re-run exercise: cancelled after 32 parts (2026-12-03T12:16Z), completed with `gh run rerun --failed` (attempt 2), then re-run whole twice under #135's guard (attempts 3 and 4, 12:29Z and 15:34Z) | **Fails, as it must** (#140's checker, `ed510dc`; failing: workflow, jobs, artifacts, parts). In the whole re-runs 45 and then 40 parts launched again after their upload: the defect #138 repairs (truth session 7, F-63). `part-W-S2-9`'s zip answers HTTP 500 to every download (F-67), and today's pin of `plan.py` is not this run's | `archive/47102719313/` |
| 47155482777 | `confirm dry-run` at `43d8c30`, #138's guard: 2026-12-03T16:51:01Z to 17:16:04Z, 102 jobs; then re-run whole on 2026-12-07 at 14:23Z, the proof by intervention | The jobs check passes (#140's checker, `ed510dc`): 102 re-run executions, 101 of them launching nothing (the plan job's preflight launches in every attempt), so no part read the round twice. The artifact and parts checks fail, as they must: the whole re-run deleted 53 of the run's 102 artifacts (F-65), and `part-W-d1-N-9`'s zip answers HTTP 500 (F-67). Every log of both attempts, the 47 parts GitHub still serves and 49 verified attestations are kept | `archive/47155482777/` |

Each run was checked with the run checker as it stood when it was archived. The runs from 47099126680 on are the guarded workflow's on `main`. #138 changed the pinned `plan.py`, so today's checker refuses every run made before `43d8c30` on that rule alone; 47099664734 was checked with #137's checker, which pins its `plan.py`. A whole re-run deletes about half of a run's artifacts, which do not come back (F-65): never re-run a whole confirmatory run, and archive a run the moment it completes. Every run from 46677810878 to 47030019669 predates
the guard that makes a re-run of a job whose artifact the run already holds launch nothing
(`.github/confirm/plan.py held`), which today's checker requires in every execution that succeeds,
with the workflow's helpers pinned by their sha256; today's checker refuses each of them on that rule
alone. The first two also predate the guard against a second read (#127). To check one of them
again, use the run checker at the commit that archived it.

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
