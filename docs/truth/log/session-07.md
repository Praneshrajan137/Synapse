# docs/truth/log/session-07 - the running record of session 7 (the confirmatory run, the map and the proof)

Written so that a successor with none of this session's context can resume. Newest entries at the
bottom of each section. Labels as in [`../LOG.md`](../LOG.md) and session 6's record: **measured** (a
command run in this session; the command is given), **read**, **checked** (an outside page opened by
the main session that day), **snippet** (a search result only), **reported** (a subagent's return,
not re-checked), **recalled**, **inferred**, **hypothesis**, **unknown**. Identifiers: S7-M-nn
measurements, S7-D-nn decisions, F-nn findings (continuing from F-60). Two kinds of entry carry
their label by convention, since each is the same act every time. A merge note ("#N merged as X
at T: K checks passed") is **read** from GitHub's API at the merge. A count of CodeRabbit's
findings ("N findings, all held") is **reported** by CodeRabbit, and each "held" was checked
against the code here before anything was changed.

## How to resume

0. **Session 7 is closed (2026-12-11).** Its final account is under "D, E and the close" below,
   and session 8 (the kernel in the browser) starts from its own prompt. What stays open is listed
   in the final account's "Not achieved" and "Unknowns".
1. Read "State" below, then the stage you are in under "Stages". Before anything near the round,
   read the gate's section 8 (the attempt's plan) together with "The attempt's plan, amended after
   the review" under A7, which supersedes it where they differ.
2. Re-check the preservation snapshot (S7-M-03) before changing anything, by the recipe recorded
   there.
3. Outside actions are approved as listed in the gate, section 9, with the operator's answers
   S7-D-01 to S7-D-08. The attempt record's merge (O9) and the attempt itself (O10) were each
   confirmed with the operator at the time, in writing. **Both are done:** the record merged on
   2026-12-08 (#144), and the attempt ran on 2026-12-11 at 06:27Z, not at the 04:30Z this item
   first named (S7-D-15 moved it, F-69 records why it ran later still): run 48728451916, archived
   and merged with its results (#145). Resume from "State" and from stage C onwards.
4. **Never read R_C's signature outside the attempt's workflow run before the results are
   public.** They became public when #145 merged, at 2026-12-11T07:15:08Z. A relay read after that
   is still an attempt under PREREG-1 section 5, so it is announced on `main` first (stage C).
5. Subagents: at most two or three at a time, each with a cap on calls, this file written first.
   The plan's five-hour usage limit stopped two research subagents on 2026-12-01, and the second
   review on 2026-12-03; each was resumed from its transcript.
6. Commits carry the operator's global identity (F-61). Before committing, `git config
   --show-origin user.name` must name the global file, not `.git/config`.
7. Pushes and pull-request commands run as the owner, by the owner's stored login per command
   (S7-D-02); never print the token, never switch the CLI's account.

## State

- **2026-12-01, 14:23Z.** The gate is approved through plan mode (S7-D-00), with the operator's
  answers S7-D-01 to S7-D-08. #117 (freeze C) is merged as `7e2b4d5` at 2026-12-01T14:23:14Z.
  Record branch `docs/truth-session-7` (worktree `.claude/worktrees/s7-record`). Next: session 6's
  record and close (P2), then A1.
- **2026-12-01, 15:00Z.**
  - P is complete. #118 (session 6's record and close) merged as `d63fbf8`.
  - A1's proof is confirmed in Bitcoin; its pull request is #119.
  - A2's workflow is #120.
  - #119 and #120 are synced with `main` and re-running CI. Each merges green, in turn, each synced
    again after the other.
  - Next: A5 (the verifiers) while CI runs, then A4 once #120 merges.
- **2026-12-02, 06:50Z.**
  - #120 (A2) merged as `761b61b` on 2026-12-01; A4's two dispatches ran on it and passed.
  - #119 (A1) merged as `b1cd2ac`, and #121 (A5, the two verifiers) as `163296f`.
  - A3, the run checker, is #124. It passes in full on the real dry run, whose results equal
    freeze C's frozen records in every computed field.
  - Next:
    - #124 merges;
    - A4's archives (the two rehearsals and session 6's frozen dry run) go in one pull request;
    - A6's stand-in map is built from those archived parts.
- **2026-12-02, 07:10Z.**
  - #124 (A3) merged as `f04a3f8`. The three archives are #125, whose CI is running.
  - Session 6's compute branches are tagged.
  - A6 is committed locally on `feat/proof-map` and waits for #125, because its map reads the
    archived parts.
  - The A7 review is running.
- **2026-12-02, 15:10Z.**
  - #125 (the archives) merged as `a377182`.
  - The A7 review reported 15 findings, and each was checked. The repairs are in two pull
    requests: #127 (re-runs and the checker) and #128 (A6, the map and its words).
  - The attempt's plan is amended under A7.
  - Next:
    - #127 merges; then `rehearse`, and a `dry-run` cancelled mid-parts and completed with
      `gh run rerun --failed`, on `main`; then the checker on both;
    - #128 merges.
- **2026-12-03, 11:00Z.**
  - #128 (A6), #131, #130 and #133 merged; `main` is `b26b883`. The run checker reads GitHub's
    real listings of a re-run, and seven runs equal freeze C's records (S7-M-28).
  - The second fresh-context review, of everything changed since the first, is running.
  - #134 keeps the blind sums' bytes exact: an OpenTimestamps proof commits to exact bytes, and two
    Windows defaults rewrite them (S7-M-29).
  - Next:
    - act on the review's findings;
    - #129 (this record and ADR-065) merges before the attempt record;
    - Dec 9 and Dec 10 as in "The attempt's plan, amended after the review".
- **2026-12-07, 15:00Z.**
  - #136, #138 and #137 merged; `main` is `8e8ac0b`.
  - The "now" investigation (S7-D-09) proved three defects in the run's machinery:
    - #135's re-run guard failed open (F-63). Repaired in #138, and proven by intervention: 0
      relaunches where the old guard gave 45 and 40 (S7-M-35).
    - The run checker could not finish against GitHub as it behaved (F-64). Repaired in #137: the
      run it could not check passes in full.
    - A whole re-run deletes about half of a run's artifacts, which do not come back (F-65). This
      one is procedure: never a whole re-run, and archive the moment the run completes.
  - #129's failing check was the colour suite's flake (F-66). Repaired in #139, whose CI is running.
  - Next:
    - #139 merges;
    - the archives' pull request (the rehearse, the dry run, the exercise and the proof run);
    - this record and ADR-065 land (#129) before Dec 9;
    - Dec 9 and Dec 10 as planned, and the attempt at 2026-12-11T04:30Z.
- **2026-12-08, 06:20Z.**
  - #140 merged as `7095986`.
  - CodeRabbit now reviews with this repository's own rules (S7-D-12, S7-M-36): #143.
  - Its review of #142 gave seven findings. Five held and are repaired in `06c8697`, `0410f83`
    and `f05672e`; the other two name files this record adds. Its second review, under #143's
    configuration, gave nine more, all held, repaired in `7c4bd8c`; its third, six more, in
    `15d226b`, among them `dispatch.sh`, the one dispatch; its fourth, three more, in `c67efc6`;
    its fifth, three more, in `e25daf5`.
  - Two open pull requests claim ADR-065 (F-68). This record keeps it.
  - #143 merged as `85e87e5`, and #142 as `7a1b94e` after five reviews.
  - Next:
    - #142 merges, then this record (#129), then #143 and #141, each synced first;
    - Dec 9 and Dec 10 as in "The attempt's plan, amended after the review", then the attempt at
      2026-12-11T04:30Z.
- **2026-12-08, 11:22Z. The attempt record is written.**
  - #129 (this record, ADR-065, E-TP-24 to 28) merged as `7a920b4` at 2026-12-08T09:40:25Z.
  - #141 (the archives) merged as `3b44042` at 2026-12-08T11:21:37Z.
  - `python -m scripts.confirm.attempt` ran on `confirm/attempt-record`, cut from `main` at
    `3b44042`. It wrote, measured,
    `docs/truth/confirm/attempts/8d6ae8ff07eee40ccbfe75eddd348ce4.json`:
    - nonce `8d6ae8ff07eee40ccbfe75eddd348ce4`;
    - created `2026-12-08T11:22:04Z`;
    - freeze C's sums `9a56c70c...`;
    - round 34714612.
  - **S7-D-13 (2026-12-08).** The record is written a day ahead of the plan's Dec 9, on the
    operator's words "Yes, do it today". The day is margin: for the stamp's block, and for any
    repair that the record pull request's review asks of a file the blind sums list.
  - Commit 1 holds the record and this entry. The blind sums and their stamp follow in commit 2.
    From commit 1 this file is listed in the blind sums, so it changes no further until the
    results.
  - This commit also labels three results that CodeRabbit's last review of #129 found
    unlabelled. It also states the label convention for merge notes and for CodeRabbit's
    finding counts.
  - Next: Dec 10, as in "The attempt's plan, amended after the review".
- **2026-12-08, after 11:22Z.** Written on 2026-12-11, after the results were public, because this
  file is listed in the blind sums (see "The changes against the blind sums" under B and C below).
  These entries were measured on 2026-12-08 by the conversation that ran stages P and A. Here they
  are **read** from that day's outputs, each named, or **recalled** where only that conversation's
  continuation prompt and the session memory record them.
  - **S7-D-14 (2026-12-08; recalled, as the continuation prompt quotes it).** The operator's written approval, verbatim: "I fully, entirely
    approve and give you all the access to do the following and finish it, wisely." It covered
    four things:
    1. upgrading the stamp and running `btc_check --before`, committed to #144;
    2. merging #144, after which nothing is pushed to any branch with CI until the results are
       archived;
    3. Software Heritage save #1, and `check_attempt` on a fresh clone of `main`;
    4. the attempt.
  - The blind sums' proof was upgraded from the alice and bob calendars to Bitcoin block 979279
    (`000000000000000000000465931ed1741fab1261438e8dfcfa898213e616423b`). The catallaxy and finney
    attestations stayed pending. `btc_check.py --before 2026-12-11T00:00:00Z` passed: both explorers
    served the verified block by 2026-12-08T15:09:34Z, by their own HTTP `Date` (read: the output,
    verbatim, in the message of commit `8d0f16d`).
  - #144 (the attempt record, the blind sums and their proof) merged as `3c2756c` at
    2026-12-08T15:26:30Z. The freeze began then.
  - Software Heritage save #1 (O11, S7-D-07), anonymous, through
    `archive.softwareheritage.org/api/1` (read: `.gl_scratch/session-7/swh/save1-summary.txt` and
    the raw answers beside it, git-ignored):
    - requested at 2026-12-08T15:26:52Z, request 2742171;
    - full visit at 15:26:56Z;
    - snapshot `swh:1:snp:f62db721335054bd36ba4e9c94701eddbc6fc61f`, whose `main` is `3c2756c`;
    - revision `swh:1:rev:3c2756cab3ed4c5b9fc4541f0e71348d5121d978`;
    - the blind sums `swh:1:cnt:faef25d566111afb0fa48374ffce1564b967c103`: 3297 bytes, sha256
      `79440598...ae45`, the stamped digest.
  - `check_attempt('8d6ae8ff07eee40ccbfe75eddd348ce4')`, on a fresh clone of `main`, printed "OK
    freeze C holds" and the record: commit `3b44042`, created 2026-12-08T11:22:04Z, freeze C's
    sums `9a56c70c...`, round 34714612 (read: `.gl_scratch/session-7/check_attempt.out`).
  - The T-60 rehearsal at 15:28Z (read: `.gl_scratch/session-7/t60-rehearsal-2026-12-08.txt`):
    the clock was the only STOP, and one allowed WARN
    (other workflows running) stood beside a PASS on every other line.
  - **S7-D-15 (2026-12-08; recalled, as the continuation prompt and the memory record it).** The
    operator moved the attempt from 04:30Z to the earliest moment,
    2026-12-11T00:05Z (05:35 IST). Their words: "Dec 11 (05:35 IST)".
  - The unattended start at 00:05Z was never arranged: F-69, under B and C below.
- **2026-12-11, 07:20Z. The attempt ran, and its results are on `main`.**
  - The attempt ran with the operator present, under this session's continuation prompt (S7-D-16).
    Its full account is S7-M-37, under B and C below:
    - `confirm.yml` was dispatched once at 06:27:37Z, as run 48728451916, after T-60 and T-5
      (13 PASS each) and the operator's written yes, "Yes, dispatch once";
    - it completed at 06:41:03Z (the archived `run.json` and its last job; the 2-minute status
      watch saw it at 06:42:18Z), with 102 of 102 jobs succeeding and no re-run;
    - the run checker passes in full, with and without `--results`.
  - #145 (the archive and the results, exactly) merged as `cc5eef7` at 2026-12-11T07:15:08Z. The
    freeze ended, and the results are public.
  - Software Heritage save #2 was requested at 07:15:22Z (request 2749480).
  - Both verifiers pass on the committed results (S7-M-38).
  - This commit announces stage C's relay reads (S7-D-17). They run only after it is on `main`.
  - Next: the relay reads; the map (stage D) on its own branch; the proof page's proxy read (E);
    the deferred follow-ups; the close.
- **2026-12-11, about 10:30Z. Session 7 is closed.**
  - #147 (the map) merged as `9bedf8b` at 07:46:08Z; #148 (the ops follow-ups) as `bcf63c3` at
    08:04:05Z; #146 (the record through stage C and the relay announcement) as `89b9127` at
    10:06:48Z.
  - The relays were read after #146 merged, and all four agree with the committed signature
    (S7-M-39).
  - The map is on `main`, `--check` passes on this laptop and on Linux CI, and the macOS probe
    passed (S7-M-40).
  - The proxy reader is S7-M-41, CONSORT 2025 is S7-M-42, and Software Heritage save #2
    succeeded.
  - The close's measurements, the panel, the scorecard and the final account are under "D, E and
    the close". The human cold read is unverified until the operator names a reader.

- **2026-12-12, 04:15 to 04:30Z. Stage E completed by a stand-in reader (S7-D-18, S7-M-45).** No
  human reader is available. The operator decided a model reader stands in for the person stage E
  names. Scored against pass criteria fixed before the read, the stand-in passes all three questions,
  with one imprecision recorded (word for word, 2 of 3). Stage E is accepted under that decision; against the original wording (a person), the
  human cold read remains undone. See "Stage E, by a stand-in reader" after the final account.

## Decisions of this session

- **S7-D-00 (2026-12-01). The gate is approved**, through plan mode, with its outside actions as
  listed in its section 9. The operator's answers S7-D-01 to S7-D-08, asked in plan mode before
  approval, are recorded verbatim in the gate's section 9.
- **One order changed at execution, before any commit:** the authorship repair (P4) ran first, so
  no commit of this session carries the placeholder identity, and this record's branch was cut
  after #117 merged, so it starts from a `main` that holds freeze C.

## Stages

### P. Session 6's close, taken over

- **S7-M-06 Freeze C is on `main` (measured 2026-12-01).**
  - **The merge.** #117 was re-checked immediately before merging: its head `bed5e1b` contained
    `origin/main` (`e6b1b40`), mergeable CLEAN, no failing check. It was merged as the owner with
    `--match-head-commit bed5e1b`, as **`7e2b4d5`** (`Merge PR #117: ...`) at **2026-12-01T14:23:14Z**.
    That server-side merge time is freeze C's GitHub time witness: 9 days, 9 hours and 37 minutes
    before R_C.
  - **The checks.** A fresh `--depth 1` clone of GitHub's `main` (head `7e2b4d5`) ran all four
    checkers with `-I`, and every one held. Freeze C's launcher tick reads "the dry run's parts and
    merges that recorded importing as it arranges: 102 of 102, and the digest".
- **F-61 repaired (2026-12-01).** `git config --local --unset user.name` and `user.email` were run
  in the main checkout; `git config --show-origin user.name` now names the global file.
- **S7-M-07 Session 6's record landed (2026-12-01).**
  - **The landing.** On `docs/truth-session-6`: `main` merged in (`c6aab91`, no conflict). Session
    6's drafted close was appended verbatim before the appendices by a script that requires each
    replacement to match exactly once (`ad6f154`). It carries three marked changes:
    - the merge facts fill the placeholder;
    - "12 days before the round" becomes the measured 9 days 9 hours;
    - a State and a Stages entry record the merge.

    E-TP-21's last sentence now says the bytecode rules were removed (S6-D-18) and the launcher
    reads no cache (S6-D-17).
  - **Checked.** The add-only gate passed (D1's upgraded proof keeps its digest), `doc_truth` 20 of
    20, the four checkers held with `-I`, and `git diff --check` was clean.
  - **The merge.** Pushed as the owner; #118's checks: 19 passed, 3 skipped. Merged as **`d63fbf8`**
    at 2026-12-01T14:55:26Z, its head containing `main`.
- **P3.** The prompt's placeholder line is filled in the git-ignored file: "PR #117, merged as
  7e2b4d5 at 2026-12-01T14:23:14Z (by session 7, S7-D-01)". The prompt's sha256 moved from
  `eebccd07...` (as read at the session's start) to `4232adb0...`.

### A1. Freeze C's proof, confirmed in Bitcoin (#119)

- **S7-M-08 The upgrade (measured 2026-12-01, 14:29Z).**
  - **The client.** A fresh venv `.gl_scratch/session-7/ots-venv` (uv, base CPython 3.11.15),
    installed from PyPI at session 6's pins: opentimestamps 0.4.5, python-bitcoinlib 0.12.2,
    pycryptodomex 3.24.2. Session 6's `ots_stamp.py`, `ots_info.py` and `btc_check.py` were copied
    there, and a new `ots_upgrade.py` follows otsclient's upgrade on the library (E-TP-09).
  - **What it asks.** Only the four calendars the stamp names, each for its own commitment.
  - **The input.** The proof was checked against `SHA256SUMS-C` as git stores it (LF, from
    `git show`): it commits to `9a56c70c...`.
  - **The answers.** All four calendars answered with Bitcoin attestations: bob **978278**, alice
    978280, finney 978298, catallaxy 978307. The proof grew to 5,125 bytes, sha256 `3f24aa69...`.
    It keeps its four pending entries, as the client does.
- **S7-M-09 Each block verified on two explorers.** `btc_check.py` ran on mempool.space and
  blockstream.info. For every one of the four blocks:
  - the header hashes to the block;
  - its merkle root is the attested message;
  - its work meets its target;
  - both explorers name the same block.

  **Freeze C's sums existed by block 978278**
  (`000000000000000000008f1f63f59b22c5832c6130c8d5ca706fc69abe19f9f7`, block time
  2026-12-01T04:30:19Z), 73 minutes after the stamp. The other blocks:
  - 978280: `000000000000000000014fa5b1fbce9fdd3f775032a30cf591b7d08b21ae667c`, 05:08:23Z;
  - 978298: `00000000000000000000472688e63796f619370d810cf214022d5be013658c61`, 07:07:54Z;
  - 978307: `0000000000000000000130e35d9c655aa930e503580c6fae976c0f2aa4a3bbdc`, 08:52:09Z.

  On the branch, freeze C's checker ticks "the OpenTimestamps proof is of these sums", and the
  add-only gate passes. Pushed as `f0300bd`, opened as #119; its checks: 19 passed, 3 skipped.

### A2. The confirmatory workflow (#120)

- **S7-M-10 The pins, re-checked by the main session (2026-12-01).** Every action tag resolves to
  the commit R1 reported, and each action's declared inputs at that commit include the ones used:
  - checkout v7.0.1 `3d3c42e5...`;
  - setup-python v7.1.0 `6d4fd22b...`;
  - upload-artifact v7.0.2 `cf430e03...` (default `archive: true`, `overwrite: false`);
  - attest v4.2.2 `1e69f48a...`.

  For A5: setup-node v7.1.0 `949feb24...` and setup-go v7.1.0 `d8cbb804...`. The repository's
  artifact retention is 90 days, the maximum allowed (`gh api .../artifact-and-log-retention`).
- **S7-M-11 The lock.** `uv pip compile --universal --generate-hashes` (uv 0.10.9) on S7-M-04's 13
  exact pins gives 13 packages and 440 file hashes. It installs with `--require-hashes
  --only-binary :all:` into a fresh Windows venv, all 13 importing.
- **The workflow and its tests** (commits `59a64b4`, `84c1bf1`): 49 tests, 23 plants each caught by
  its rule (measured).
  - One plant was first caught for the wrong reason: a dropped `-I` read as "an unexpected Python
    command". So every line that reaches the runner is now judged against the fixed command, and
    Python hidden in a shell string is caught too.
  - Self-attack before the push found one gap. The lock carries sdist hashes, so pip could have
    built a package from source on a runner. The repair is `--only-binary :all:`.
- **Gates.** `gate_surface` needed `docs/state/GATE_SURFACE.md` regenerated for the two new
  workflows (785 rows); `verify_claims` had reported the stale record as its one FAIL. After that:
  `workflow_shape_truth` passed (522 steps), `doc_truth` 20 of 20, the four checkers held, and
  ruff, the formatter and `mypy --strict` were clean.
- **Merged.** #120 merged as the owner, as **`761b61b`** at 2026-12-01T15:19:34Z (head `6fc6d86`).
  The workflow's sha256 at that commit, `3a41a4ea19a592572aa225b3780858b4ab045f57958741925bdeb56151ada9a8`,
  is the rehearsed one the run checker requires. #119 (A1) merged after it, as **`b1cd2ac`** at
  2026-12-02T05:50:02Z (head `88a21e5`).

### A4. The rehearsals on `main`, through the confirmatory workflow

- **S7-M-12 The two dispatches, both on `761b61b` (S7-D-06; read from the runs and the rehearse
  run's report).**
  - **rehearse**, run 46677810878, dispatched 2026-12-01T15:20:02Z, complete 15:21:26Z. Only the
    plan job ran, as designed. Its preflight report:
    - round 34052212 verified by all three relays (`api.drand.sh`, `api2.drand.sh`,
      `drand.cloudflare.com`);
    - freeze C's sums on `main` were `9a56c70c...`, the head was on `main`, and no results were on
      `main`;
    - numpy 2.4.4, Python 3.11.18, launched frozen, import digest `7b03ab1e...`.
  - **dry-run**, run 46677876666, dispatched 15:20:21Z, complete 15:46:36Z, 26 minutes from
    dispatch with the queue. It ran 102 jobs (the plan, 100 parts, the merge), every one on image
    `ubuntu-26.04` 20261122.9.1, and produced 102 artifacts.
- **S7-M-15 The dry run equals freeze C's frozen records (measured 2026-12-02).** For W and for
  W-d1, `python -m scripts.check_run.compare <results>/dry-run-<world>.json
  docs/truth/composition/dry-run-<world>.json` reports "equal in every computed field (analysis,
  arms, attempt, code, launches, orders_digest_by_cell, per_item, replicates, round, rows,
  shock_did, signature, world; parts' cells and replicates)". It is the sixth run to agree to the
  bit (five in S6-M-45) and the first through the confirmatory workflow.

### A5. Two independent verifiers (#121)

- **F-62 (2026-12-01). drand's own Go module would have brought a GPL-3.0 dependency.**
  `github.com/drand/drand/v2/crypto` builds a BN254 scheme whose kyber package links
  `go.dedis.ch/fixbuf` (GPL-3.0), which this repository forbids.
  - The repair: the verifier builds the scheme from drand's two crypto libraries,
    `github.com/drand/kyber` v1.3.3 (MPL-2.0) and `github.com/drand/kyber-bls12381` v0.3.5 (MIT),
    exactly as drand v2.1.8 assembles `bls-unchained-g1-rfc9380`.
  - So the plan's "drand's Go reference implementation" is drand's own crypto, assembled as drand
    does, not its module.
  - CI's licence gate checks the compiled module set, and refuses any module whose licence title
    is a GNU licence.
- **Installs (S7-D-04), documented permanently in `scripts/beacon/README.md`:**
  - Go 1.27.4 for Windows x64 from go.dev, 79,077,744 bytes, sha256 `178ab989...1e7e`, equal to
    go.dev's published checksum, unpacked in `%USERPROFILE%\tools\go1.27.4`;
  - `@noble/curves` 2.3.0 and `@noble/hashes` 2.3.0 from npm, pinned with their integrity hashes in
    `package-lock.json`.
- **S7-M-13 Three implementations agree (measured 2026-12-02 on this laptop; CI on #121).**
  - For round 34052212, Python's frozen runner, JavaScript on noble and Go on kyber give the same
    200 replicate seeds and the same bootstrap seed: seed 0 is 331397168051209365, seed 199 is
    7076702250348176731, and the bootstrap seed is 602249894193166223.
  - Each verifier also checks the sealed constants, verifies past rounds, rejects a flipped bit,
    another round, another key and another DST, and fails each planted fault in a results
    document.
  - On this laptop: `node --test` 8 of 8 (0.66 s), `go test ./...` ok (2.0 s, go1.27.4
    windows/amd64), `pytest tests/confirm_seeds` 2 passed.
  - On #121's Linux CI the seeds, noble, Go and beacon jobs passed (25 checks passed, 3 skipped).
- **Merged.** #121's head `8288d4f` contained `main` (`b1cd2ac`), the four checkers held with
  `-I`, and nothing under the closed trees changed. Merged as the owner, as **`163296f`** at
  2026-12-02T06:21:55Z.

### A3. The run checker (#124)

- **What it is.** `python -m scripts.check_run` reads a finished run of `confirm.yml` through
  GitHub's API, checks it, and with `--archive` writes what GitHub deletes after 90 days. That is
  the run and job metadata, every log, the workflow at the commit, the parts, the results, and the
  attestation bundles with their trusted root. `--archive-only` gathers another workflow's run.
  Its 37 tests fail each check on a planted mismatch of its kind (measured).
- **S7-M-14 A network cut exposed a defect before landing (measured 2026-12-02).**
  - The first version verified each attestation online.
  - During its run on the real dry run, the laptop's DNS failed (about 06:18 to 06:20Z: "lookup
    api.github.com: no such host", then an i/o timeout). The subjects it could not reach were then
    reported as "no attestation verifies", a network failure dressed as a verification failure.
  - The repair: each subject's bundle is downloaded once, and a failed download is reported with
    its reason. Each bundle is verified offline (`--bundle`, `--custom-trusted-root`) against one
    trusted root fetched once, and the archive keeps exactly the bundles and root that were
    verified.
  - Measured: a download takes 2.4 s and an offline verification 0.15 s, and a second download
    returns the same bytes.
  - With the network blocked (a dead proxy makes `gh api` fail), the archived rehearsal bundle
    re-verifies, and a copy of its subject with one byte added is refused.
- **The real runs.** The rehearse run passes every check (24 s). The dry run passes every check
  (818 s on a slow network):
  - 102 jobs, each running the fixed command on the same image;
  - 102 artifacts, each GitHub's recorded zip;
  - 100 parts and 2 results files, every part launched frozen and exactly the results' record of
    it;
  - all 103 attestations verified.
- **No account named as a person (2026-12-02).** The archive is committed to a public repository.
  The first archive's `run.json` held the dispatcher's login twice. It now records only whether the
  dispatcher was the repository's owner, by numeric id (`d510581`). A test plants another
  triggering actor and requires its login nowhere in the archive.
  - In the regenerated archives, the owner's name appears only inside the repository's own path,
    which GitHub writes into every log and certificate (as it already appears in freeze C's frozen
    records), and as the certificate's owner URI.
  - The operator's second account appears nowhere.
- **Two CI repairs before the merge.**
  - The new job ran `mypy`, which follows the checker into the frozen launcher and runner. Those
    import numpy, which the job did not install, so 535 errors were reported in 29 files; the
    checker's own code and its 37 tests passed. The job now installs the runner's hash-locked
    environment first (`9f22e1d`), reproduced beforehand in a fresh venv holding only the lock
    and the job's five packages.
  - That commit's `run:` line held an unquoted `:all:`, so `proof.yml` did not parse: the trap #120
    met. It is repaired as a block scalar (`37d80a9`) and recorded as CLAUDE.md E-TP-23. The cause
    was the order of my steps: the commit ran after the gates in one line joined by `;`, so it ran
    although they failed. Since then the gates gate the commit (`&&`, `pipefail`).
- **Merged.** #124: 21 checks passed and 3 skipped. Its head `37d80a9` contained `main`
  (`163296f`), and nothing under the closed trees changed. Merged as the owner, as **`f04a3f8`** at
  2026-12-02T06:58:37Z.

### A4, continued. The archives (#125)

- **S7-M-17 Three runs archived by the committed checker (`d510581`), measured 2026-12-02.**
  - The rehearse and dry-run runs pass every check again. Session 6's frozen dry run, 46564305741,
    was gathered archive-only (`.github/workflows/session6-launch.yml` on `compute/s6-launch` at
    `cc512e2`): every one of its 101 zips is GitHub's recorded one.
  - **Freeze C's evidence now outlives GitHub.** That run's 100 archived parts are exactly the 100
    whose sha256 freeze C's records list (50 per world). Its archived merge results are
    byte-identical to `docs/truth/composition/dry-run-{W,W-d1}.json` (sha256 `6770a514...` and
    `36f7b85a...`), so git stores each once. Its artifacts would have expired on 2026-12-31
    (S7-M-05).
  - **The archive is deterministic.** Two gathers of the dry run, about 20 minutes apart, wrote
    byte-identical parts, results, attestation bundles and trusted root.
  - **Size.** 533 files and 22 MB on disk, mostly the parts (6.5 MB gzipped per dry run).
  - `.gitattributes` keeps every archive under `docs/truth/confirm/` out of line-ending
    conversion. The README's three re-checks were each run as written:
    - a decompressed part's sha256 is found in its results;
    - its attestation verifies offline with the network blocked;
    - the comparison with freeze C's records holds.
- **#125** holds the three archives, opened after #124 merged and synced with `main`.

### Session 6's compute branches (S7-D-08, O12)

- **Tagged and pushed (2026-12-02).** Annotated tags named as the repository's earlier archives
  are, each peeling to its branch's head:
  - `archive/compute-s6-confirm-081e6d8`;
  - `archive/compute-s6-launch-cc512e2`;
  - `archive/compute-s6-measure-50924cd`;
  - `archive/compute-s6-runs-6f028c0`;
  - `archive/compute-s6-tune-765a6f1`.

  The branches are deleted at this session's close.

### A6. The map and the proof page, written blind (in progress)

- **S7-M-16 A citation checked (2026-12-02).** Scheel, Schijen and Lakens (2021), AMPPS 4(2), read
  through Crossref, OpenAlex and Semantic Scholar, which agree. The publisher's page refused an
  automated fetch (403). The paper compared 71 registered reports (as of November 2018) with 152
  standard reports in psychology, and found 96% positive results in the standard reports against
  44% in the registered ones, "analyzing the first hypothesis of each article". The template said
  "56% of their hypotheses found no support, against 4%". Those are the right complements, but the
  count covered only each paper's first hypothesis. It now gives the paper's own numbers and that
  restriction, and no longer gives the authors' suggested cause as the reason.
- **A gap closed in the recomputation.** The map renders from the committed results file. The
  first `recompute` compared only the fields it recomputes, so a planted extra field would have
  passed and could have reached the page. `differences` now refuses any field the parts do not
  determine, other than the head, the commit and freeze C's sums. It requires the sums to be the
  sealed ones and the commit to be a full hash. Each refusal is a test.
- **S7-M-18 The stand-in map, built and read cold (2026-12-02).**
  - `python -m scripts.proof_map` built the stand-in from the dry run's archived parts in 15 s, and
    the strict recomputation held. `--check` reproduced all 8 files byte for byte, also in a fresh
    venv holding only the lock, pytest, ruff and mypy (47 tests passed, `mypy --strict` clean).
  - **Read as a stranger, four phrases did not survive; each was reworded before anything was
    stamped:**
    - C3's "waste at cost" now reads "the cost of its waste", and its table cell gives the bound
      the claim needed ("needed below -14.53").
    - The C2 table cells said "against 16.02"; they now name it as the margin.
    - A cell where no trusted challenger acted now says so ("no trusted challenger acted, so
      identical").
    - "removing it changes cost by +552.12" now says which way, from the words ("raises cost by
      552.12"), with the signed interval kept. A test plants both signs.
  - The page now gives the units under its table, and the set-up each command needs (`npm ci
    --ignore-scripts`; the runner's locked environment).
  - `proof.yml` gains the map's job (its tests, `--check` and strict typing on Linux) and a macOS
    arm64 probe of `--check` that gates nothing, every step labelled informational as the shape
    gate requires.
- **The fresh-context review (A7) was started early (2026-12-02)**, by one read-only subagent with a
  cap of 40 tool calls and no network. Its brief is at `.gl_scratch/session-7/review-a7-brief.md`.

### A7. The fresh-context review, and its repairs

- **The review (2026-12-02).**
  - The account's five-hour usage limit stopped the reviewer partway through; it was resumed after
    the reset and finished in 33 calls.
  - It reported 15 findings, labelled **reported** here. Each was then checked in the code or in
    PREREG-1's text (**read**) before it was repaired.

| # | Severity | Finding | Checked | Disposition |
|---|---|---|---|---|
| 1 | critical | The run checker would have failed a faithful attempt that used the re-run freeze C allows. Attempt 1's skipped merge has no log, and a re-run plan job leaves the part matrix listed unexpanded | Confirmed: `ran()` kept every skipped record outside a rehearsal | Repaired in #127. A job that never started (skipped, or cancelled while queued) is dropped when a later attempt superseded it, and fails the checks in the last attempt. The cancelled case was added before the real exercise |
| 2 | important | "Re-run all jobs", or a re-run of a part or merge that had succeeded, would read R_C a second time | Confirmed: `check_unique` left out its own run | Repaired in #127. The nonce rule now counts this run. A guard before every launcher (`plan.py unuploaded`) refuses when the run already holds the job's artifact, and `shape.py` requires it |
| 3 | important | The checker passed a tampered workflow unless `--workflow-sha256` was given | Confirmed | Repaired in #127: an attempt is checked only with the rehearsed digest and `--archive` |
| 4 | important | The map always said the attempt had no deviations | Confirmed | Repaired in #128: deviations and the checker's archived report come from `map-inputs.json`, and "none" needs both clean |
| 5 | important | A failed C1 read "materially worse", although C1 is a non-inferiority test | Confirmed against PREREG-1 section 7 | Repaired in #128: "not shown to stay within the margin"; "materially worse" only when the whole interval lies beyond the margin |
| 6 | minor | C3's fill failure read as a fall, and its headline hid a fill-only failure | Confirmed | Repaired in #128 |
| 7 | minor | "A measured effect" was said for any interval not inside the margin; PREREG-1 defines only "no measured effect" | Confirmed | Repaired in #128: an effect only when an interval lies wholly outside; a crossing interval gets its own sentence |
| 8 | minor | The plan's "a merge in a new run on the same parts" cannot run: there is no merge-only mode | Confirmed | The plan is amended below |
| 9 | minor | Stage C's relay reads are attempts under PREREG-1 section 5 | Accepted | The plan is amended below |
| 10 | minor | The map did not verify the signature it names | Confirmed | Repaired in #128: an attempt's signature is verified against PREREG-1's key |
| 11 | minor | A nonce with whitespace was stripped for the checks but not in the run's title | Confirmed | Repaired in #127 |
| 12 | minor | The plan job's attempt-only path had never run against GitHub | Confirmed | Exercised read-only (S7-M-19) |
| 13 | minor | Two artifacts with one name collapsed silently | Confirmed | Repaired in #127 |
| 14 | minor | The gate cited a grep test that did not exist, and a local launch after the round could read R_C | Confirmed | A test pins relay names to the frozen runner and the preflight's judge (#127); the plan is amended below |
| 15 | nits | The C1-holds fill phrase, the C2 bound's Holm step, the plot's description, C3-holds' fill bound | Confirmed | Repaired in #128 |

- **Every repair is shown failing on its plant.** Each, reverted alone, fails its test:
  - five in `plan.py`;
  - four in the checker;
  - six in the map;
  - the relay test, against a planted file naming a relay.
- **S7-M-19 The plan job's attempt-only path, run read-only against GitHub (2026-12-02).**
  - A fresh random nonce: `runs_with_nonce` found no run, and `check_unique` passed.
  - `check_record` refused with no record, and passed with one naming R_C.
  - The guard's query, run against the real dry run 46677876666, finds `results`, `part-W-N-0` and
    `part-W-d1-S3-9` each held once, so a re-run there would be refused. On the rehearse run, no
    `results` is held.
  - The first try failed: `gh api` exited 1 from Python. The same call then succeeded from bash and
    from Python, so the failure was transient. At T such a failure refuses before any part starts,
    and the written response is `gh run rerun <id> --failed`.
- **S7-M-20 The map, byte for byte on Linux CI (2026-12-02).**
  - #128's `proof-map` job passed: its tests and `--check` ran on `ubuntu-26.04` in the runner's
    hash-locked environment.
  - The macOS arm64 probe stopped in `setup-python`. No macOS build of CPython 3.11.18 exists:
    `actions/python-versions` builds none for any 3.11 release after 3.11.9, the later ones being
    source-only (its manifest, read that day).
  - The probe now runs on 3.11.9 (`f97feee`), which adds a second patch release to the third OS
    and second architecture.
- **The heredoc trap, met again (E-TP-13).**
  - A bash heredoc halved the relay test's backslashes: `\\0` became a NUL byte, and `\\b` a
    backspace.
  - pytest refused the NUL; the backspace showed in the printed regex.
  - Both were repaired through a script written with the Write tool, which also refuses any other
    control byte.
- **S7-M-21 The map is byte-identical on three operating systems and two architectures (measured
  2026-12-02).** `python -m scripts.proof_map --check` reproduced all 8 files:
  - on this laptop: Windows 11, x86-64, CPython 3.11.15;
  - on Linux CI (#128's `proof-map` job): `ubuntu-26.04`, x86-64, CPython 3.11.18;
  - on the macOS probe (job 143558707254): image `macos-26-arm64` 20261123.0526, arm64 by
    `uname -m`, CPython 3.11.9.

  Each machine had the same hash-locked wheels (numpy 2.4.4). The recomputation runs the frozen
  analysis, so its float work too, bootstrap included, agrees to the bit across x86-64 and arm64
  and three CPython releases. That extends S6-M-36/37 from two systems to three and from one
  architecture to two.
- **#127 merged** as **`110c5cc`** at 2026-12-02T17:16:35Z (21 checks passed, 3 skipped, its head
  containing `main`, the four checkers held). `confirm.yml`'s sha256 at `110c5cc` is
  `45c5c4b1957ffd54840e5d7d87372bcad0b5d8946fdf8a1e8f6b87ddc109493b`: **the rehearsed digest the
  attempt is checked against**, superseding A2's `3a41a4ea...`.
- **S7-M-22 The re-rehearsal on `110c5cc`, rehearse (2026-12-02).** Run 46932670441, dispatched
  17:16:55Z, complete 17:17:21Z.
  - The run checker passes every check with the new digest.
  - The preflight: all three relays verified round 34052212; freeze C's sums on `main`; head on
    `main`; Python 3.11.18, numpy 2.4.4; image `ubuntu-26.04` 20261122.9.1.
- **"What was expected", added to the page (#128, 2026-12-02).**
  - The gate's Domain Expert passed it on a condition: the page must say that the null on
    superiority is the expected answer (F-43, F-44), as prominently as C1. It did not; it pointed
    only to registered reports in general.
  - The page now carries a fourth lead sentence, chosen by outcome from blind words. It is
    "expected" when the null comes, and "against what was expected" if SYNAPSE beats it. It gives
    session 6's measured reasons and their source:
    - an instrument that sees a surge the moment it begins gains about 23 against C2's needed mean
      of about 19;
    - perfect knowledge of each day's demand cuts the cost of waste by about 6 against 14.5.
  - **The page as the attempt will read it** was rendered locally from the dry run's numbers with a
    placeholder signature, uncommitted. That is the version a stranger will see, and the one the
    cold read below reads.
- **Two scripts for the hour of T** (`.gl_scratch/session-7/`, git-ignored, because they name the
  owner's login for the per-command token).
  - `t_minus_60.sh <nonce> <record merge> <digest>` runs every T-60 check read-only and prints PASS
    or STOP for each:
    - the clock past 00:05Z;
    - the owner's login answering;
    - githubstatus;
    - `main`'s head being the record's merge;
    - the record on `main`, naming the nonce, R_C and freeze C's sums;
    - the workflow's digest being the rehearsed one;
    - no run queued or running, and no run already carrying the nonce.

    At the end it prints the one dispatch command for the operator's yes, without running it.
    Tested on 2026-12-02 (measured): it stopped on the clock, the outage, a placeholder record and the queued dry run,
    and passed the rest.
  - `after_run.sh <run id> <nonce> <digest>` checks and archives the run on a fresh results branch,
    places the results files, and prints the checker's verdict. It commits nothing.
- **The page, read cold by a proxy (stage E's first step, 2026-12-02; reported, then checked).**
  - A fresh model reader, given only the attempt-version page and no tools, answered the three
    questions. Its failures are the page's:
    - it could not say what SYNAPSE or the incumbent is;
    - it read "these words were frozen" as the result written in advance;
    - it found the F-43 sentence inconsistent: "near 19" against an observed interval of about
      ±0.4.
  - Each finding was checked against the frozen documents (PREREG-1 sections 1 and 3, ADR-063,
    `power.json`) before the words changed (#128, `b737b24`). The changes:
    - a "What this is" paragraph first;
    - the title answered in the first word;
    - the frozen numbers exact: C2 needed a mean gain of about 16.4 (`power.json`), and the 19
      belonged to F-43's high-variance instrument;
    - the round's number fixed in advance, and the blind words explained;
    - a new C2 outcome, `below_margin`, for a gain whose whole interval lies below the margin;
    - plain words beside PREREG-1's terms.
  - **A blind-words defect it exposed.** Two fixed template sentences, "This is that kind of result"
    and "It does not mean SYNAPSE did nothing", held only for a null and would have been false on
    success. Both are gone; every fixed sentence is now true for any outcome.
  - The proxy is a model, recorded as one. Stage E still needs one person to read the page cold;
    the operator names that person.
- **`after_run.sh`, tested end to end (2026-12-02).**
  - Run with `MODE=dry-run` in a throwaway worktree on the first dry run (46677876666) and its digest
    `3a41a4ea...`, it made the results branch, archived 315 files, placed the results and printed the
    verdict.
  - The verdict was "does not pass", correctly: that run predates the guard, which today's checker
    requires before every launcher. That is the guard requirement enforced on a real log.
  - The worktree and branch were removed.
- **S7-M-23 A GitHub Actions outage, met in rehearsal (checked 2026-12-02, 17:25Z).**
  - githubstatus.com reported a partial system outage: Actions in major outage, Webhooks degraded,
    and an open incident, "Incident with Webhooks and Actions".
  - **Corrected on 2026-12-03.** I first wrote that the re-rehearsal's dry run (run 46932691411)
    stayed queued. It did not: the exercise script's log shows that its first attempt ran.
    - 17:22:44Z: 40 parts had completed, and the script cancelled the run.
    - 17:23:37Z: it re-ran the failed jobs.
    - The status I read as "queued" was that re-run, stranded by the outage.
  - A push to #128 at about 17:21Z started no workflow.
  - This is the pre-mortem's "GitHub outage" row, met before the round. Its response is unchanged:
    check githubstatus first, and wait, since R_C does not expire.
  - At T, githubstatus is read at T-60 and again just before the dispatch.
- **S7-M-24 A run stranded by the outage, and what it holds (measured 2026-12-03, 03:39 to 03:45Z).**
  - Ten hours later, with GitHub "all systems operational", run 46932691411 still reads queued, at
    attempt 1. Attempt 2 does not exist (404), and every listed job is attempt 1's and complete.
  - Each way of clearing it is refused:
    - `gh run cancel`: "Cannot cancel a workflow run that is completed";
    - `gh run rerun --failed`: "This workflow is already running";
    - `force-cancel`: HTTP 409, "Cannot cancel a workflow re-run that has not yet queued".
  - The re-run request is stuck in GitHub before its queue. Only deleting the run, which is
    irreversible, would clear it; it is left as it is.
  - **It does not block the attempt.** A rehearse dispatched at 03:43:43Z (run 47029854670) ran at
    once and passed (03:44:06Z), so the record holds no concurrency slot.
  - `t_minus_60.sh` now tells such a record, which lists jobs that are all complete, from a live
    run, which lists none yet or some open. Tested: it stopped on the live re-exercise dry run, and
    did not count the stale record.
  - Pre-mortem row added: **a run stranded by an outage.** Confirm by its title that it is a
    rehearsal and never the attempt. Confirm it holds no slot, as a rehearse showed. Dispatch past it.
- **S7-M-25 GitHub's listing of a cancelled run, which the checker's repair must read (measured).**
  Attempt 1 of run 46932691411, cancelled after 40 parts, lists:
  - 41 jobs succeeded (the plan and 40 parts);
  - 20 parts were cancelled after starting, with their 13 steps;
  - 41 were cancelled while queued (40 parts and the merge), with **no steps**, and listed
    "cancelled", not "skipped".

  So a job that never started appears as "cancelled" with no steps. The first repair of finding 1,
  which dropped only "skipped" jobs, would have failed on all 41. `started()` (#127) treats "no steps"
  as never started, so it reads this listing.
- **S7-M-26 The simulation itself reproduces on another machine (measured 2026-12-03).**
  - The frozen launcher re-ran one chunk of the archived dry run on this laptop:
    `python -I -u scripts/confirm/launch.py --dry-run --worlds W --cells S1 --chunk 3/10 --workers 8
    --raw-out <folder>`. That is 20 replicates of the demand surge, where SYNAPSE's challenger acts.
    The setup was Windows 11 x86-64, CPython 3.11.15 and numpy 2.4.4; the dry-run seeds involve no
    round.
  - It was compared field by field with the same part as GitHub's Linux runner computed it on
    2026-12-01 (run 46677876666, CPython 3.11.18):
    - 19,970 values are identical;
    - the order digests of all 80 replicate-arm pairs are identical;
    - every arm's cost, fill, held, lost, wasted and per-item cost, and both replay checks, are
      identical.
  - Only circumstance differs: where and when it ran, and each child process's environment and
    PID.
  - S6-M-36 showed three runs agreeing on GitHub's runners; this one crosses operating system and
    Python release. It answers the cold reader's question, whether the simulation re-runs from the
    seeds on another machine, for the dry run. Re-running the attempt itself would read the round
    again, which PREREG-1 counts as a new attempt.
- **S7-M-27 The re-run exercise, for real (2026-12-03).**
  - Dry run 47030019669 was dispatched on `main` (`69dced2`) at 03:45:04Z and cancelled at 04:00:23Z,
    once 40 parts had completed. The failed jobs were re-run with `gh run rerun --failed` at
    04:01:09Z, and the run completed **successfully at attempt 2** at 04:24:50Z.
  - On a completed run GitHub listed 206 records, every ID distinct.
    - **Attempt 1:**
      - 41 succeeded: the plan and 40 parts;
      - 4 were cancelled after starting;
      - 57 were cancelled while still queued, with no steps.
    - **Attempt 2:**
      - 102 succeeded: copies of attempt 1's 41 successes, the 60 re-run parts, and the merge;
      - 2 ghost records stayed queued.
  - It is the attempt's re-run path run for real, and it found three things no fake had shown,
    each repaired in #130:
    - **Copies.** Each job that had succeeded is listed again under attempt 2: a new job ID, but
      the same start time and steps, and a byte-identical log. Read by job name, every such part had
      two successes. The checker would have failed the faithful re-run as "re-run after upload" and
      counted its launch twice. `executions()` now collapses a copy into its execution; a genuine
      re-run starts later, and stays.
    - **Ghosts.** The re-run of `part W-d1 S3 9/10` listed two more records of that job in attempt
      2, still "queued" in the completed run, with no conclusion and no log, beside the record that
      ran and succeeded. A record now counts as started only once completed, and one that never
      started is dropped when the same job has a record that started.
    - **Logs that never existed.** GitHub answers 404 for the log of a job that never started.
      Archive-only now skips such jobs, as `check_run` does.
  - Every repair fails its own test when it is removed.
- **S7-M-28 The repaired checker passes the real exercise in full (measured 2026-12-03).**
  - #130's checker on run 47030019669 (`--mode dry-run`, digest `45c5c4b1...`) found:
    - 102 jobs, 4 earlier attempts re-run, each cancelled before its upload;
    - 106 launches, each the fixed command, on two image versions: GitHub rolled `ubuntu-26.04`
      from 20261122.9.1 (72 jobs) to 20261129.15.1 (34) during the run;
    - 102 artifacts, 100 parts and 2 results files, and all 103 attestations verified.
  - **The results equal freeze C's frozen records in every computed field, for both worlds.** That
    makes seven runs that agree, and this is the first assembled across a cancellation and a
    re-run. The re-run path changes no number.
  - The archive holds 360 files and 14 MB.
- **#130 merged** as **`f5690d5`** at 2026-12-03T06:27:12Z: 23 checks passed and 3 were skipped;
  its head contained `main`, and the four checkers held. The checker on `main` now reads GitHub's
  copies, ghosts and never-started jobs. #133 is synced with it.
- **Separate work this session started: [#132](https://github.com/Praneshrajan137/Synapse/pull/132).**
  The scheduled integration workflow had failed since 2026-11-29: Playwright does not support
  `ubuntu-latest`, which is now 26.04. A separate session pinned the job to `ubuntu-24.04`, where it
  installs Chromium and boots the stack. It then ends at its documented fidelity verdict, which
  awaits the operator's design decision. It touches none of the confirmatory machinery.
- **The re-rehearsal's archives (#133, 2026-12-03).**
  - Four runs were archived. The two rehearses (46932670441, 47029854670) were checked with the
    rehearsed digest. The exercise's dry run (47030019669) was checked with #130's repaired checker.
  - The stranded run (46932691411) was gathered archive-only: 107 files, every log of a job that
    started, and no 404. That was #130's archive-only repair working against GitHub; its first try
    met HTTP 502 on that run's job listing, and a retry worked.
  - Across the 487 files, no account is named as a person.
  - The README says which checker judged each run: the first two rehearsals predate the guard,
    which today's checker requires.
- **#131 merged** (the page's sentence on re-running the simulation) as **`acded3b`** at
  2026-12-03T04:29:52Z: 23 checks passed and 3 were skipped; its head contained `main`.
- **#130: archive-only gathers a run whose jobs did not all start.** The repair of finding 1
  reached `check_run` but not `gather_only`, which still fetched a log for every job. GitHub
  answers 404 for the log of a job that never started (measured on run 46932691411), so gathering
  the stranded run, or any cancelled run, would have crashed. Its first test fails without the
  repair.
- **#128 (A6) merged** as **`69dced2`** at 2026-12-03T03:44:43Z:
  - 23 checks passed and 3 were skipped. On `b737b24` the proof jobs passed, the Linux map's
    `--check` and the macOS arm64 probe among them.
  - Its head contained `main` (`110c5cc`), the four checkers held, and nothing under the closed
    trees changed.
  - `confirm.yml` is unchanged, so the rehearsed digest `45c5c4b1...` stands, as T-60 confirmed at
    `69dced2`.
- **#133 merged** (the re-rehearsal's archives) as **`b26b883`** at 2026-12-03T10:30:49Z: 23 checks
  passed and 3 were skipped; its head contained `main` (`f5690d5`). The four checkers held on `main`
  after it (measured: `check_deviation_1` 1 s, `check_freeze_c` 4 s, `check_freeze_w` 0 s,
  `check_prereg` 1 s).
- **The second fresh-context review** was dispatched at about 06:25Z, read-only, with no network and
  a cap of 35 calls. Its brief is everything changed since the first review:
  - the re-run guard;
  - the checker's reading of real listings;
  - the public words;
  - the two scripts for the hour;
  - the amended plan.

  The plan's five-hour usage limit stopped it mid-review. It was resumed from its transcript after
  the reset, at 10:30Z.
- **S7-M-29 The blind sums would have been stamped as bytes no clone holds (measured 2026-12-03).**
  - An OpenTimestamps proof commits to its file's exact bytes. `ots_stamp.py` and `ots_upgrade.py`
    hash the file as read.
  - On this laptop `core.autocrlf` is `true`, from Git for Windows' system gitconfig. No attribute
    covered `docs/truth/proof/SHA256SUMS-BLIND`, which lies outside the `-text` rule on
    `docs/truth/sealed/*`, so a checkout writes it as CRLF.
  - The generator printed its lines, and on Windows Python's `print` to a redirected stdout writes
    `\r\n` (measured with 3.11.15).
  - A stamp of either would have committed to bytes that no clone holds. Then the page's claim that
    its words were stamped before the round ("Check it yourself", item 2) would not have checked.
    Nothing had been stamped.
  - **Repairs.**
    - The generator (`.gl_scratch/session-7/blind_sums.py`) now:
      - writes exact LF bytes;
      - reads each file with `git cat-file blob`;
      - refuses to overwrite;
      - stops before writing if a listed file is missing.
    - A test of it with a stand-in record on `bbf6d35` passed: 34 lines, LF only, sorted, and every
      digest the raw blob's, four of them cross-checked with `git show | sha256sum`. `confirm.yml`'s
      line is the rehearsed digest.
    - #134 adds `docs/truth/proof/SHA256SUMS-BLIND* -text` and a gate,
      `tests/proof_map/test_stamps.py`. The gate requires `-text` of every committed proof and its
      file, and of the blind sums before they exist. Its blind-sums test fails without the line.
    - E-TP-24 records the pattern.
  - On `main` (`b26b883`), ADR-065 and this record are absent: the generator refused, naming
    ADR-065. So the sums can be taken only once #129 merges, as planned.
- **The frozen `check_attempt` reads no relay** (read: `scripts/confirm/run.py`, lines 294 to 336).
  - It runs git (fetch, show, ls-tree, merge-base), the sums digest and freeze C's checker.
  - It compares the record with CRLF folded to LF.

  So the Dec 10 check is safe on any checkout.
- **The second review's report** (reported 2026-12-03T10:45Z, after 23 calls; each finding was
  checked against the code before its repair). It found no critical defect, no path by which the
  checker passes a broken run, and none by which the round is read a second time. It found two
  important defects, eight minor ones and seven wording nits. The words, their code and the run
  checker go into `SHA256SUMS-BLIND`, after which every change must be reported as one, so all were
  repaired before the stamp.
  - **1, important: one refused re-run made the run impossible to finish.**
    - The plan job refused any re-run of the whole run, and the guard refused a re-run of a job
      that had uploaded. "Re-run all jobs", typed by mistake, therefore failed, and the plan job's
      own advice (`--failed`) re-ran the refusal on every try. A part or the merge that failed after
      its upload met the same dead end.
    - The checker would then have failed even a complete first attempt, whose data PREREG-1 makes
      primary.
    - **Repaired in #135.** Every job first asks whether the run holds its artifact, and a job whose
      artifact is held launches nothing, uploads nothing and succeeds. The plan job no longer counts
      this run's own parts. The checker allows each job one upload and no launch after it, and
      requires the guard in every execution that succeeded.
    - The review proposed a narrower repair: a re-run helper, and a checker option to judge the run
      as of one attempt. Neither was taken: with the dead end removed where it arose, any re-run
      completes the run, and the run is judged whole.
  - **2, important: `PROOF.md` could not report a failed run check or the run's deviations.** Its
    step 3 asserted the attestations whatever the checker found; it had no deviations section; and
    it called the run "the one run". **Repaired in #136**, with findings 3, 4, 5's words, 9b and the
    nits.
  - **3.** The ablation table said "measured effect" for an interval crossing the margin.
  - **4.** The comparison of the two worlds was garbled and compared outcomes beneath the verdicts.
  - **5.** The page said the words were "anchored in Bitcoin before that round", and nothing checked
    it.
    - The review proposed a T-60 STOP unless the blind words' block is before the round, or else
      saying "stamped".
    - The words now say "committed before" the round, which GitHub's merge time and the Software
      Heritage save witness. Step 2 lets the block's own time say by when.
    - T-60 checks the block on two explorers and warns, rather than stops, if it is late, since
      nothing at T-60 can move it. `btc_check.py --before` allows Bitcoin's two hours of header-time
      tolerance.
      - **Corrected 2026-12-08** (CodeRabbit's review of #142). A block's header time bounds nothing
        from above, since its miner sets it. `--before` now requires the explorers to have served
        the block before the bound, by their own clocks, so it runs on Dec 10. At T-60 the check
        says only that the proof commits to the sums and is in Bitcoin.
    - The stamp is made on Dec 9.
  - **6 and 7: the scripts for the hour** (git-ignored, `.gl_scratch/session-7/`).
    - `t_minus_60.sh`:
      - every GitHub read is tried three times and then STOPs, so an unread list never passes for
        an empty one;
      - all four components must be listed and operational, and an unresolved incident warns with
        its components named;
      - the count of runs that carried the nonce must be a number;
      - it closes by asking to be run again at T-5.

      Measured on 2026-12-03 with a stand-in `gh` whose every read fails: each such check STOPs.
      A real HTTP 502 on a stranded run's jobs also made it STOP, as it should; that is why reads
      are retried.
    - `after_run.sh` reuses its results branch on a retry, prints the checker's verdict before
      copying anything, and copies each world's results softly.
  - **8, repaired in #135.** The checker required the runner image even in an execution that never
    reached the launcher; it now requires it only where the launcher ran.
  - **9a, repaired in #135.** The workflow's helpers (`.github/confirm/*.py`) and its lock are pinned
    by sha256 in the checker; the rehearsed digest covered `confirm.yml` only.
  - **9b, repaired in #136.** The map trusted any `report.json`. It now requires the run's own:
    mode and nonce equal to its inputs', and ok or not ok stated.
  - **10a and 10b**, two steps of the amended plan that could not be carried out as written. They
    are corrected in it below: a plan job refused for a cause a commit fixes needs a new dispatch,
    and the Dec 10 `check_attempt` has its command.
- **#134 merged** (the blind sums' bytes) as **`44d9eee`** at 2026-12-03T11:17:38Z: 23 checks
  passed and 3 were skipped; its head contained `main` (`b26b883`).
- **#135 merged** (no re-run can leave the run unable to finish) as **`ab0e55b`** at
  2026-12-03T11:43:05Z: 23 checks passed and 3 were skipped; its head contained `main` (`44d9eee`).
  - The workflow's sha256 is now **`b2b5a90790c7ab2f4ab0a0f230d354de26e1a3c717501008094b8d70cf97eb12`**.
  - The old rehearsed digest `45c5c4b1...` no longer names `main`'s workflow, so rehearsals ran
    again on `main` (S7-M-30).
- **#136 merged** (the words: findings 2 to 5, 9b and the nits) as **`38215f5`** at
  2026-12-03T12:06:03Z: 23 checks passed and 3 were skipped; its head `829d5e2` contained `main`
  (`ab0e55b`). The four checkers held on `main` after it (measured: `check_prereg` 1 s,
  `check_freeze_w` 1 s, `check_deviation_1` 0 s, `check_freeze_c` 3 s), and the workflow's sha256
  is still `b2b5a907...`.
- **S7-M-30 The rehearsals of the guarded workflow on `main` (measured 2026-12-03).**
  - **Rehearse 47099126680**, at `ab0e55b`, ran 11:46:18Z to 11:48:04Z. The run checker of #135
    passes it in full with the new digest `b2b5a907...`: one job, image `ubuntu-26.04
    20261122.9.1`, and all three relays verified round 34052212.
  - **Dry run 47099664734**, at `ab0e55b`, ran 11:49:46Z to 12:08:15Z: 102 jobs, every one
    succeeded.
  - **The re-run exercise, run 47102719313**, at `38215f5`, was dispatched at 12:08:43Z.
    - At 12:16:22Z the run held 33 artifacts (the preflight's report and 32 parts), and it was
      cancelled. It completed at 12:17:09Z: 33 jobs had succeeded and 69 were cancelled.
    - `gh run rerun --failed` completed it, with 102 artifacts held, by 12:28:54Z: every job
      succeeded.
    - Then the whole run was re-run, as the mistake the second review's finding 1 feared.
    - The request for it (`gh run rerun`, 12:29Z) was answered with HTTP 502, yet GitHub had
      accepted it: each retry was refused with "This workflow is already running", and attempt 3
      was queued. A failed call that changes GitHub's state may have taken effect, so the state is
      read before any retry. The plan's rule for an erroring dispatch now covers a re-run too.
- **S7-M-31 One server error ended a whole run check (measured 2026-12-03).**
  - The run checker reads a run through a few hundred `gh` calls, and any one failing ended the
    check with no archive.
  - The first check of dry run 47099664734, with the checker at `ab0e55b`, met HTTP 503 on one
    artifact's zip after 569 s.
  - The next, through `after_run.sh` at `38215f5`, met HTTP 503 on another artifact. The script's
    failure path held as written: it printed the checker's last error lines and its advice to run
    it again, and exited 1.
  - The same class as the HTTP 502 met while #133's archive was gathered. Creating #137's pull
    request then met an HTTP 499; the list of pull requests showed none, and the second try
    created it.
  - **Repair: #137.** Every `gh` read is tried again after a failure that says nothing about the
    run (HTTP 5xx or 429, a timeout, a dropped connection), up to six tries, with ADR-016's Full
    Jitter; any other failure, a 404 included, is an answer and is returned at once. Its tests fail
    on each of 7 plants.

- **S7-D-09 The "now" investigation, gated (2026-12-03).**
  - The operator asked for the problem of the "now" to be solved at the frontier, under a
    root-cause mandate in GATED mode: investigate, open in writing, wait for approval, then build.
    The mandate's text is the operator's prompt and is kept out of the repository, like the
    session prompts.
  - The opening, `.gl_scratch/session-7/OPENING-now-rca.md` (git-ignored), with its evidence
    beside it, ranked five proven causes, C1 to C5. The operator's answer, verbatim: "Approve the
    plan".
- **F-63 The re-run guard failed open: a whole re-run read the round again in parts that had
  uploaded (proven by reproduction, S7-M-32).**
  - #135's guard asked one record, the run's artifact list. A whole re-run deletes a large share of
    the run's earlier uploads as it starts, and `upload-artifact` then re-creates a deleted name
    with no 409 (E-TP-25; "hides" until 2026-12-07, corrected by F-65).
  - **Why it was created.** In every earlier run and `--failed` re-run the list had been whole:
    the merge always found its 100 parts. GitHub does not document artifacts in a whole re-run.
    Only trying one could show it, and the re-rehearsal existed to try one.
  - **Why it survived.** The exercise was judged by its conclusion and its artifact count, which
    look the same whether parts relaunched or not. The run checker, which reads every log and
    fails a launch after an upload, had not been run on it, because it kept ending on HTTP 503s
    (F-64). This record said at the time that a whole re-run "reads the round only in jobs that
    never uploaded". That was wrong, and is corrected under "Re-runs" below.
  - **Repair: #138.** The guard also reads the earlier executions' upload steps, and launches only
    if neither record shows an upload. It refuses if either record cannot be read, or if a
    succeeded execution has no upload step it recognises. 11 of 11 plants are caught after a
    passing control run.
  - The proof by intervention on `main` (a whole re-run of a fresh dry run, which must launch no
    part) is recorded below when it has run.
- **S7-M-32 Two whole re-runs of the exercise run (measured 2026-12-03; evidence in
  `.gl_scratch/session-7/evidence-2026-12-03/`).**
  - **Attempt 3** (the exercise's whole re-run, 12:29Z to 12:41Z). 45 of 100 parts logged `not yet
    uploaded in this run`, ran the launcher, attested and uploaded again. The run still concluded
    "success" with 102 artifacts. The relaunches were spread through the attempt, and their
    originals came from both earlier attempts (21 of 32 from attempt 1, 24 of 68 from attempt 2).
  - **Attempt 4** (15:34Z to 15:43Z, with `probe_rerun.py` reading every 40 s or so).
    - 40 parts launched again, every one of them first uploaded in attempt 1 or 2; none of attempt
      3's uploads was hidden.
    - The unfiltered list climbed 62, 63, 63, 64, 72, 79, 83, 92, 94, 98, 102, 102.
    - The guard's question answered 0 in 35 of 120 asks, each wrong.
    - The job records named all 100 earlier uploads in 12 of 12 rounds.
  - **After each attempt completed**, all 100 names were listed (measured after attempt 3). This
    record read that as the list being "whole again". It was wrong: the deleted parts had launched
    again and re-uploaded. With no relaunch, a run stays short of the deleted artifacts (F-65,
    S7-M-35).
  - **Both re-run requests** (12:29Z and 15:34Z) were answered HTTP 502 and had begun (E-TP-27).
  - **Ruled out:**
    - a silent fault of the name filter: the unfiltered total drops too;
    - a window at an attempt's start: the false answers spread through attempt 3;
    - GitHub incidents: none for Actions or API Requests that day (S7-M-34).
- **F-64 One server error, or one slow page, ended a whole run check (proven, S7-M-33).**
  - Every read was a single try, in one all-or-nothing pass of about 300 `gh` calls of about 3 s
    each. Listings went through one `--paginate` call that fails whole on any one page.
  - The tests used a fake source, so the transport was never exercised.
  - **Repair: #137.** Single reads are retried after HTTP 5xx or 429 or a dropped connection, with
    Full Jitter. Listings are read in pages of 32, each retried and halved after a timeout. 12 of
    12 plants are caught after a control run.
  - The control run exists because a first plant harness "caught" every plant only because pytest
    refused an option it lacks.
- **S7-M-33 Four checks of dry run 47099664734, and the gateway's timeout (measured 2026-12-03).**
  - **Check 1** (the checker at `ab0e55b`): HTTP 503 on one artifact's zip after 569 s.
  - **Check 2** (`after_run.sh`): HTTP 503 on another. The script's failure path held: it printed
    the checker's last lines and its advice to run it again, and exited 1.
  - **The run of #137's first commit** died at 12:31:34Z on a log fetch with empty stderr. That was
    18 s after the `/autocompact` command at 12:31:16Z, when the session's background tasks were
    stopped. The same log was then fetched 3 of 3 times without fault, so a silent `gh` failure
    there is falsified and the session's teardown is the supported explanation.
  - **Check 3** (#137's first commit): the paginated job listing answered HTTP 502 on all 6 tries.
  - **Bisected:**
    - page 1 answers 502 after about 11.2 s at 100 or 50 jobs a page, while page 2 answers in
      about 1 s;
    - pages of 10 take 1.5 s or about 10 s, the same page fast once and slow the next;
    - single jobs take about 1 s.
  - **Three full listings at each size**, every failure at about 11 s: 3 of 6 pages of 100 failed,
    2 of 9 of 50, 4 of 15 of 25, 3 of 33 of 10.
  - **Check 4** (#137 with paging, the before/after test) passed in full in 1040 s: 20 reads met
    HTTP 503 and passed on their second try. Its numbers: 102 jobs, 102 launcher commands, 102
    artifacts, 100 parts and 2 results files, 103 attestations verified. Both worlds equal freeze
    C's frozen records in every computed field, though the run's jobs ran on two runner images
    (`ubuntu-26.04 20261122.9.1` for 72, `20261129.15.1` for 30).
- **S7-M-34 GitHub's status page saw none of it (measured 2026-12-03).** githubstatus.com listed
  Actions, API Requests, Git Operations and Webhooks operational. Its only incident that day was in
  Copilot, 11:29Z to 11:57Z, while the API answered 502, 503 and 499 from 12:00Z to past 16:00Z.
  T-60 now probes the hour's reads themselves: a page of 32 jobs, a log and a zip, each timed. It
  warns over 8 s or on failure (E-TP-26). Measured: PASS at 16:13Z, on run 47102719313.
- **The hour's re-run helper**, `.gl_scratch/session-7/rerun_failed.sh` (git-ignored, like T-60).
  - It issues only `gh run rerun <id> --failed`, and refuses a run that is not complete or that
    succeeded.
  - After an errored request it reads the run's attempt before anything else, and asks again only
    if the attempt did not move.
  - Measured:
    - it stops on run 47099664734, which succeeded;
    - against a stand-in `gh` whose re-run answers 502 but takes effect, it made 1 request and
      did not ask again;
    - against one whose re-run is lost, it made 2 and stopped;
    - neither ever requested a whole re-run.
- **#137 updated and pushed** (`9e9242f`: the retry and the paging); **#138 opened** (the guard).
  - #137's CI on `9e9242f`: 22 checks passed and 3 were skipped. The macOS arm64 map probe,
    informational by design, never started. GitHub's annotation: "The job was not acquired by Runner
    of type hosted even after multiple attempts", with a notice of macOS arm64 capacity
    constraints. #137 was then synced with `main` (`3fd96ab`) for a fresh run.
- **#138 merged** (the guard asks the job records too) as **`43d8c30`** at 2026-12-03T16:50:30Z: 23
  checks passed and 3 were skipped; its head `efeafe3` contained `main` (`38215f5`).
  - The four checkers held on `main` after it (`check_prereg` 1 s, `check_freeze_w` 0 s,
    `check_deviation_1` 1 s, `check_freeze_c` 2 s).
  - `confirm.yml` is still `b2b5a907...`; `plan.py` is now `6e629dfe...`, the digest the checker pins.
  - From here, today's checker refuses runs made before `43d8c30` on the pin alone. So the runs made
    on the old guard were checked, for their archives, with #137's checker, which still pins their
    `plan.py`.
- **`after_run.sh`'s retry path (measured 2026-12-03).** With a stand-in for the checker (it writes
  a passing report; everything else is the real script), a first run reused the results branch an
  earlier try had made. A second found itself already on it. Both printed the verdict before
  copying both worlds' results. Its failure path had already run for real on an HTTP 503 (S7-M-33).
  The test branch was local only and is deleted.

- **S7-D-10 The repository's visibility (2026-12-07).**
  - The operator made the repository private, then public again the same day. The operator's
    words: "I changed the repository to private", then "I changed the repository to public now".
  - While it was private, reads needed the owner's login, and the CLI's default account and an
    anonymous `git fetch` both answered "not found". At 14:22:01Z an anonymous read worked again,
    and GitHub reported it public.
  - The private state's consequences were checked and reported to the operator before it ended:
    - GitHub's documentation says artifact attestations in a private repository need GitHub
      Enterprise Cloud (snippet); every part of the attempt attests before its upload.
    - On Enterprise Cloud, a private repository's attestations go to GitHub's own Sigstore
      instance, which has no public transparency log (snippet).
    - A private repository's Actions minutes are metered, and its standard Linux runner has 2 CPUs
      (snippet).
    - Software Heritage saves only public repositories, and strangers can see none of the record.
  - The operator also offered wider access to the account. It was declined as not needed: the
    owner's stored login, with `repo` and `workflow` scopes, covers this work.
- **#137 merged** (the checker's retry and paging) as **`8e8ac0b`** at 2026-12-07T14:22:54Z: 23
  checks passed and 3 were skipped, the macOS probe among them this time; its head `3fd96ab`
  contained `main` (`43d8c30`).
- **S7-M-35 The repaired guard, proven by intervention (measured 2026-12-07).** Proof dry run
  47155482777 had completed on `43d8c30` on 2026-12-03, 102 jobs succeeded. It was re-run whole
  at 14:23Z under `probe_rerun.py` (log beside the opening's evidence, `probe_proof.log`).
  - The request was answered HTTP 502 and the re-run began: the third time (E-TP-27).
  - Attempt 2 completed "success" at 14:31Z with **no part launched**: no artifact was created
    after the re-run began.
  - The artifact list showed 49 of 102 throughout. The guard's per-name question answered 0 in 98
    of 180 asks. The job records named all 100 earlier uploads in 18 of 18 rounds, and every
    part's guard held on them.
  - So the weakness appeared with the cause (#135's list-only guard: 45 and 40 relaunches,
    S7-M-32) and is absent without it (#138: 0 relaunches, while the list was worse than before).
- **F-65 A whole re-run deletes about half of a run's artifacts, and they do not come back
  (proven, S7-M-35).**
  - After the proof re-run completed, the list still showed 49 artifacts. Missing were 52 parts and
    the preflight's report; the results survived.
  - `part-W-L-0`, whose attempt-1 upload log names artifact 15751617686, answers HTTP 404 by that
    ID, and so does its zip. The repository-wide list does not show it either.
  - So the artifacts were deleted, not hidden. The 2026-12-03 reading that "the list is whole again"
    after an attempt (S7-M-32, E-TP-25) was wrong: under the old guard the deleted parts had
    launched again and re-uploaded. E-TP-25, ADR-065 and this record are corrected.
  - A `--failed` re-run deleted nothing: the exercise's attempt 2 kept all 33 earlier artifacts.
  - **Consequence for the attempt.** GitHub deletes the artifacts as a whole re-run starts, before
    any job of it runs, so nothing in the workflow can stop it. Until the run is archived, the
    parts exist only on GitHub. So the attempt's evidence is fragile until the archive: one click
    of "Re-run all jobs", the first choice in GitHub's re-run menu, loses about half of it
    irreversibly. The rules: never a whole re-run (the helper cannot issue one), and `after_run.sh`
    as soon as the run completes.
  - Proof run 47155482777 cannot be archived whole for that reason. Its check fails on the missing
    artifacts, as it must, and its archive keeps every log and what remains.
- **F-66 #129's failing check was the colour suite's flake, not #129's (proven; repaired in #139).**
  - SYNAPSE CI run 47050230364: `tests/mutation.test.mjs` failed at import with "Unexpected end of
    JSON input", reading `dist/tokens.json` through `tests/_load.mjs`.
  - Cause: `design-system/color/build/build.mjs` rebuilt `dist/` when imported, and
    `tests/invariants.test.mjs` imports it while vitest runs the other files in parallel. Its
    `writeFileSync` truncates and then writes.
  - Reproduced on demand: one process rebuilding as the build does, one parsing as `_load.mjs`
    does. 421 of 11,298 parses failed in 15 s: 394 on an empty file, 27 on one cut at a write
    chunk. Forty local runs of the suite never showed it.
  - Repair (#139):
    - the build builds only when run, recognised by real path;
    - each artifact is written whole, to a temporary file renamed over it, with a jittered retry of
      the rename for Windows, which refuses one over an open file (`EPERM`, measured);
    - INV-CLR-010's test now compares a fresh build with the committed `dist/`. The old test
      compared a build with itself.
  - 5 of 5 plants caught after a control; 70 of 70 tests, three runs.
  - **#139 merged** as **`f20c4d9`** at 2026-12-07T14:55:04Z: 20 checks passed and 3 were skipped,
    the colour gates among them; its head `5a64f97` contained `main` (`8e8ac0b`).
- **F-67 One record GitHub could not serve cost the archive of every other (proven; repaired in
  #140).**
  - With #137's retries, the checks of proof run 47155482777 and exercise run 47102719313 both
    ended with no archive. One artifact's zip in each, `part-W-d1-N-9` and `part-W-S2-9`, answered
    HTTP 500 ("Failed to generate URL to download artifact") on every try.
  - Each is listed, not expired, with a digest, and answers a GET by its ID; only its zip cannot be
    served. 48 of the proof run's 49 listed zips downloaded.
  - Both runs had been re-run whole. Dry run 47099664734, never re-run whole, served all 102 zips.
    So a whole re-run probably leaves some artifacts half-deleted (hypothesis; F-65 is proven).
  - The defect is ours: any read of many records (each zip, each job's log) could end the whole
    check, so one bad record cost the logs, the job records and every other part.
  - Repair (#140): such a record is named by the check that needs it, and everything else is still
    read, checked and archived. A job whose log could not be read is never taken to have launched
    nothing. 6 of 6 plants caught after a control.
  - The before/after test on the real runs: both checks had ended with no archive. With #140's
    checker, both complete. The proof run gave 309 files, its jobs check passing. The exercise run
    gave 564 files, its jobs check naming every relaunch.
- **S7-D-11 CodeRabbit (2026-12-07).**
  - The operator's words: "You can also use Code Rabbit. The plugin is connected, and you have all
    the access. The account is a 14-days, advanced, trial."
  - Its reviews are read as review data, and each finding is checked against the code before
    anything is done about it.
  - **On #140, one finding.** When a part's only execution had an unread log, `check_jobs` said its
    launch status was unknown and also reported "no execution launched it". Verified; repaired in
    `b7d45b2` (an unread execution is neither launched nor idle). The test rejects the contradiction,
    and its plant is caught.
  - **On #129, five findings, all verified:**
    1. E-TP-24 compared `HEAD:<file>` before committing, but `HEAD` holds no new file before its
       first commit. It now compares the staged blob, `git cat-file blob :<file>`, and so do the
       Dec 9 steps.
    2. An errored dispatch returns no run ID, and its run can appear after a delay, so one listing
       can miss it. The bounded two-minute search is now in E-TP-27, the plan and T-60.
    3. This record stated #140's repair as current while #140 was open. #140 merged before this
       record, as recorded below.
    4. `scripts/confirm/run.py` imports NumPy when loaded (line 86), so the Dec 10 command needs the
       run's hash-locked environment. The plan now names it.
    5. The hour's tools lived only in a git-ignored folder, so a successor with a clean checkout could
       not follow the plan. #142 commits them to `scripts/attempt_ops/`. No account is written in
       them: each reads the repository and its owner from the `origin` remote. Its tests cover the
       re-run helper against a stand-in `gh` (4 of 4 plants caught). The plan now names the
       committed paths; the scratch copies are superseded.
- **#140 merged** (one unservable record no longer costs the archive) as **`7095986`** at
  2026-12-07T15:41:48Z: 23 checks passed and 3 were skipped; its head `b7d45b2` contained `main`
  (`f20c4d9`).
  - The informational macOS arm64 map probe was cancelled unrun. GitHub's annotation: "The job was
    not acquired by Runner of type hosted even after multiple attempts", with a notice of macOS arm64
    capacity constraints.
  - It had passed on #140's previous head, and #140 does not touch the map.
- **S7-D-12 CodeRabbit, used in full (2026-12-07).**
  - The operator's words: "Research about Code Rabbit, Advanced Account, a 14-day trial account. We
    have to use it fully and effectively, meaning we have to use most of it, all the features in
    CodeRabbit, and all the atom-level things in CodeRabbit. We have to use it fully. If it can fix,
    auto-fix, whatever it can, code Rabbit, and many, many, infinite-level things. Take full access
    of the entire Code Rabbit."
  - Read as: every CodeRabbit feature that costs nothing and keeps this session's rules is used.
    Each one that could cost money, or push to a branch, is put to the operator first.
- **S7-M-36 CodeRabbit for this repository (measured 2026-12-07 and 2026-12-08, through CodeRabbit's
  own tools and `gh`).**
  - **The account:** a 14-day Advanced trial with no spend. The repository is enrolled in
    CodeRabbit's configuration version 3. Its configuration was CodeRabbit's defaults, with no file
    and no learnings.
  - **#143, the configuration:**
    - `.coderabbit.yaml`: the assertive profile, path filters for run archives and generated files,
      merge-risk and security-risk facts, and the summary in the walkthrough rather than the
      description;
    - seven review documents in `.coderabbit/instructions/`;
    - five pre-merge checks in `.coderabbit/pre-merge-checks/`, in warning mode.

    The documents name CLAUDE.md's rules and the files that hold them, and never copy a rule
    (CLAUDE.md, "Documentation Discipline").
  - **Its validation:** CodeRabbit's preview of the file's policy resolved with `complete: true`. A
    draft with keys that version 3 does not accept was refused, so the preview validates.
  - **Its first review under the configuration, of #143 itself:**
    - the five checks reported as check runs: three passed, and two were skipped, their paths
      untouched;
    - the summary was in the walkthrough;
    - four findings, all held, repaired in `a879719`. Among them: a plain guideline entry applies
      only under its own folder, so the skill and the steering file now name the code they govern.
  - **The settings version 3 keeps out of the file**, saved in CodeRabbit's settings for this
    repository at 2026-12-08T06:12:08Z:
    - early access on;
    - the simplify finishing touch on;
    - learnings kept to this repository;
    - instructions for generated unit tests: pytest with stand-ins, no network, no round at or after
      R_C, nothing sealed and nothing in a closed tree.

    Measured after #143 merged: they are saved but not applied. With the file's
    `inheritance: false`, CodeRabbit resolves the file over its own defaults only, and its effective
    configuration lists two layers, the defaults and the file. Applying them takes `inheritance:
    true`, a change to the file. It waits until the results are archived: what these settings add
    beyond early access needs write access anyway.
  - **Seven learnings,** each a rule a review must not suggest breaking:
    - the sealed files and the closed trees;
    - never a whole re-run of a `confirm.yml` run;
    - look before retrying a call that changes state;
    - nothing reads round 34714612 or later outside the attempt's run;
    - the record's labels;
    - `python -I`;
    - line endings.
  - **Not used, and why:**
    - **Deep Scan, the full security scan.** CodeRabbit refused it with `usage_billing_required`
      (measured 2026-12-07). Usage billing can cost money, which I-1 leaves to the operator.
    - **Autofix, and the finishing touches that commit** (fix comments, fix CI, unit tests, simplify,
      merge conflicts).
      - They need the operator to grant CodeRabbit write access to the repository.
      - From the attempt record's merge until the results are archived, nothing may be pushed to a
        branch with CI.
      - Autofix on #129 was stopped on 2026-12-07; its findings were already repaired here.
      - If write access is granted later, the stacked-pull-request mode keeps CodeRabbit's commits
        off the branch under review.
    - **Features version 3 fixes off:** sequence diagrams, the effort estimate, the poem, the
      linked-issue assessment, and the built-in title and description checks. #143's title and
      verification checks replace the last two.
    - **Scheduled reports** (a daily stand-up, a sprint report, release notes). Each is delivered by
      email, Slack, Discord or Teams, so it needs an address or a channel, which is the operator's
      to give.
    - **Verify, which drives the app through journeys, and the coding agent, which writes code.**
      Neither was set up: both act on the repository, so both wait until the results are
      archived.
    - **Local reviews** of uncommitted changes, before a push. CodeRabbit's tools state that this
      connection has no review consent (read 2026-12-08). Granting it is the operator's to do, and
      the review also needs CodeRabbit's command-line tool on this laptop.
- **On #142, seven findings from CodeRabbit** (its review of `08d1107`, 2026-12-07T15:57:46Z). Five
  held:
  1. **`after_run.sh`.** A try that ended before writing an archive showed an earlier try's report
     as its verdict.
     - Each try now archives into a folder of its own, taken only when the checker says it wrote it.
     - An earlier archive is kept beside the new one, never overwritten (F-65).
  2. **`rerun_failed.sh`.** After an errored request, an unreadable state stood for attempt 0, and the
     script asked again. It now stops: an unread attempt is not an unmoved one.
  3. **`t_minus_60.sh`, queued runs.** A re-run requested minutes earlier passed as a stale record,
     since every job of its earlier attempt was complete.
     - Jobs cannot tell the two apart, so none are read. A slow page of jobs answers HTTP 502
       (E-TP-26), and an unread one would stop the dispatch for nothing.
     - A run is a stale record only if GitHub has not updated it for a day. On GitHub's hosted
       runners a job runs at most 6 hours. GitHub documents a 24-hour queue limit for self-hosted
       runners only (read 2026-12-08), and a first repair, `0410f83`, wrongly relied on it.
     - The stranded record was last updated at 2026-12-02T17:23:37Z, and all 102 jobs of its one
       attempt are complete (read page by page on 2026-12-08).
  4. **`t_minus_60.sh`, the stamp.** An older proof beside changed blind sums could report its own
     block. The proof must now commit to the sums on `main` before and after its upgrade.
  5. **`btc_check.py --before`.** It took a block's header time, plus two hours, as a bound on when
     the block existed. Its miner sets that time, and consensus bounds it only from below.
     - The bound is now the block being seen: every explorer must have served it before the bound,
       by the server's own HTTP `Date`.
     - So the check passes only when run before the bound: on Dec 10, not at T-60. At T-60 it says
       only that the proof commits to the sums and is in Bitcoin.
     - The account under A7's finding 5 is corrected there.

  Repaired in `06c8697`, `0410f83` and `f05672e`. Each repair has a test that fails on the old
  script: 6 of 6 caught after a control, and `pytest tests/attempt_ops` gives 32 passed
  (measured 2026-12-08).

  The new `btc_check.py` was also run for real on freeze C's proof, with `--before
  2026-12-11T00:00:00Z` and the OpenTimestamps environment of A1 (measured 2026-12-08, 06:35Z).
  - Every attested block verified on both explorers.
  - The earliest, block 978278, carries a header time of 2026-12-01T04:30:19Z, reported as set by
    its miner.
  - Both explorers had served it by 06:34:54Z by their own HTTP `Date`: before the bound, exit 0.
- **On #142, nine more findings from CodeRabbit's second review** (of `578f7ea`, 2026-12-08T06:45:33Z),
  the first under #143's configuration. Several cite that configuration's own instructions. All
  held:
  1. `rerun_failed.sh` and `t_minus_60.sh` tried every failed read again, at fixed waits. A read is
     now tried again only after a transient failure (HTTP 5xx or 429, a timeout, a dropped
     connection), at most three times, after a Full Jitter wait (ADR-016). A 404 is an answer.
  2. A re-run request that is refused (HTTP 403) now stops instead of being asked again.
  3. `rerun_failed.sh` went on when the owner's login gave no token, and could have acted through
     whichever account the GitHub CLI had active. It now stops.
  4. T-60 checked `main`'s head, then printed a dispatch of the moving `main`. If `main` moved in
     between, the attempt would have run on another commit, and the run checker would have
     refused it only after the parts had read the round. The printed command now checks
     `main`'s head against the record's merge (`git ls-remote`) right before it dispatches. The
     next step checks the new run's head commit.
  5. The OpenTimestamps environment needs Python 3.11 (`btc_check.py` uses `datetime.UTC`); the
     README now says so.
  6. The remaining four asked for tests: each new guard needed a test that fails without it.

  Repaired in `7c4bd8c`. Its tests cover no token, a 404 read once, a refusal not asked again, an
  attempt read as no number before and after an error, a partial archive with no completion
  line, a proof that stops committing after its upgrade, and a 404 in T-60. 8 of 8 caught after a
  control of 8 passed, and `pytest tests/attempt_ops` gives 41 passed (measured 2026-12-08).
- **On #142, CodeRabbit's third review** (of `7c4bd8c`, 2026-12-08T07:07:16Z): three actionable
  findings and three wider notes, all held.
  - The one-line dispatch that T-60 printed could not be tested, and took a fresh token with no
    check. `scripts/attempt_ops/dispatch.sh` replaces it:
    - it stops without the owner's token;
    - it reads `main`'s head from GitHub right before dispatching, and stops unless that is the
      record's merge;
    - afterwards it finds the run that carries the nonce, for up to two minutes, even after an
      errored dispatch, and never dispatches a second time itself;
    - if the run is on another commit, it prints the command that cancels it before any part
      starts.
  - T-60's stop for a nonce that a run already carried now says what to check. A run refused
    before any part started leaves the nonce usable (#127, #138).
  - `after_run.sh` moves an earlier try's results copies out of the folder that is committed, and
    gives no commit instruction when the report fails.
  - The README names the OpenTimestamps Python's path on Linux and macOS.

  Repaired in `15d226b`, each guard with a test that fails without it: 6 of 6 caught after a
  control of 6 passed, and `pytest tests/attempt_ops` gives 51 passed (measured 2026-12-08).
- **On #142, CodeRabbit's fourth review** (of `15d226b`, 2026-12-08T07:26:59Z): three findings, all
  held.
  - A major one. A run refused before any part leaves the nonce usable and stays listed.
    `dispatch.sh` stopped at the first run carrying the nonce, so in that recovery it could name
    the earlier run, and print its cancel command, while the new run went on. It now lists the
    runs carrying the nonce before dispatching, and takes only a run that was not among them.
  - `dispatch.sh` and T-60's reads named no repository, so the GitHub CLI's own repository context
    chose one. Every call now names the repository read from `origin`, whose head was checked.
  - Three refusals had no test: a record that is not a commit, `main`'s head that cannot be read,
    two new runs carrying the nonce.

  Repaired in `c67efc6`: 5 of 5 caught after a control of 5 passed, and `pytest tests/attempt_ops`
  gives 56 passed (measured 2026-12-08).
- **On #142, CodeRabbit's fifth review** (of `c67efc6`, 2026-12-08T07:49:06Z): three findings, all
  held.
  - After an errored re-run request, `rerun_failed.sh` asked again whenever the attempt had not
    moved. A run with the same attempt that is now queued may be a request still settling. It asks
    again only if the same attempt is still complete and unsuccessful, and otherwise stops.
  - `dispatch.sh`'s stop when the runs cannot be listed before the dispatch now has a test.
  - The README quotes `OTS_PY`, so a path with spaces stays whole.

  Repaired in `e25daf5`: 2 of 2 caught after a control of 2 passed, and `pytest tests/attempt_ops`
  gives 58 passed (measured 2026-12-08). The findings per review ran 7, 9, 6, 3 and 3.
- **The stopping rule (2026-12-08, 09:05Z).** The operator asked: "Are we going as per the highest,
  topmost frontier plan, or are we distracted by this code rabbit?"
  - Some of the review work belonged to the plan. #142's findings were failure modes of the hour
    itself: a dispatch on a moved `main`, a re-run under another account, an unsound bound on the
    blind words' block, an earlier run taken for the new one, a stale verdict.
  - Some did not: the configuration's extras, and the later rounds' requests for tests of each
    guard. Five rounds held #142, and #129 and #141 behind it, for about three hours.
  - From here until the results are archived, a CodeRabbit finding is acted on only if it could make
    the attempt fail, read the round outside the run, or lose evidence. Every other finding is
    recorded and waits.
- **#142 merged** (the hour's scripts) as **`7a1b94e`** at 2026-12-08T09:05:55Z: 27 checks passed and
  5 were skipped; its head `e25daf5` contained `main` (`85e87e5`).
  - CodeRabbit's sixth review (of `e25daf5`, 08:09:05Z) gave three findings. By the stopping rule
    they wait until the results are archived:
    - quote the virtual environment's path in the README's setup commands;
    - T-60's exported token reaches the OpenTimestamps helpers' environment, though they make no
      GitHub call;
    - T-60's recovery message for a carried nonce should appear only when every other check
      passed.
- **On #129, CodeRabbit's review of `29dfc95`** (2026-12-08T09:18:24Z): six findings, all held.
  - Three act on the attempt's procedure:
    - a recovery commit that changes a pinned helper must change its pin;
    - `dispatch.sh` prints the cancel command and cancels nothing itself, and the rule for a run on
      another commit whose parts have started is now written down;
    - the Dec 9 comparison hashes the blob (`| sha256sum`).
  - Three rode along in the same push: two test counts labelled, a relative date made absolute,
    and E-TP-28's listing given `--limit`.
  - The gate's own text is kept verbatim. The finding on an IST-only time there is answered here.
  - Its four pre-merge checks reported "action required" with no finding: the pull request's
    title and description were edited while they ran. They run again on the next push.

  The other two findings name `docs/truth/log/session-07.md` and
  `docs/adr/ADR-065-the-confirmatory-machinery.md`. This record adds both. It merges before
  `blind_sums.py` runs, and by design that script refuses a missing file rather than skip it.
- **F-68 Two open pull requests claim ADR-065 (read 2026-12-08).**
  - This record (#129) adds `ADR-065-the-confirmatory-machinery.md`, named in this session's gate on
    2026-12-01.
  - The drafts #122, #123 and #126 add `ADR-065-the-perceptual-language.md`, accepted by the
    operator on 2026-12-02.
  - The names differ, so both would merge with no conflict and leave two ADR-065s. Nothing checked
    for it.
  - This record keeps the number. It merges first, and from Dec 9 the blind sums list the ADR by its
    path, so renumbering it later would break them. The drafts renumber before they merge.
  - CLAUDE.md's E-TP-28 now says how an ADR's number is chosen.
- **#143 merged** (CodeRabbit's configuration) as **`85e87e5`** at 2026-12-08T06:32:25Z: 23 checks
  passed and 5 were skipped; its head `a879719` contained `main` (`7095986`).
  - CodeRabbit's second review asked how the files its configuration excludes are kept private. The
    answer, posted on #143, is that the archive writer stores no account (only
    `actor_is_owner`, asserted in `tests/check_run/test_check_run.py`). Logs and parts are gzip, and
    the generated files are rebuilt from reviewed sources.

### The attempt's plan, amended after the review

The gate's section 8 below stays as approved. Where the following differ from it, they supersede it.

- **Re-runs** (as #135 and #138 made them, the second review's finding 1, F-63).
  - Every re-run goes through `bash scripts/attempt_ops/rerun_failed.sh <id>`, which issues only
    `gh run rerun <id> --failed` with the owner's token, and reads the run's attempt before any
    retry (E-TP-27). Re-run that way:
    - a part or the merge that failed before its upload;
    - a plan job refused for a cause that needs no commit, such as a relay's outage during the
      preflight.
  - **Never "Re-run all jobs"**, and never `gh run rerun` without `--failed`.
    - This record said here on 2026-12-03 that any re-run was safe. Two whole re-runs disproved it
      (S7-M-32): a whole re-run deletes a large share of the run's earlier uploads as it starts.
    - With #138 the guard also reads the job records, and on 2026-12-07 a whole re-run launched no
      part (S7-M-35). But it still deleted 53 of the run's 102 artifacts (F-65), and nothing in the
      workflow can stop that. Until the run is archived, a whole re-run destroys about half its
      evidence.
  - **Archive as soon as the run completes.** Run `scripts/attempt_ops/after_run.sh` at once, not "within the
    hour".
    Until the archive is taken, the only copy of the parts is GitHub's, and one click of "Re-run
    all jobs", the first choice in GitHub's re-run menu, deletes about half of them.
  - A job whose artifact is held launches nothing, uploads nothing and succeeds. So a job that
    failed after its upload succeeds on its next run without launching, and no re-run can leave the
    run unable to finish.
  - A re-run runs at the run's own commit. A plan job refused for a cause that only a commit fixes
    therefore needs a new dispatch with the same nonce. The plan job allows it, because the refused
    run started no part. T-60's head check then names that commit's merge instead of the record's
    (the second review's finding 10a).
  - If that commit changes `.github/confirm/plan.py`, `relays.py` or `requirements.txt`, the same
    commit sets the file's entry in `HELPER_SHA256` (`scripts/check_run/checks.py`) to the sha256 of
    its LF bytes. Otherwise the run checker fails a good run: it compares each pinned helper with
    its bytes at the run's commit (CodeRabbit's review of #129).
  - A changed workflow still needs a new record.
- **The run checker, exactly.**
  - Within the hour after the run completes:
    `python -m scripts.check_run --run <id> --mode attempt --nonce <n> --workflow-sha256 <the
    re-rehearsed digest> --archive docs/truth/confirm/archive/<id>`.
  - Before the results' pull request merges, the same with `--results docs/truth/confirm/results`.
- **A workflow bug a re-run cannot fix** replaces "a merge in a new run on the same parts". The
  response is a new record and a full corrected run on the same seeds, reported as a deviation
  beside the first complete run, which stays primary.
- **Stage C's relay reads are attempts too** (PREREG-1 section 5).
  - A commit announcing them is pushed to `main` before them.
  - Stage B's acceptance, that no execution read the signature outside the run, covers the time
    before the results were published.
- **No launch outside the workflow, on any machine.** No `python -I scripts/confirm/launch.py
  --attempt` and no `python -m scripts.confirm.run --attempt`. The hint `scripts/confirm/attempt.py`
  prints (`python -m scripts.confirm.run --attempt <nonce>`) is stale: the runner refuses an attempt
  not started through the launcher, and the file is frozen, so the hint stays.
- **The map's inputs after the round** name the archived `report.json`, and the run's deviations if
  it has any.
- **The dispatch is `bash scripts/attempt_ops/dispatch.sh <nonce> <record merge>`** (CodeRabbit's
  third review of #142). It replaces the `gh workflow run` of the gate's section 8.
  - A dispatch names a branch, so the run takes whatever commit `main` holds at that moment. The
    script reads `main`'s head from GitHub right before dispatching, and stops unless that is the
    record's merge.
  - It then checks the new run's head commit. On a mismatch it prints the command that cancels the
    run, and the operator runs it at once. The script itself cancels nothing.
  - The workflow does not compare the run's commit with the record's merge, so the run's parts
    start once its plan job passes. Cancelled before then, the run has read no round, and the
    nonce stays usable.
  - If a part has started, the run is not cancelled: after the read, never cancel. The run
    checker then decides whether it stands, from the workflow, its pinned helpers and freeze C's
    sums at the run's commit. If it does not stand, a new record and a corrected run on the same
    seeds follow, reported as a deviation (the abort rules; CodeRabbit's review of #129).
  - It stops without the owner's token.
- **A dispatch call that errors.** This laptop's network dropped twice on 2026-12-02. If `gh workflow
  run` errors, the runs of `confirm.yml` are listed before any retry, because GitHub may have
  created the run. A second dispatch is safe by construction: the one concurrency group queues it
  until the first run ends, and its plan job then refuses the nonce. The list is checked anyway.
  The same holds for `gh run rerun`: on 2026-12-03 a whole re-run's request was answered with HTTP
  502 and had been accepted (S7-M-30). After an erroring re-run, the run's attempt and status are
  read before any retry.
  - A dispatch returns no run ID, and its run can appear after a short delay, so one listing can miss
    it (CodeRabbit's review of #129). The runs created at or after the dispatch are listed again and
    again for two minutes before any retry, and the dispatch is repeated only if none appears.
- **Runners are shared.** Every workflow in the repository draws on the account's limit of about 20
  concurrent hosted jobs (R1). During the re-exercise on 2026-12-03, three pull requests' CI ran at
  the same time, and the dry run's parts ran about four at a time instead of twenty. From the
  attempt record's merge until the results are archived, nothing is pushed to any branch with CI,
  and T-60 lists the workflow runs in progress across the repository.
- **A run stranded by an outage** (S7-M-24). If GitHub still shows a run of `confirm.yml` queued
  after an outage, `t_minus_60.sh` tells a stale record from a live run: a stale record is one that
  GitHub has not updated for a day. A re-run requested minutes earlier lists no open job either, so
  jobs are not read (CodeRabbit's review of #142). A stale record is confirmed by its title to be a rehearsal, never the attempt, and the
  dispatch goes past it: such a record holds no concurrency slot. A live queued or running run stops
  the dispatch.
- **The runner's pre-read checks, rehearsed on Dec 10.** After the attempt record merges, the frozen
  runner's `check_attempt(<nonce>)` runs once, on a fresh clone of `main`. It reads no round: it
  checks the record byte for byte on `origin/main`, that it is unused, R_C, freeze C's sums, the
  commit, and freeze C's checker. Its `fetch_signature` is never called. This is the only part of
  the attempt's own path that no rehearsal reaches, and it runs here against the real record before
  T.
  - The environment: `scripts/confirm/run.py` imports NumPy when loaded, so a Python 3.11 with the
    run's hash-locked packages, either the repository's `.venv` (3.11.15, NumPy 2.4.4, as
    measured) or a fresh one: `python -m pip install --require-hashes --only-binary :all: -r
    .github/confirm/requirements.txt` (CodeRabbit's review of #129).
  - The command, run from the clone's root with that Python:
    `python -c "from scripts.confirm.run import check_attempt; print(check_attempt('<nonce>'))"`.
  - It is run without `-I`, because `-I` keeps the root off the import path and `scripts` would not
    import (the second review's finding 10b). The clone is `main` as fetched, so nothing at its root
    is foreign (E-TP-22).
  - Measured on 2026-12-03 at `ab0e55b`, with a nonce that has no record: the command imports and
    refuses ("no attempt record ...; run scripts.confirm.attempt first", exit 1); with `-I`, the
    import fails (`No module named 'scripts.confirm'`).
- **The Dec 9 and Dec 10 steps, exactly.**
  - #129 (this record and ADR-065) merges first, so that the sums cover both.
  - **Dec 9**, on `confirm/attempt-record` off `main`:
    - `python -m scripts.confirm.attempt` writes the record. Commit 1 holds it and this file's
      entry for it.
    - `python -I scripts/attempt_ops/blind_sums.py <commit 1> <nonce>
      docs/truth/proof/SHA256SUMS-BLIND` writes the sums as exact bytes, and
      `scripts/attempt_ops/ots_stamp.py` stamps them, with at least two of the four aggregators.
      The OpenTimestamps helpers run in their own environment (`scripts/attempt_ops/README.md`).
    - Before committing, the staged blob's sha256 (`git cat-file blob
      :docs/truth/proof/SHA256SUMS-BLIND | sha256sum`) equals the digest the proof commits to
      (`scripts/attempt_ops/ots_info.py`). Commit 2 holds both, and after it `git cat-file blob
      HEAD:docs/truth/proof/SHA256SUMS-BLIND | sha256sum` gives that same digest.
    - Nothing the sums list changes after commit 1. The stamp's block and the merge are written
      into this file after the results.
  - **Dec 10:**
    - once Bitcoin confirms, the proof is upgraded, its block is checked on two explorers with
      `scripts/attempt_ops/btc_check.py <proof> --before 2026-12-11T00:00:00Z`, and the upgraded
      proof is committed. The check passes only before that time, since its bound is the explorers
      serving the block (CodeRabbit's review of #142).
      - Its output goes in the message of the commit that adds the upgraded proof. This file is
        listed in the blind sums and stays unchanged until the results.
      - The merge of that commit before the round is a witness of its own: the upgraded proof's
        path to its block cannot be made before the block exists.
    - the operator's yes, in writing (O9), then the merge;
    - Software Heritage's save #1 (O11), its SWHID recorded;
    - `check_attempt(<nonce>)` on a fresh clone of `main`, by the command above.
  - From that merge until the results are archived, nothing is pushed to any branch with CI.

### B and C. The attempt, and the round verified twice (2026-12-11)

- **S7-D-16 (2026-12-11, about 06:20Z). The continuation, approved in plan mode.** The operator
  gave the continuation prompt (git-ignored, like every session prompt), and approved its plan
  through plan mode. The approval covered four points the plan raised:
  1. Two files in the blind sums change after the round, as the plan written before the round
     already said: this file (its entries "after the results") and
     `docs/truth/proof/map-inputs.json` ("the map's inputs after the round name the archived
     report.json"). Each is reported as a change against the blind sums. Any other change to a
     blind-listed or sealed file stops for the operator.
  2. No PREREG-1 deviation is expected. PREREG-1 seals R_C and "one run, logged before it is
     opened", not the hour of the run. So the moved hour and F-69 are process facts, recorded
     here and not in `deviations`.
  3. The relays' raw answers go in `docs/truth/confirm/relays/34714612/`, apart from `results/`.
     The frozen runner's "used" rule parses every `*.json` in `results/` and lists the names
     under it on `origin/main` (`scripts/confirm/run.py`, lines 311 to 317), and the plan job
     names its results files there (`.github/confirm/plan.py`, `RESULTS_DIR`). So nothing there
     may be anything but a result. CodeRabbit's review of #146 corrected an earlier wording that
     named only the plan job.
  4. F-69 is recorded with its lesson as E-TP-30, and Git Bash's argument rewriting as E-TP-29.

  Approving the plan was stated not to be the dispatch's yes, which was asked separately (S7-M-37).
- **F-69 The unattended hour did not start (proven, 2026-12-11).**
  - After S7-D-15, a hand-off for running the hour unattended was written
    (`.gl_scratch/session-7/attempt-hour-prompt.md`, git-ignored).
  - The app's auto-mode classifier blocked creating the scheduled task that would start it. The
    block was not worked around, and no other start was arranged (recalled: the continuation
    prompt and the session memory record it; no scheduled task existed on 2026-12-11).
  - So 2026-12-11T00:05Z passed without a dispatch. On 2026-12-11 at 06:18Z no run of
    `confirm.yml` carried the nonce (measured: `gh run list --workflow confirm.yml`).
  - That nothing had read the round is **inferred**, not measured. It rests on four things:
    - the only code that reads R_C's signature for the comparison runs inside that workflow's
      attempt mode, and no such run existed;
    - no session on this laptop fetched a drand round between the record's merge and the results
      (the hour's log, and this session's own commands);
    - the operator said they had opened no drand page since 05:30 IST (S7-M-37);
    - a read elsewhere, by anyone, cannot be excluded, but it could not select a result: the run
      is deterministic from inputs fixed before 00:00Z.

    CodeRabbit's review of #146 asked for this distinction.
  - That the outcome cannot have changed is **inferred**, from the run's determinism (S6-M-36,
    S7-M-26): the round and every input were fixed before 00:00Z, and the run ran from the record
    merged on 2026-12-08.
  - **Lesson (E-TP-30):** an irreversible step at a fixed hour needs its start confirmed in
    advance, not left as an open question. A blocked scheduler is a stop to report on the day it
    is blocked.
- **S7-M-37 The attempt (measured 2026-12-11; every command and its output is in the hour's log,
  `.gl_scratch/session-7/attempt-hour.log`, git-ignored).**
  - **06:18Z, re-measured:**
    - `origin/main` was `3c2756c`;
    - no run of `confirm.yml` carried the nonce, and the stale record 46932691411 was still
      "queued";
    - `git config --show-origin user.name` named the global file;
    - preservation by S7-M-03's recipe was `15f381d03b8eebcc`, unchanged.
  - **The browser question.** The operator was asked, before the dispatch, whether they had
    opened any drand page or anything showing drand's latest round since 05:30 IST. Their answer:
    "No, none opened".
  - **The worktree.** `.claude/worktrees/s7-hour`, detached at `origin/main`: HEAD `3c2756c`,
    with 0 status lines.
  - **T-60 (06:25:01Z) and T-5 (06:25:58Z),** by `bash scripts/attempt_ops/t_minus_60.sh <nonce>
    3c2756c... b2b5a907...` with `OTS_PY` set: each exited 0, with **13 PASS, 0 WARN and 0
    STOP**. Among the PASS lines:
    - GitHub's four components were operational, and no incident was open;
    - the hour's reads each answered in 8 s or less;
    - the repository is public;
    - `main` was the record's merge;
    - the workflow was the rehearsed one;
    - no other workflow was running;
    - no run had carried the nonce;
    - the blind words' stamp is in Bitcoin, block 979279.
  - **The dispatch line,** asked exactly: "Dispatch `confirm.yml` on `main` in attempt mode, nonce
    `8d6ae8ff07eee40ccbfe75eddd348ce4`, once." The operator's written answer, verbatim: "Yes,
    dispatch once".
  - **`dispatch.sh`, 06:27:29Z to 06:27:37Z:** exit 0. It gave run **48728451916**, on the
    record's merge `3c2756c`, created at 06:27:34Z.
  - **The run** (read from the archived `jobs.json` and `run.json`; watched by status only, every
    2 minutes):
    - the plan job ran from 06:27:39Z to 06:28:08Z;
    - the 100 parts ran from 06:28:11Z to 06:39:57Z, each taking 86 to 175 s (median 121 s);
    - the merge ran from 06:40:00Z to 06:41:03Z;
    - every job succeeded in attempt 1, with no re-run;
    - from dispatch to the last job took 14 minutes.
  - **`after_run.sh`, 06:42:29Z to 06:57:46Z:** exit 0. The run checker **passes in full**, 8 of 8
    checks:
    - run;
    - workflow (sha256 `b2b5a907...`);
    - jobs: 102, with 0 re-run executions;
    - commands: 102 launcher commands in 102 job attempts, on runner images
      `ubuntu-26.04 20261129.15.1` (91 jobs) and `ubuntu-26.04 20261207.23.1` (11 jobs);
    - artifacts: 102;
    - parts: 100 parts and 2 results files;
    - attestations: 103 subjects verified;
    - nonce: no other run carried it, and no part started outside this run.

    The archive holds 315 files. Two runner image versions in one run are allowed: the checker
    records them, and the numbers are deterministic across hosts (S6-M-36).
  - **The commit.** `e74e2e5` holds exactly `docs/truth/confirm/archive/48728451916` and the two
    results files: 317 files, with no `.earlier-*` or `.incomplete-*` folder. It was pushed as the
    one branch the freeze allowed, and opened as #145.
  - **Before the merge (B7), 06:58:51Z to 07:14:20Z:** the checker with `--results
    docs/truth/confirm/results` exited 0, `"ok": true`, 8 of 8. With `--results`, the parts check
    also compares each committed results file with the run's own
    (`scripts/check_run/checks.py`, lines 623 to 628). Re-archiving left the committed archive
    unchanged (0 status lines).
  - **The merge.** #145 merged as `cc5eef7` at 07:15:08Z, with 23 checks passing and 4 skipped.
    CodeRabbit skipped the review on its own.
  - **The freeze, from 2026-12-08T15:26:30Z to 2026-12-11T07:15:08Z,** by what each source shows:
    - **`main` (measured):** `cc5eef7`'s first parent is `3c2756c`, and `git log --first-parent
      3c2756c..cc5eef7` lists only that merge. Nothing else merged into `main`.
    - **Every branch with CI (measured):** GitHub's Actions runs API
      (`repos/<repo>/actions/runs?created=2026-12-08T15:26:31Z..2026-12-11T06:58:26Z`) lists 13
      runs in the window: 6 scheduled, 1 `CD Recovery` (`workflow_run`), the attempt's dispatch,
      and 5 push runs, all at 15:26:33Z on `main`. Those five are #144's own merge, 3 s earlier.
      So no push or pull request to any branch started a workflow until the results branch, at
      06:58:27Z. The runs list is in `.gl_scratch/session-7/freeze-window-runs.tsv` (git-ignored).
    - **A push that started no workflow (read, partial):** the repository's events API, queried
      on 2026-12-11 at about 09:35Z, lists no push between `confirm/attempt-record` at
      2026-12-08T15:10Z and that query. GitHub does not guarantee that list complete, and here it
      is not: it omits pushes known to have happened (#144's merge into `main` at
      2026-12-08T15:26:30Z, and the results branch at 2026-12-11T06:58:27Z), and four of the five
      branch deletions made at 2026-12-11T07:26:50Z. So it cannot show that no other push
      happened. The measured claim is the one above: no push started a workflow.
    - CodeRabbit's review of #146 asked for this separation.
  - **Stage B is accepted:**
    - results exist for both worlds;
    - every part's sha256 matches the committed parts;
    - the checker passes in full, with and without `--results`;
    - no execution read the signature outside the run: **inferred**, not measured. The
      evidence is the operator's answer above, and that this session asked no relay and opened
      no drand page before 07:15:08Z. The limit is as in F-69: a read by another person or
      process before publication cannot be excluded, but it could not select a result, since the
      run is deterministic from inputs fixed before 00:00Z (CodeRabbit's review of #146);
    - the archive is committed.
- **S7-M-38 The round, verified twice from the committed results, with no relay (measured
  2026-12-11, at `cc5eef7`).**
  - **JavaScript**, in `scripts/beacon/` at 07:15:33Z, with Node 24.11.0 and npm 11.6.1:
    - `npm ci --ignore-scripts`;
    - `node --test`: 8 tests, 8 passed;
    - `node verify_confirm.mjs --results ../../docs/truth/confirm/results/<nonce>-W.json
      ../../docs/truth/confirm/results/<nonce>-W-d1.json`: exit 0.

    It reported implementation "@noble/curves 2.3.0 with @noble/hashes 2.3.0" (from the npm
    registry, pinned by sha512 in `package-lock.json`), and: round 34714612, 2 documents,
    `"verified": true`, 2000 rows checked, no seed mismatch, bootstrap seed ok.
  - **Go**, in `scripts/beacon/go/` at 07:15:42Z, with Go 1.27.4 (from go.dev, sha256 in the
    README) and `GOTOOLCHAIN=local`:
    - `go mod verify`: "all modules verified";
    - `go test ./...`: ok;
    - `go version -m` of the built binary lists the five modules the README names:
      `github.com/drand/kyber` v1.3.3, `github.com/drand/kyber-bls12381` v0.3.5,
      `github.com/kilic/bls12-381` v0.1.0, `golang.org/x/crypto` v0.57.0 and `golang.org/x/sys`
      v0.48.0;
    - `go run . -results ... -results ...`: exit 0.

    It reported implementation "github.com/drand/kyber v1.3.3 sign/tbls +
    github.com/drand/kyber-bls12381 v0.3.5, assembled as drand v2.1.8 builds
    bls-unchained-g1-rfc9380", and: round 34714612, `"verified": true`, 2000 rows checked, no seed
    mismatch, bootstrap seed ok.
  - So the signature in the results verifies against PREREG-1's sealed key in two implementations
    that share no code, and every replicate's seed and the bootstrap seed are the ones the
    signature gives. With the runner's own `py_ecc` check inside the run (read:
    `scripts/beacon/README.md`), that makes three implementations.
- **S7-D-17 The relay reads, announced before they run (PREREG-1 section 5: each read of R_C is an
  attempt, logged publicly before its output is opened).** Once this commit is on `main`:
  - **Which relays, in this order:** `https://api3.drand.sh` (the runner never used it: read, the
    gate's stage C), then
    `https://api.drand.sh`, `https://api2.drand.sh` and `https://drand.cloudflare.com`.
  - **What is asked of each:**
    `/52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971/public/34714612` and
    `/52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971/info`. Nothing else is
    asked: no `latest`, and no other round.
  - **Where the answers go:** `docs/truth/confirm/relays/34714612/`, in a later pull request. Each
    relay's raw body is kept as served, with its HTTP status, its `Date` header and the UTC time
    of the request.
  - **What is compared:** each relay's `signature` must equal the one in both results files, and
    each `/info`'s public key, period, genesis time and scheme must equal PREREG-1's. A relay that
    is down or errs is recorded as such. Nothing is retried beyond one more try a minute later.
- **The changes against the blind sums.** `docs/truth/proof/SHA256SUMS-BLIND` lists this file.
  - This commit changes it: the State entries, "How to resume" items 3 and 4, and this section.
    The reason is the plan before the round: "The stamp's block and the merge are written into
    this file after the results", under S7-D-16.
  - Nothing above the new entries is rewritten, apart from "How to resume" items 3 and 4, which
    named the old hour and the rule before publication.
  - The only other planned change is `docs/truth/proof/map-inputs.json` (stage D). Every other
    file the blind sums list stays byte-identical. Measured at `cc5eef7`, after the results
    merged: all 34 listed files' git blobs hash to their sums, and `SHA256SUMS-BLIND` itself
    still hashes to `79440598...ae45`, the stamped digest. The command: for each line of the sums,
    `git cat-file blob origin/main:<path> | sha256sum` compared with the line. The close repeats
    it.

### D, E and the close (2026-12-11)

- **S7-M-39 The relays, read after the announcement (measured 2026-12-11).**
  - #146, which announced the reads (S7-D-17), merged as `89b9127` at 10:06:48Z. The reads ran
    from 10:07:01Z to 10:07:27Z, from this laptop, by `curl`, in the announced order, asking only
    the announced paths.
  - Every request answered HTTP 200 on its first try:
    - `api3.drand.sh`, `api.drand.sh`, `api2.drand.sh` and `drand.cloudflare.com`;
    - each for `/<chain hash>/public/34714612` and `/<chain hash>/info`.
  - **Every relay serves round 34714612 with the signature committed in both results files**
    (`a65678403be0de03...`).
  - **Every `/info` equals PREREG-1's chain:** the public key, period 3, genesis 1692803367, the
    chain hash and the scheme `bls-unchained-g1-rfc9380`, compared with
    `docs/truth/sealed/prereg-1.json`.
  - The three `drand.sh` relays served byte-identical bodies. Cloudflare's differ only in key order
    and a trailing newline (sha256 in `requests.tsv`).
  - The raw bodies, exactly as served, are in `docs/truth/confirm/relays/34714612/`, one file per
    relay and path. `requests.tsv` holds each request's UTC time, path, status, `Date` header, body
    sha256 and size. `.gitattributes` marks the folder `-text`, so no checkout rewrites the bytes.
  - So the round the run read is the round every public relay serves, and it is the round
    PREREG-1 named. Stage C is accepted:
    - both verifications and the seed check are recorded with each implementation's name, version
      and source (S7-M-38);
    - the relays' answers are committed.
- **S7-M-40 The map, from the attempt (measured 2026-12-11).**
  - On `docs/confirm-map` off `main` at `cc5eef7`, `docs/truth/proof/map-inputs.json` was pointed
    at the attempt:
    - `kind` `attempt`, nonce `8d6ae8ff07eee40ccbfe75eddd348ce4`;
    - `parts`, `report` and `results` under `docs/truth/confirm/archive/48728451916/`;
    - `deviations` `[]` (S7-D-16, point 2).
  - With the checker's `.venv` (CPython 3.11.15, NumPy 2.4.4), at 07:18Z:
    - `python -m scripts.proof_map` wrote 8 files in 15 s;
    - `python -m scripts.proof_map --check` printed "the map reproduces byte for byte: 8 files", in
      8 s.

    Only `map-inputs.json` and `docs/truth/proof/map/` changed.
  - #147 merged as `9bedf8b` at 07:46:08Z. On it, `proof.yml`'s Linux job ("The map - recomputed
    from the committed parts and reproduced byte for byte") passed in 36 s. So Linux CI and this
    laptop give the same bytes. The macOS arm64 probe ("informational probe, a third OS and a
    second architecture") also passed, in 29 s; it gates nothing (read from `gh pr checks 147`).
  - **What the page says,** chosen by the computed verdicts from words stamped before the round:
    "No. SYNAPSE was never materially worse than the rule (C1 holds), but it was not shown better
    by the margin anywhere: not in the three shock cells (C2), and not in waste at equal fill
    (C3)." The numbers, on W (the frozen world, primary):
    - C1 holds in every cell. The closest is N: cost's upper bound +2.82, against a margin of 14.53.
    - C2 in S1: a gain of 1.43 [1.14, 1.80], against a margin of 16.02.
    - C2 in S2 and S3: no challenger acted, so SYNAPSE placed exactly the incumbent's orders, a
      difference of 0.00 [0.00, 0.00].
    - C3: waste cost 0.00 with upper bound 0.00, where below -14.53 was needed.

    On W-d1, every claim and every named component has the same verdict. The ablations:
    - the lane rule (Freshness Guardian) has a measured effect: removing it raises SYNAPSE's own
      cost in L by 556.46 a store-day [90%: +549.82, +562.99];
    - the surge response (Disruption Shield) has no measured effect by PREREG-1's rule.

    This is the null the gate's panel expected (F-43, F-44), and the page carries it as
    prominently as a win.
  - **Stage D is accepted:**
    - the map is committed;
    - `--check` gives the same bytes on Linux CI and on this laptop;
    - the macOS probe is recorded (it passed).

    PLAN 9.1's acceptance for session 7, "controls pass and one command reproduces the map", holds.
    So does PLAN 9.3's tripwire: the confirmatory map exists, so the release does not fall to
    rung 0 on it.
- **S7-M-41 The proxy reader (reported, 2026-12-11; labelled a proxy, not the cold reader).**
  - A fresh-context subagent was told to read only `docs/truth/proof/map/PROOF.md`, with at most 3
    tool calls, and used 1.
  - **Its first answer:**
    - claimed: C1 to C3, sealed in advance;
    - found: "Only C1 held. SYNAPSE was never much worse, but it wasn't better by the required
      margin anywhere";
    - how to check: drand's public randomness at a time fixed in advance, the claims, code and
      wording sealed in Bitcoin, two independent seed verifiers, attestations, and one Python
      command.
  - **Compared with the truth (read from the page and the map),** all three answers are right:
    - the surge gain of "about 1.4" against "16 needed" matches 1.43 against 16.02;
    - "copied the rule's orders exactly" in S2 and S3 matches;
    - "no waste savings" matches C3's 0.00.
  - **Its five confusions,** recorded for session 9's site. The page's words are blind and stay as
    they are:
    1. the title's "No" beside C1 holding;
    2. "waste cost 0.00, upper bound 0.00" (difference or level?) and "upper bound -0.000" on W-d1;
    3. the lane rule's 556.46, read as a SYNAPSE win when the rule switches to the incumbent's own
       shelf-life rule;
    4. S2 and S3's "no challenger acted" not flagged loudly;
    5. jargon: Holm's level, "W-d1", "deviation 1's recalibrated world", and "C2's in the map" when
       the map is not on the page.
  - The human cold read is **unverified**: the operator names the reader (stage E's acceptance).
- **S7-M-42 CONSORT 2025 against the proof page (read 2026-12-11).** The source: Hopewell et al.,
  BMJ 2025;389:e081123, doi 10.1136/bmj-2024-081123, full text through PubMed Central
  (PMC11995449). The checklist has 30 items, and its open-science section is items 2 to 5. A
  simulation with no participants is not a randomised trial, so the checklist calibrates the
  page's honesty and is not a standard the page claims.
  - **Met by the page or the repository:**
    - item 3, the protocol and analysis plan: PREREG-1 and freeze C, linked with their Bitcoin
      blocks;
    - item 4, data and code: the parts, the results, the archive and one command;
    - item 10, changes after commencement with their reason: the deviations table, which lists
      deviation 1 and the run's own (none), and says so;
    - item 14, prespecified outcomes: C1 to C3 with their margins;
    - item 17a, who generated the sequence and how: drand round 34714612 and PREREG-1's formula;
    - item 18, concealment: the round did not exist before 00:00Z;
    - item 26, effect sizes with their precision: every cell has its interval;
    - item 28, ancillary analyses labelled: the ablations, by PREREG-1's own rule, and "What was
      expected", labelled as recorded after the claims were sealed;
    - item 30, limitations: "What this does not show".
  - **To add on session 9's site, in its own layer** (the blind page stays):
    - item 2's analogue, a registry: the page names Bitcoin and Software Heritage, but no trial
      registry, and none applies;
    - item 5, funding and conflicts: the operator built and tests their own system. The site
      should say so in one line;
    - item 10's process facts: F-69, the moved hour, belongs on the site beside the deviations
      table, because it is not a PREREG deviation;
    - item 22a's analogue, a flow line: 200 replicates per cell, all analysed, none lost.
  - **Not applicable to a simulation:** items 8 (patient and public involvement), 12 (eligibility),
    15 and 27 (harms to participants), 19 and 20 (blinding of people; the analysis was blind by
    construction instead), 24 and 25 (delivery and baseline characteristics of participants).
- **Software Heritage save #2 (O11, S7-D-07; measured through `archive.softwareheritage.org/api/1`).**
  - Requested anonymously at 2026-12-11T07:15:22Z, right after the results merged: request 2749480,
    accepted.
  - It waited in Software Heritage's queue ("scheduled"), then succeeded with a full visit at
    08:00:10Z. Save #1, on 2026-12-08, had visited within seconds.
  - Snapshot `swh:1:snp:7efb0dc1b2ef30a7bc9e20179a8b29455570c2ab`. Its `refs/heads/main` is
    `9bedf8b` (#147, the map), which contains the results' merge `cc5eef7`.
  - Content SWHIDs, each answered HTTP 200 by the archive:
    - the results of W: `swh:1:cnt:cebaabef074a9013412296dc6f34e0b40fe99fc5`;
    - the results of W-d1: `swh:1:cnt:2298bba172e1901bf7eccf97531ef3bc9f3bac5a`;
    - the proof page: `swh:1:cnt:6e608c2beb9daa36249d12c86301d97bbc60f3be`.
  - Raw answers are in `.gl_scratch/session-7/swh/` (git-ignored): `save2-request.json`,
    `save2-status.json`, `snapshot-main-save2.json` and `save2-contents.txt`.
- **S7-M-43 The close, re-measured on `main` at `cc5eef7` (the results' merge), 07:26 to 07:42Z.**
  - `python -m scripts.verdict`: "VERDICT: PASS (exit 0) in 27.0 s on 12 logical CPUs, Windows,
    Python 3.11.15".
  - The four sealed checkers, each with `-I`, each exit 0: `check_prereg.py` ("OK the seal agrees
    with itself"), `check_freeze_w.py` ("OK freeze W holds"), `check_deviation_1.py` ("OK
    deviation 1 holds") and `check_freeze_c.py` ("OK freeze C holds").
  - `python -m scripts.kernel.bench`: the seven digests equal S7-M-02's: `92c52f4ef9a0dd09`; I1
    `b222aeca8d9fddd5`, `8408c832097e4fa1`, `edc844739e5d5789`; I2 `7aa87417303e8111`,
    `b496815faa973cf8`, `da366049425c3802`. A simulated day of I2 took 0.0027 s.
  - `pytest` over the ten suites (`tests/kernel`, `verdict`, `hooks`, `confirm`, `confirm_seeds`,
    `confirm_workflow`, `check_run`, `attempt_ops`, `proof_map`, `beacon`): 764 passed, 1 skipped,
    in 14 min.
  - The blind sums: all 34 listed files equal their sums at `cc5eef7`, and the sums file is the
    stamped `79440598...ae45`. After #147, only `map-inputs.json` departs, as planned.
  - Preservation by S7-M-03's recipe: `15f381d03b8eebcc`, unchanged. The stash still has 1 entry,
    and the `frontend-gates` worktree still has 20 status lines.
- **S7-M-44 The close, re-measured on the final `main`, `89b9127` (after #146, #147 and #148),
  from 10:08 to 10:19Z on 2026-12-11.**
  - **Blind sums:** 32 of the 34 listed files equal their sums. The two that depart are exactly the
    planned ones, `docs/truth/log/session-07.md` and `docs/truth/proof/map-inputs.json`.
    `SHA256SUMS-BLIND` is still `79440598...ae45`.
  - **The verdict:** "VERDICT: PASS (exit 0) in 31.1 s". The four sealed checkers each exit 0.
  - **The bench:** the seven digests are unchanged, as in S7-M-43.
  - **`python -m scripts.proof_map --check`:** "the map reproduces byte for byte: 8 files".
  - **`pytest` over the ten suites:** 768 passed, 1 skipped. The 4 more than S7-M-43 are #148's
    new tests.
  - **Preservation:** `15f381d03b8eebcc`, the stash 1 entry, `frontend-gates` 20 status lines.
- **Session 6's compute branches (S7-D-08, O12).** At 2026-12-11T07:26:50Z the five branches
  `compute/s6-{measure,tune,runs,confirm,launch}` were deleted on GitHub. First, each one's
  `archive/compute-<name>-<sha7>` tag was shown to peel to the branch's head (`git ls-remote`:
  5 of 5 matched). After the deletion, 0 `compute/*` branches remain and 5 archive tags remain
  (measured: `git ls-remote origin 'refs/heads/compute/*' | wc -l` gave 0, and `git ls-remote
  origin 'refs/tags/archive/compute*' | grep -c '\^{}'` gave 5).
  Their local worktrees were left as they are.
- **Pull requests of this continuation:**
  - #145, the archive and results;
  - #146, this record's entries through stage C and the relay announcement;
  - #147, the map;
  - #148, the ops follow-ups: CodeRabbit's sixth review of #142, its review of #148,
    `inheritance: true`, and E-TP-29 and E-TP-30;
  - this record's close.

  Each was merged green on a head synced with `main` (S7-D-02). CodeRabbit gave seven findings on
  #146 and one on #148, plus none on #145 (outside its path filters) and none on #147. All held
  when checked in the code or the archive, and each was repaired:
  - on #146:
    - which code reads `results/`;
    - the run's completion time;
    - three claims that needed an "inferred" label;
    - the freeze's evidence, split by source;
    - the events list's limits and dates;
  - on #148: the recovery advice decided after every check.
  - on #149 (this close), three more: the branch counts' and CI time's sources, the runner's
    bootstrap derivation told apart from the verifiers' check (P27), and #148's four tests.

  Each repair cost a CI round of about 16 minutes. The slowest job, "Uplift fast shard 2/4", ran
  from 07:23:19Z to 07:39:48Z on #147 (read: `gh pr view 147 --json statusCheckRollup`). The lesson for the next record: label a claim's
  source as it is written, not after review.

#### The panel at the close (the gate's section 11 roles)

- **Domain Expert: passes.** The run is the one promised. The map says where SYNAPSE equals the
  incumbent exactly (S2, S3), and says that the null on superiority was expected. That sentence is
  as prominent as C1.
- **Architect: passes.**
  - One workflow, one checker, one map command, and two verifiers outside the runner.
  - No new frozen code, and no kernel dependency added.
- **Adversary: passes, with a note.**
  - One run carried the nonce, and the checker lists every run.
  - Attestations cover all 103 subjects.
  - The blind words are byte-identical, anchored in block 979279 and in Software Heritage's
    save #1.
  - The note: two runner image versions served one run (91 and 11 jobs). The numbers' determinism
    across hosts (S6-M-36) and the parts' attestations bound it.
- **Verifier: passes.** Every check here ran against something that could fail it. The new T-60
  tests fail on the old script.
- **Operator at 3 a.m.: passes, with the F-69 lesson.**
  - The run was archived within 17 minutes of completing (06:41:03Z to `after_run.sh`'s end at
    06:57:46Z; committed and pushed by 06:58:27Z).
  - The unattended hour failed silently, and E-TP-30 now makes a blocked start a reported stop.
- **Release Engineer: passes.** The freeze held for 64 hours. Four pull requests followed, each
  merged after syncing with `main`.
- **Maintainer: passes.** The record, E-TP-29, E-TP-30 and the README carry every lesson. Session
  8's prompt is written.
- **Performance Engineer: passes.** The run took 13.5 minutes from creation to its last job, the checker 15, the map 15 s, and the
  verifiers seconds.
- **Craftsman: passes.**
- **User, Store Manager, Stranger: not yet.** The proxy reader answered all three questions. The
  human cold read waits on the operator.
- **The skeptic who expects to be lied to: passes on the four things the gate named.**
  - The record was on `main` before the round (merge time, block 979279, SWH save #1).
  - Exactly one run carried its nonce.
  - The seeds came from a round that did not exist before 2026-12-11.
  - Every outcome's words were committed and stamped before the round.

#### The scorecard (P25 to P31; rows from earlier sessions carry forward, cited, not repeated)

| # | Start (2026-12-01) | End (2026-12-11) | Evidence | Verdict |
|---|---|---|---|---|
| P25 One-shot pre-registered analysis | Runner frozen; no confirmatory workflow; no written abort rules | One hand-dispatched workflow, three modes sharing every step; rehearsed on `main`; abort rules written before the round; **one dispatch**, the attempt record merged 64 h before | S7-M-37; the amended plan; #145 | **Level** with blind analysis and registered reports in design. Beyond the cited weakness ("the unblinding step rarely rehearsed on the real machinery or its log kept") is not claimed, because no measure of the field's practice was taken the same way |
| P26 Provenance that outlives the platform | Evidence only on GitHub (90-day retention) | Every part and result attested (103 subjects); logs, metadata, bundles and parts committed to git; the blind words in Bitcoin 979279; SWH save #1 (and #2) | S7-M-37; save #1's SWHIDs | **Level** with SLSA provenance, Bitcoin timestamps and Software Heritage, all used as their practice intends |
| P27 Beacon-seeded, verified twice | One verifier (py_ecc) | Three implementations verify the signature. Inside the run, the runner (py_ecc) checks every row's seed against the one the signature gives (`scripts/confirm/run.py`, lines 608 to 612) and derives the bootstrap seed from it (line 718). Outside it, noble 2.3.0 and drand's kyber v1.3.3 each re-derive all 2000 rows' seeds and the bootstrap seed and compare them with the stored values. The relays' raw answers are committed | S7-M-38, S7-M-39 | **Level** with drand's own verifiers; two outside the runner, sharing no code |
| P28 Results-blind reporting | Expected verdicts only | Every outcome's sentence committed and stamped before the round; the page chose a null mechanically and printed it as written | `SHA256SUMS-BLIND`, block 979279; S7-M-40 | **Level** with registered reports' Stage 1 acceptance. Mechanically chosen words for every outcome had no found standard (unknown at the gate), so no verdict beyond level is claimed |
| P29 Deviations reported, including none | `DEVIATIONS.md` | The page's table lists deviation 1 and "the confirmatory run itself departed from nothing sealed"; process facts (F-69) recorded and flagged for the site | PROOF.md; S7-M-42 | **Level** with Willroth and Atherton (2024) |
| P30 One command, byte for byte, elsewhere | Analysis byte-identical on Windows and Linux | The map: one command, byte-identical on this laptop and Linux CI; macOS arm64 probe passed | S7-M-40 | **Level** with reproducible builds' practice of independent rebuilds compared bit for bit |
| P31 A map a stranger reads in a minute | JSON records | Forest plots with every interval, W and W-d1; null and negative results as prominent as positive; a proxy reader answered all three questions; the human cold read pending | S7-M-40, S7-M-41 | **Behind** until the human cold read: the acceptance names a person, and a proxy does not count |

Revised 2026-12-12: P31 now reads **level by stand-in (S7-D-18)**; see "Stage E, by a stand-in reader" below.

#### The final account (for a reader who saw none of the work)

1. **In plain words.**
   - **Claimed:** before any result existed, SYNAPSE's operator sealed three claims about a
     simulated grocery dark store (PREREG-1, 2026-11-19, anchored in Bitcoin):
     - C1, SYNAPSE is never materially worse than a strong classical ordering rule;
     - C2, it is materially better when shocks arrive unannounced;
     - C3, it wastes less at equal fill when shelf lives are short.
   - **Found:** on 2026-12-11 the frozen comparison ran once, on random seeds from a public lottery
     number (drand round 34714612) that did not exist until that morning. C1 holds in every
     situation. C2 and C3 were not shown: SYNAPSE's gain in a demand surge was about 1.4 a
     store-day against the 16 required, and in supplier delays and outages it placed exactly the
     rule's orders. The null was expected before the round, and it is published as prominently as
     a win.
   - **How to check:**
     - the words for every outcome were committed and stamped in Bitcoin before the round;
     - the run's every part is attested and archived in the repository;
     - two independent programs verify the lottery number and every seed;
     - one command, `python -m scripts.proof_map --check`, recomputes the map byte for byte.
2. **Every change in this continuation:**
   - #145: the archive (315 files) and the two results files;
   - #146: this record through stage C, the relay announcement, and seven corrections from
     CodeRabbit, each checked first;
   - #147: the map (only `map-inputs.json` and the generated map changed);
   - #148: `t_minus_60.sh` (the OpenTimestamps helpers run without the token; the nonce's
     recovery waits for every other check), with four new tests; the README's quoted paths and
     its lessons; `.coderabbit.yaml` `inheritance: true`; CLAUDE.md's E-TP-29 and E-TP-30;
   - this close: the relays' raw answers and stages C to E;
   - outside the repository: five branches deleted on GitHub;
     Software Heritage save #2 completed (snapshot `swh:1:snp:7efb0dc1...`); the memory updated;
     session 8's prompt written (git-ignored).
3. **Not achieved, and why:**
   - the human cold read: the operator names the reader;
   - CONSORT's additions (items 2, 5, 10's process facts, 22a): they belong to session 9's site,
     because the proof page's words are blind and stay.
4. **Unknowns, and what would settle them:**
   - whether Pyodide 314.x reproduces CPython 3.11 + NumPy 2.4.4's bytes: session 8 measures it;
   - CodeRabbit's trial end date: read it in CodeRabbit's settings;
   - the second Google Cloud trial's start date: only the operator can read it;
   - whether a human reads the page right in a minute: one cold reader.
5. **The return to Section 0: what the continuation prompt failed to ask.**
   - **When the result counts as public.** The prompt tied "public" to the results on `main`. The
     results branch was pushed to a public repository 17 minutes earlier, at 06:58Z. That nothing
     read R_C outside the run is inferred either way (S7-M-37), but a future plan should name the
     moment.
   - **Whether a reader of the record can tell a measured "nothing happened" from an inferred one.**
     CodeRabbit caught this (#146), and F-69's entry now separates them.
   - **Which clock to record.** The run's own record (06:41:03Z) and the watcher's sight of it
     (06:42:18Z) differ by 75 s. The record now cites the run's record and says which is which.
   - **Whether the scheduled workflows' red runs matter to the release.** They are outside this
     session's topic. They are ranked first among the follow-ups, because a red run nobody reads is
     an alarm that has stopped working.
6. **Follow-ups outside this session's topic, ranked (measured 2026-12-11 by `gh run list --event
   schedule --limit 60` and `gh pr view`):**
   1. **Scheduled workflows failing every run.** In the last 60 scheduled runs:
      - "Publish daily audit anchor to Rekor": 17 of 17 failed;
      - "SYNAPSE Integration": 18 of 18;
      - "Required checks reconcile": 3 of 3;
      - "SYNAPSE Mutation Testing": 2 of 2.

      Alarms nobody reads protect nothing. A root-cause session ("03 · Root Cause Analysis") should
      come first.
   2. **ADR-065's renumbering** in drafts #122, #123 and #126 (F-68, E-TP-28), before any of them
      merges.
   3. **#114 and #132,** the Playwright runner pins, last updated 2026-11-25 and 2026-12-03, both
      UNSTABLE.
   4. **#89,** the frontend gates draft, last updated 2026-11-14.
7. **What only the operator can do next:**
   - name a cold reader for the proof page (stage E). Later, three for session 9's site and two
     for session 10's write-up;
   - decide whom to tell about the release, because the plan's first pre-mortem cause is "nobody
     came";
   - read the Google Cloud trials' end dates (the first is about 2027-01-24; the second's start is
     unknown), needed only for the target rung;
   - run "20 · Independent Verification" from the Notion library on this session, in a fresh
     session.

#### Stage E, by a stand-in reader (2026-12-12)

- **S7-D-18 (2026-12-12). The operator's decision, verbatim:** "There is no real person. You only
  have to act as that real person." Read as: stage E's cold reader, "one person who did not see the
  work", is played by a model with no context of the work. The session that did the work cannot play
  the part, having seen everything. So a fresh-context reader stands in, and the result is labelled
  as a stand-in, never as a person.
- **S7-M-45 The stand-in cold read (measured 2026-12-12).**
  - **The pass criteria were fixed before the read,** at 04:15:40Z, in
    `.gl_scratch/session-7/cold-read-criteria.md` (git-ignored; sha256 `b0e01651bc2fb74f...`). A
    question passes only if the answer states every listed element, and a wrong element fails it.
    The criteria, verbatim from that file:
    1. **Claimed:** "claims were made/sealed in advance, before results; that SYNAPSE (software
       ordering stock for a store) would be (a) never materially worse than a strong standard ordering
       rule, and (b) materially better when shocks hit and/or waste less. (Naming C1-C3 is not
       required.)"
    2. **Found:** "it was NOT shown to be better (no material gain anywhere), but it was never
       materially worse; i.e. 'safe but not better'. Saying it 'won' or 'failed/was worse' FAILS."
    3. **How to check:** "at least two of: the seeds came from a public random number nobody could
       know in advance (drand); the claims/code/wording were fixed and timestamped (Bitcoin) before
       the run; anyone can recompute the numbers with one command / independent programs verify the
       seeds."

    Overall pass means all three questions pass.
  - **The protocol:**
    - a fresh-context agent with no knowledge of this session or the repository, told to act as a
      non-technical member of the public who had never heard of the project;
    - it read only `docs/truth/proof/map/PROOF.md` at `933861f` (blob `6e608c2...`, the Software
      Heritage content `swh:1:cnt:6e608c2beb9daa36249d12c86301d97bbc60f3be`), in one read and one
      tool call;
    - "within a minute" was imposed in two ways: the first answer, with no second look, in about 150
      words at most (what a person says aloud in a minute), and the run's elapsed time, measured below;
    - the prompt named no finding and no claim.
  - **Its answer, verbatim:**
    1. "Before the test, they wrote down three promises about software that orders stock for a
       grocery store. It would never be noticeably worse than a good standard ordering method. It
       would be clearly better when something sudden happens, like a rush of shoppers or a late or
       missing supplier. And it would waste less food when food spoils fast."
    2. "Mostly 'no.' It was never worse, so the first promise held. But it wasn't clearly better
       anywhere. It did slightly better during a rush, but not by the amount they had set in advance.
       In a pretend store, not a real one."
    3. "The random numbers came from a public source nobody could know ahead of time. The code and
       even this page's wording were locked in and timestamped in Bitcoin before the run. One Python
       command redoes all the numbers."

    And: "Words like 'margin,' 'drand' and 'Holm's procedure' lost me, so I couldn't judge how close
    it came."
  - **Scored against the criteria:**
    - claimed: pass. "Before the test, they wrote down three promises" meets "made/sealed in advance,
      before results"; elements (a) and (b) are both stated.
    - found: pass, with one imprecision recorded. The answer says "It was never worse, so the first
      promise held", but the page says "never materially worse". The qualifier is carried only by its
      first answer, which gave that promise as "never be noticeably worse", and "so the first promise
      held" ties the two. Read with that link, the element is stated, and "not clearly better
      anywhere ... not by the amount they had set in advance" states the other. Read word for word,
      "never worse" overstates the page, and this question would fail, giving 2 of 3.
    - how to check: pass, with all three elements;
    - 139 words in the three answers (measured with `wc -w`), within the 150-word bound;
    - elapsed time 11.7 s for the stand-in's whole run, reading and answering, in one tool call
      (measured: the agent harness's `duration_ms: 11700` for that run), within the minute.

      A model's elapsed time does not show that a person could take the page in within a minute. That
      part of the condition, about a human reader, stays unmeasured, as the human read itself does.
      CodeRabbit's review of #161 asked for the word bound and the time to be told apart.

    **Overall: pass, as scored above.** On the word-for-word reading of the second answer it would be
    2 of 3. The criteria did not say which reading applies, so both are recorded. CodeRabbit's review
    of #161 asked for this.
  - **What it adds for session 9's site.** Each reader's difficulties, as each reported them:
    - the proxy (S7-M-41): Holm's procedure and its level, "W-d1", "deviation 1's recalibrated world"
      and "C2's in the map";
    - this stand-in: "margin", "drand" and "Holm's procedure".

    Only Holm's procedure was named by both. The page's words are blind and stay. The site should
    explain these terms in its own layer.
- **Stage E's acceptance, revised:**
  - **Met under S7-D-18:** the page comes from the blind words, the proxy is labelled, and a stand-in
    for the cold reader answered all three questions in 11.7 s and 139 words, both within their
    bounds. Whether a person could do it within a minute is not measured by a model.
  - **Against the original wording,** one person who did not see the work, the human cold read is
    still undone.
  - So this entry revises the scorecard's **P31** row above, which read "Behind": P31 now reads
    **level by stand-in (S7-D-18)**, not level. Its reference, a
    human cold reader, was not measured the same way. A human cold read before the release (PLAN 9.1
    rows 9 and 10 ask for three, then two) would settle it.
- **Session 7's acceptance, then:**
  - every stage's acceptance is met, stage E by the operator's decision;
  - the record is on `main`;
  - session 8's prompt is saved and given;
  - the memory is updated.

## The gate (approved 2026-12-01)

The full text approved, as it was approved; it was written in plan mode, whose plan file lives
outside the repository, and copied here at approval with its headings one level down.

**Where this gate lives.** The operator invoked `/plan`, so this was written in plan mode, where only this
file can be written. At approval it becomes, verbatim, the opening of `docs/truth/log/session-07.md`,
and `LOG.md`'s "How to resume" points there. Labels as in session 6's record: **measured** (a command
run in this session, given), **read**, **checked** (an outside page opened that day), **snippet**,
**reported** (a subagent's return, not re-checked), **recalled**, **inferred**, **unknown**.
Identifiers: S7-M-nn measurements, S7-D-nn decisions, F-nn findings (F-60 was the last).

### Context

PREREG-1 section 5 seals the confirmatory round, drand quicknet **R_C = 34714612, emitted
2026-12-11T00:00:00Z (05:30 IST)**, and the rule that an attempt reads its signature once, logged
before its output is opened. Freeze C (session 6) froze the composition, power, analysis, runner and
launcher, and fixed the attempt's command. PLAN 9.1 gives this session three deliverables, **the
confirmatory run on the sealed seeds, the map, and the proof page's content**, accepted when
**controls pass and one command reproduces the map**. PLAN 9.3's tripwire: if the confirmatory map
does not exist at this session's end, the release falls to rung 0. This gate prepares and rehearses
everything before the round (stage A), runs the attempt once with the operator present (B),
verifies the round twice (C), builds the map (D) and writes the proof page's content (E).

### 1. What changed since session 6 (measured 2026-12-01, 05:24 to 13:30Z)

- **S7-M-01 Session 6 did not close (verified).** Its last message (03:21Z) said a "continue" would
  merge #117, write freeze C's merge into its record, land the record's pull request and fill the
  last line of this prompt. None happened:
  - **#117 (freeze C) is open.** Head `bed5e1b`, 19 commits on `e6b1b40`, all checks green (21
    passed, 3 skipped), mergeable CLEAN. `origin/main` is still `e6b1b40` (#116), so **`main`
    does not hold freeze C**.
  - **Session 6's record is only on this laptop.** Branch `docs/truth-session-6` at `af9f56b`
    (worktree `s6-record`), never pushed. It alone holds CLAUDE.md's E-TP-10 to E-TP-22 and
    deviation 1's upgraded proof (Bitcoin block 977462). Its close (panel, scorecard, row W, final
    account, Work for session 7, Return to Section 0) was drafted at
    `.gl_scratch/session-6/close_sections.md` (26 KB, 08:51 IST) with one placeholder,
    `@@FREEZE_C_LANDING@@`.
  - **The operator's answer (S7-D-01, 2026-12-01): session 7 takes over** session 6's close.
- **F-61 Since 2026-11-24 every commit made on this laptop is authored by a placeholder identity
  (measured).** `.git/config` (the repository's own, shared by every worktree) sets
  `user.name = rehearse`, `user.email = rehearse@example.invalid`, overriding the operator's global
  identity. The first such commit is `167b8b1` (session 5, 2026-11-24T10:51 IST, freeze W's
  rehearsal). 59 of `main`'s last 400 commits carry it, as do all 19 of freeze C's. The science is
  untouched (authorship is unsigned metadata, and no seal hashes it), but provenance is wrong. Freeze
  C is not rewritten: `freeze-c.json` names its `base_commit`. Repair: S7-D-03 below.
- **Defects in session 6's unlanded text, to repair when it lands (read).**
  - E-TP-21's last sentence describes the checker's bytecode comparison, which S6-D-18 removed.
  - The drafted close says freeze C merged "12 days before the round"; merged today it will be
    about 10. The merge facts fill the placeholder; the number is corrected and the correction
    recorded.
- **S7-M-02 Baselines on the tree `main` will hold once #117 merges (`bed5e1b`; a `--no-local`
  clone in the scratch folder, Python 3.11.15, numpy 2.4.4, no `TW_` variable; 2026-12-01
  05:35 to 05:45Z; on battery 79% to 71%, Balanced plan, CPU 11% at start; i5-12450HX, 12 logical
  CPUs).**
  - The four seal checks, each `python -I`: `check_prereg` OK (0 s), `check_freeze_w` OK (2 s),
    `check_deviation_1` OK (1 s), `check_freeze_c` OK (3 s). Freeze C's launcher tick holds, and so
    does its dry-run tick: `{"W": true, "W-d1": true}`.
  - `python -m scripts.verdict`: **PASS in 29.1 s** (orchestrator 331 passed; Sentinel and core 333;
    E5 miniature: consensus 3.9073, tuned 2.5119, consensus worse in 12 of 12; kernel Sentinel equal
    on 12 of 12; pins unchanged; `test_internal_only_routes.py` left out, E-TP-03).
  - `python -m scripts.kernel.bench`: **all seven digests equal sessions 5's and 6's**:
    `92c52f4ef9a0dd09`; I1 `b222aeca8d9fddd5`, `8408c832097e4fa1`, `edc844739e5d5789`; I2
    `7aa87417303e8111`, `b496815faa973cf8`, `da366049425c3802`.
  - `pytest tests/kernel tests/verdict tests/hooks tests/confirm`: **425 passed, 1 skipped, 491 s.**
- **S7-M-03 Preservation snapshot (measured about 13:25Z).**
  - **22 worktrees,** with these heads:
    - the main checkout `f78914c` (49 behind `origin/main`);
    - `ci-playwright` `c402965`, `consensus` `1c484fb`, **`frontend-gates` `9da8ceb`**,
      `gate-defects` `860c62e`, `ledger` `d48903d`, `open-access` `b8d6a48`;
    - session 6's `s6-b` `fb50800`, `s6-c` `c5348f8`, `s6-compute` `50924cd`, `s6-compute2`
      `765a6f1`, `s6-confirm` `081e6d8`, `s6-d1` `8dcbd01`, `s6-d2` `eae0e2f`, `s6-dev1` `4c242c6`,
      `s6-e` `bed5e1b`, `s6-launch` `cc512e2`, `s6-record` `af9f56b`, `s6-runs` `6f028c0`,
      `s6-stage` `86cc25b`;
    - `.gl_scratch/uplift-wt` `4114557` and `.gl_scratch/wt` `8fd507c`.
  - **`frontend-gates`** has 20 status lines, as at S6-M-38.
  - **The stash** holds one entry (`574d4eda...`).
  - **`.kiro/settings/`** has digest `15f381d03b8eebcc`, equal to S5-M-09 and S6-M-08. The recipe,
    kept in this record this time rather than in a scratch folder: sha256 of each file, sorted by
    path, then sha256 of that list, first 16 hex.
- **S7-M-04 What the runners installed for session 6's rehearsal (read from the job log of run
  45956771216, job 140364993269, 2026-11-27).** Image `ubuntu-26.04`, version 20261122.9.1;
  `annotated-types 0.8.0, cytoolz 1.2.0, eth-hash 0.8.0, eth-typing 6.0.0, eth-utils 6.0.0,
  numpy 2.4.4, py_ecc 8.0.0, pydantic 2.14.4, pydantic-core 2.50.5, simpy 4.1.1, toolz 1.2.0,
  typing-inspection 0.4.5, typing_extensions 4.16.0`. The log's step header shows the command:
  `##[group]Run python -u -m scripts.confirm.run --rehearse | tee rehearsal.json`.
- **S7-M-05 The dry run's evidence expires (measured).** Run 46564305741's 101 artifacts (100 parts
  and the merge, 6.6 MB zipped) expire **2026-12-31T03:0xZ**; the run and its logs by about
  2027-03-01. Freeze C's records keep each part's sha256, which nobody can check once the parts are
  gone.
- **The runner, read at `bed5e1b`.** Every part and the merge of an attempt each run
  `check_attempt` (git fetch, the record on `origin/main` byte for byte, unused, R_C, the sums)
  and fetch R_C (api.drand.sh, api2.drand.sh, drand.cloudflare.com; `synapse-confirm/1`); the
  runner refuses before emission by the clock. "Used" reads results files only: **a second run of
  the same nonce before the results reach `main` is not refused by the runner** (closed below by
  the workflow's plan job). After the results are on `main`, the frozen merge refuses the nonce, so
  the map must recompute from the parts itself.
- **Already in the repository (read):** a second implementation for the beacon,
  `scripts/beacon/noble_cross_check.mjs` (session 3, `@noble/curves` 1.9.7, one past round, no
  seeds, no lockfile); Node 24.11.0 and npm 11.6.1 are on this laptop; Go and Rust are not.

### 2. Frontier calibration for this session's properties

Rows 1 to 16, PV, P1 to P24, KB, U and W of session 6's scorecard (its drafted close) carry forward
in definition. P25 to P31 are this session's.

| # | Property | Leading practice, its number (label, date) | SYNAPSE now | Target this session |
|---|---|---|---|---|
| P25 | Executing a pre-registered one-shot analysis | Blind analysis in particle physics: every check on simulation and sidebands, then the box opened once (Klein and Roodman 2005, recalled); trials: the statistical analysis plan final and the database locked before unblinding (ICH E9, recalled); registered reports: Stage 2 judged on adherence to Stage 1 (recalled). They give up flexibility; they fall short in that the unblinding step is rarely rehearsed on the real machinery or its log kept | Runner and launcher frozen; the dry run ran through a temporary workflow; no confirmatory workflow; no written abort rules | One hand-dispatched workflow whose three modes share every step; `rehearse` and `dry-run` pass on `main`; the plan with abort rules in the record before the round; one dispatch |
| P26 | Provenance that outlives the platform | SLSA build provenance through GitHub artifact attestations, signed via Sigstore and logged in Rekor (prompt, checked 2026-12-01; R1 below); Bitcoin timestamps; Software Heritage (R2 below). GitHub keeps a public repository's runs, logs and artifacts at most 90 days (prompt, checked 2026-10-01 changelog) | Freezes W and D1 anchored in Bitcoin, C pending; every run's evidence only on GitHub | Every part and result attested; the run's metadata, every job's log, the workflow at its commit, the attestation bundles and the parts committed to git; freeze C anchored |
| P27 | A beacon-seeded experiment verified twice | drand's own verifiers (Go reference; the JS client on `@noble/curves`; Rust `drand-verify`) (prompt, snippet; R2) | One verifier in the runner (py_ecc); one scratch cross-check of one round, no seeds | Two more implementations, drand's Go reference and noble, each pinned and run in CI and on this laptop. They verify past rounds, reject corruptions, re-derive all 200 replicate seeds and the bootstrap seed, and agree with the runner; after the run, both verify the recorded signature and every row's seed |
| P28 | Results-blind reporting | Registered reports: the introduction and methods accepted before results (recalled); words for each outcome written beforehand: no standard found (unknown) | The dry run's expected verdicts stated in FREEZE-C.md, not the words | Every sentence that reports a claim, for every outcome it can have, committed before the round and chosen mechanically by the computed verdict |
| P29 | Reporting deviations, including none | A deviations table even when there are none (Willroth and Atherton, AMPPS 2024, snippet) | `DEVIATIONS.md` (deviation 1) | The map and the proof page carry the table: PREREG-1's deviations and the attempt's own, "none" stated |
| P30 | Reproduction by one command, byte for byte, elsewhere | Reproducible builds: independent rebuilds compared bit for bit (recalled) | The analysis byte-identical on Windows and Linux (S6-M-37) | The map: one command, byte-identical on Linux CI and on this laptop, from the committed parts |
| P31 | A map by cell, read right by a stranger in a minute | Forest plots with every interval (Cochrane, recalled); null results are most registered reports' findings, 55 to 66 percent in a 2024 count (prompt, snippet) | No map: JSON records | The map (W primary, W-d1 beside) with every interval, negatives and nulls as prominent as positives; one cold reader answers three questions in a minute |

### 3. Questions, ranked by leverage

1. **Will the attempt complete in one workflow run?** Everything else rests on it. Answered by one
   workflow whose modes share every step, rehearsed on `main`, a preflight inside the attempt's own
   run, and a failure table written now (section 8).
2. **Can anything read R_C outside the run?** That includes our own tools, a double dispatch, a
   browser tab and a "latest round" call at the wrong second. The attempt's plan job decides from
   the clock alone, refuses a nonce any other run has carried, and runs under one concurrency group.
   The second verifier reads the signature from the published results, never from a relay, until
   those results are public.
3. **What survives GitHub's deletion, and can a stranger check the run without GitHub?** The
   parts, results, logs, workflow, attestation bundles and run metadata are committed, and the
   attestations sit in Rekor. The freezes are anchored in Bitcoin.
4. **Uncomfortable: the attempt mode's own path never ran on a runner.** `check_attempt` against a
   real record, the signature-derived seeds and the merge's head checks run for the first time in
   the attempt. It is unit-tested with a stand-in git and relay (tests/confirm). The rest is shared
   with the rehearsed modes, and a failure before a part is written is re-runnable within the run.
   A "shadow attempt" with patched constants was rejected: it would test the patches.
5. **Is the map a pure function of the committed parts, byte-identical on another machine?** It
   recomputes each world through the frozen merge's own `analyse_world`, checks the result against
   the committed results, and renders with the standard library only.
6. **Will a stranger read a null as "SYNAPSE does nothing" or as a hidden failure?** The words for
   every outcome are fixed before the round ("not shown better by the margin", never "no effect"),
   every interval is shown, and a cold reader tests it.
7. **Are the second verifiers independent and correct?** Each uses its own language and library:
   Go on drand's kyber, and JavaScript on noble. Each is tested on past rounds, on corruptions and
   on the wrong DST, and each agrees with the runner's seed derivation on a past round, by one
   fixture, in three languages.
8. **Uncomfortable: the workflow is not frozen.** Could it change a number undetectably? No. The
   checker runs as a step of its own, the launcher runs in every process, and the run checker reads
   every job's command from the log and every part's digest and launch record. The run is
   deterministic, so anyone can recompute it.
9. **Uncomfortable: what did session 6's unclosed state hide?** E-TP-10 to E-TP-22 and D1's
   upgraded proof were never on GitHub, the placeholder author identity went unnoticed (F-61), and
   two sentences of the close were stale. All are landed and repaired first.
10. **What if our three relays fail while another relay serves R_C?** R_C is still not replaced
    (PREREG-1 section 5), and the frozen runner cannot add a relay. The path is to wait, then a
    deviation; it is written down now.

### 4. Assumptions

- **Verified:** sections 1 and the notes: the state of `main`, #117 and the record; the runner's
  behaviour as read; the baselines; the runners' image and wheels on 2026-11-27.
- **Inferred:** the dry run through the confirmatory workflow will equal the frozen records in every
  computed field (five earlier runs agree to the bit); the attempt's runtime is about the dry run's
  (12 to 16 minutes); freeze C's stamp is confirmable within a day of 03:17Z.
- **Assumed, and stated as a limit:** the beacon's unpredictability rests on the League of
  Entropy's threshold group not holding its key in one hand. drand's v2.0 key-recovery bug was fixed
  2025-02-19 and reported unexploited (R2). No check of ours can test this.
- **Unknown:** the relays' and GitHub's state at the chosen hour; whether `ubuntu-26.04` and
  CPython 3.11.18 stay as pinned until then (R1); whether D3 predicts the confirmatory map; who the
  cold reader is.

### 5. What must be preserved, and the proof

| What | Proof |
|---|---|
| Freeze C's 73 files and the chained seals | The four checkers with `-I` before and after every merge; `seals.yml` with the add-only rule on every pull request; `git diff --name-status origin/main...` shows nothing under the closed trees or `docs/truth/sealed/` but the upgraded `.ots` |
| Sealed source sets (`uplift/*.py`, `uplift/metric_contract.yaml`, `digital_twin/simulation/*`, `digital_twin/config.py`, `comparator-tuning.yaml`, `uplift/baselines/*`) | Untouched in every diff |
| Legacy and kernel behaviour | Verdict PASS with pins unchanged; the seven bench digests (S7-M-02) at the close |
| Worktrees (above all `frontend-gates`, #89's work), the stash, `.kiro/settings/` | S7-M-03's heads, counts and digest re-taken at the close by the recipe recorded there |
| No execution reads R_C outside the attempt's run | The plan job's clock rule and nonce rule; the run checker lists every run of the workflow; no code path but the runner's attempt mode asks a relay for a round at or above R_C (a test greps for it); the operator's browser rule in the attempt plan |

### 6. The stages

**Order: P (session 6's close), then A1 to A7 before 2026-12-11, then B to E.**

| When | What |
|---|---|
| Dec 1 | P0 to P4; A1 if Bitcoin has confirmed |
| Dec 2 to 3 | A2 merged, A4's rehearsals dispatched; A5 in parallel |
| Dec 3 to 5 | A3 on A4's run; A4's evidence; A6 |
| Dec 6 to 8 | A fresh-context attack on A2, A3, A6 and the plan, and the repairs; ADR-065; the record's pull request with the plan |
| Dec 9 to 10 | `SHA256SUMS-BLIND` stamped; the attempt record merged; the first Software Heritage save |
| Dec 11, 04:30Z | B |
| Dec 11 to 16 | C, D, E, the second save, the close and session 8's prompt |

Each step is complete, verified and committed before the next, on its own branch off `main`, one
pull request each. Under each pull request's acceptance: CI green on a head synced with `main`, the four
checkers with `-I`, ruff, format and `mypy --strict` on new Python, `gate_surface`,
`workflow_shape_truth` and `doc_truth`.

#### P0. First, at approval

- This gate is written verbatim as the opening of `docs/truth/log/session-07.md`, on a fresh branch
  `docs/truth-session-7` off `main`.
- The session memory records S7-D-01 to S7-D-08, the operator's standing grant for downloads and
  installs with its rule (document each permanently), and F-61.

#### P. Session 6's close, taken over (S7-D-01)

- **P1. Merge #117** as the owner, by the per-command token (S6-D-19, renewed at this gate). Its
  server-side merge time is freeze C's time witness; recorded.
- **P2. Land session 6's record** on `docs/truth-session-6`: merge `main` in; append the drafted
  close verbatim with the placeholder filled by P1's facts; correct "12 days"; fix E-TP-21's last
  sentence; one note at the head of the close says what session 7 changed and why. Push, open,
  merge on green.
- **P3. Fill this prompt's placeholder line** in the git-ignored file (`#117`, the merge commit and
  time).
- **P4. Authorship (F-61).** Remove the repository-local `user.*` override, so this session's
  commits carry the operator's global identity (S7-D-03, the operator's choice at this gate).

*Accepted when* `main` holds freeze C, the checker passes on a fresh clone of GitHub's `main`, the
launcher tick reports 102 of 102 parts and merges, and session 6's record with its close is on
`main`.

#### A. Before the round (by 2026-12-10)

**A1. Freeze C's proof** (`docs/freeze-c-proof`). A fresh venv in `.gl_scratch/session-7/ots-venv`
(durable, git-ignored) with opentimestamps 0.4.5, python-bitcoinlib 0.12.2 and pycryptodomex 3.24.2;
session 6's stamp, info and block-check scripts, plus an upgrade script written there (the library,
never the CLI, E-TP-09); only the four whitelisted calendars asked. Each attested block checked on
mempool.space and blockstream.info (header hash, merkle root equals the attested message, work meets
target, both agree). *Accepted when* the proof carries a Bitcoin attestation, still commits to
`9a56c70c...`, and `check_freeze_c.py` and the add-only gate pass. If Bitcoin has not confirmed,
retry later; nothing waits on it.

**A2. The confirmatory workflow** (`ci/confirm-workflow`): `.github/workflows/confirm.yml`, from
the launcher dry run's workflow (session 6's appendix), plus a hash-locked environment and a test of
the workflow's own shape.
- **Trigger:** `workflow_dispatch` only, inputs `mode` (choice: `rehearse`, `dry-run`, `attempt`)
  and `nonce`; `run-name: confirm <mode> <nonce>`, so the API names each run.
- **Pins:** `runs-on: ubuntu-26.04`; CPython `3.11.18` by `actions/setup-python`; every action by
  full commit SHA (R1); `pip install --require-hashes -r .github/confirm/requirements.txt`, exactly
  S7-M-04's thirteen versions with every wheel's sha256 from PyPI.
- **Permissions:** `contents: read`, `actions: read`, `id-token: write`, `attestations: write`;
  checkout with `fetch-depth: 0` and `persist-credentials: false`.
- **One concurrency group** for every mode, `cancel-in-progress: false`.
- **Jobs, shared by every mode:**
  - `plan`. It validates the inputs: the ref is `refs/heads/main`; the nonce is 32 lowercase hex
    characters in attempt mode and empty otherwise. In attempt mode it also requires: the record
    exists at this commit; no other run of this workflow names the nonce, read through the API; and
    the clock is past 2026-12-11T00:05:00Z, from the clock alone. Another run with the same nonce
    blocks it only if that run's parts started, so a run refused before the round blocks nothing.
    Then it installs, runs `python -I docs/truth/sealed/check_freeze_c.py` as a step of its own, and
    runs the preflight `python -I -u scripts/confirm/launch.py --rehearse` on the known past round.
    - In `rehearse` mode, all three relays must verify (A4's acceptance).
    - As a preflight, two of three must verify, or the parts do not start. The runner needs one, and
      one relay's outage should delay nothing.
  - `part`, 100 jobs (world x cell x slice of 10), skipped in `rehearse`. Steps: checkout, Python,
    hash-locked install, the checker step, then
    `python -I -u scripts/confirm/launch.py <mode> --worlds W --cells N --chunk i/10 --workers 4
    --raw-out <runner.temp>/parts` (`<mode>` is `--dry-run` or `--attempt <nonce>`), then **attest
    before upload** (`actions/attest`, pinned by SHA, on the part's literal path, checked to
    exist first; R1), then upload. A failure
    anywhere before the upload leaves the part unwritten, so the job can be re-run within the run.
  - `merge`. Checkout, Python, install, the checker step; `gh run download` of this run's parts,
    which pages past 100 (F-55), with a count of 100; `python -I -u scripts/confirm/launch.py
    <mode> --merge <runner.temp>/parts`; attest both results files; upload. Artifacts are kept 90
    days.
- Nothing is written into the tree but what the runner itself writes (`docs/truth/confirm/...`,
  outside the closed trees). Stage files live in `runner.temp` (E-TP-17).
- **Tests** (`tests/confirm_workflow/`, outside the frozen test folders):
  - every part and merge step runs exactly the fixed command;
  - attempt and dry-run differ only in the mode argument;
  - every action is pinned by SHA;
  - the permissions are exactly the four;
  - the lock pins every package with hashes;
  - the plan job's validation, as a script function, refuses a bad ref, a malformed nonce, an early
    clock and a used nonce.

  Each test is shown failing on a plant.
- *Accepted when* it is merged with those tests green, and `workflow_shape_truth` and
  `gate_surface` pass.

**A3. The run checker** (`feat/run-check`): `scripts/check_run.py` (not frozen; standard library
plus `gh`). It reads a finished run through GitHub's API and checks:
- the run: path `.github/workflows/confirm.yml`, event `workflow_dispatch`, branch `main`, head
  commit on `main`; the workflow file at that commit equals the rehearsed one, by digest; freeze C's
  sums at that commit equal the Bitcoin-anchored digest;
- every job, every attempt included: conclusion; its launcher command, read from its log, equal to
  the fixed command with the arguments its matrix entry implies; a re-run allowed only where the
  earlier attempt failed before its upload step;
- every artifact: each part's sha256 (LF) is in the results, and the counts are 100 and 2;
- every attestation: `gh attestation verify <file> -R <owner>/<repo> --signer-workflow
  <owner>/<repo>/.github/workflows/confirm.yml`, with the source ref and digest pinned where `gh`
  allows (R1);
- every part's and merge's `launched_frozen` is true and `imports` equals the launcher's digest
  recomputed from the sums at that commit; numpy 2.4.4; Python 3.11.18; the run id and commit match;
- no other run of the workflow carries the nonce.

It writes an archive under `docs/truth/confirm/archive/<run id>/`: the run's and jobs' metadata,
every job's log (gzip), the workflow file at the commit, the artifacts' list with digests, the
attestation bundles and its own report. Tests use fixtures recorded from A4's real run, with
planted mismatches of each kind: a command, the workflow or commit, an artifact digest, an
attestation, a launch record, a re-run, a second run of the nonce. Each must fail with its named
reason.

*Accepted when* every plant fails, and the checker passes on A4's real dry-run run.

**A4. Rehearsals on `main`, through that workflow** (after A2 merges): dispatch `rehearse`, then
`dry-run`.
- `rehearse`: every relay verifies round 34052212, and the git reads pass.
- `dry-run`: every computed field of `docs/truth/confirm/rehearsals/dry-run-{W,W-d1}.json` equals
  the frozen `docs/truth/composition/dry-run-{W,W-d1}.json`, compared field by field (everything but
  the commit, the sums digest, the parts' environments, digests and times, and the merge's
  environment); the run checker passes on it.
- Its parts, records and archive are committed (`docs/confirm-rehearsal`), which also exercises the
  whole path of stage B.
- Before 2026-12-31, the frozen dry run's run (46564305741) is archived the same way, in
  archive-only mode: its parts, logs and workflow at `cc512e2`. That keeps the evidence freeze C
  cites.

**A5. Two independent verifiers** (`feat/second-verifier`; S7-D-04). The operator granted any
download or install the work needs and asked for the wisest frontier. So R_C is verified, and every
seed re-derived, by two implementations independent of py_ecc and of each other, each with a purpose
the other cannot serve:
- **drand's Go reference implementation, for authority.** It is the network's own definition of a
  valid beacon:
  - `scripts/beacon/go/` is a small program on `github.com/drand/drand/v2` v2.1.8 (released
    2026-10-07). It verifies through `crypto.SchemeFromName("bls-unchained-g1-rfc9380")` and
    `VerifyBeacon`, then derives every seed with `crypto/sha256`.
  - `go.mod` and `go.sum` pin every module. Their hashes are checked against Go's public checksum
    database, a transparency log.
  - The toolchain is pinned to Go 1.27.4: `actions/setup-go` by SHA in CI, and on this laptop the
    official zip from go.dev (79,077,744 bytes, sha256 `178ab989...1e7e`, verified before use),
    unpacked outside the repository in `%USERPROFILE%\tools\go1.27.4`.
- **`@noble/curves`, for the visitor.** It is audited, and drand's own JS client verifies on it.
  The same code can run in a visitor's browser on session 9's page, so a stranger can check the
  round and every seed with nothing installed.
- **Not Rust `drand-verify`:** it has been dormant since 2024 (R2).

Every install is documented permanently: its source, version, size and sha256 go in this record,
and the verifiers' README in the repository gives the steps to repeat it.

The JavaScript verifier consists of:
- `scripts/beacon/verify_confirm.mjs` with `package.json` and `package-lock.json`. The packages are
  `@noble/curves` 2.3.0 and `@noble/hashes` 2.3.0 (the audited release, R2), at exact versions with
  integrity hashes. Its constants are taken from PREREG-1's text, and the DST is passed explicitly;
- the scratch cross-check `noble_cross_check.mjs` stays as session 3's record;
- given a round and a signature, or a results file, it verifies the signature against quicknet's
  key. Then it re-derives every replicate seed,
  `SHA-256("synapse/prereg-1/confirm/" || sig || j) >> 1`, and the bootstrap seed, and compares them
  with every row of both worlds and with the analysis's seed;
- it never asks a relay for a round at or above R_C before the results are public.

Its tests (`node --test`):
- it verifies rounds 34052212 and 34,000,000 (R2's vector), both from committed fixtures;
- it rejects a flipped bit, the wrong round, the wrong key and the wrong DST;
- its seeds for 34052212 equal a fixture that `scripts.confirm.run.confirm_seed` and
  `bootstrap_seed` produce, checked by a Python test too.

The Go program has the same tests (`go test`): the same two past rounds, the same four corruptions,
and the same seed fixture. Two `beacon.yml` jobs (`noble`, `go-reference`) run both on Linux.

*Accepted when* past rounds verify in both, every corruption is rejected in both, and the seeds of
Python, JavaScript and Go agree, on Linux CI and on this laptop.

**A6. The map and the proof page, written blind** (`feat/proof-map`). `python -m scripts.proof_map`
is the one command; it reads `docs/truth/proof/map-inputs.json`.
- **What it does.**
  - It recomputes each world from the committed parts through the frozen merge's own
    `scripts.confirm.run.analyse_world`, with the seeds and signature the inputs name.
  - It refuses unless the recomputation equals the committed results in every computed field.
  - It renders with the standard library only: Markdown tables, hand-written SVG and a canonical
    JSON. Decimal formatting is fixed, sorting is fixed, LF and UTF-8 throughout, and there is no
    date or path in any output.
  - It writes `docs/truth/proof/map/` and a sums file of its outputs.
  - `--check` rebuilds the outputs and compares them byte for byte.
- **Why not matplotlib.** Its SVG bytes depend on its version and need salt and date settings. A
  dependency not added is a class of drift removed.
- **What the map covers.**
  - Every cell and every claim: C1, and C2 and C3 under Holm with each step's bounds.
  - The D-4(a) marks against both comparators.
  - The ablations (90%), the 27-point band and the clipped shares.
  - The per-item breakdown: the whole table as CSV, the largest deltas in the text.
  - The shock cells' differences in differences.
  - W primary and W-d1 beside it. A forest plot per world shows every interval against its
    margins.
  - Beside it, labelled as description: the dry run against the confirmatory run, and the
    deviations table. That table lists PREREG-1's (deviation 1) and the attempt's own, with "none"
    stated.
- **The words.** `docs/truth/proof/sentences.json` holds a sentence for every claim and every
  outcome it can have: holds or fails, which part fails, identical to the incumbent in every
  replicate, lower or higher cost, inside or outside the margin, and same or different on W-d1.
  They are chosen by the computed verdict alone.
  - A test enumerates every outcome and finds words for each.
  - A lint refuses "no effect", "proves", "significant" and claims without an interval.
  - "Not shown better by the margin" is the phrase for a failed superiority claim.
- **The proof page's text and figures** (`docs/truth/proof/PROOF.md`), session 9's source:
  - what was claimed, what was found and how to check it, each in a sentence first;
  - then the map;
  - then "check it yourself": the beacon round, the two verifiers, the freezes and their Bitcoin
    blocks, the attestations and the one command;
  - then the limits of the world.
- **The stand-in.** Generated now from A4's committed dry-run parts, committed, so git and GitHub
  time it. A CI job (`kernel.yml`'s light job or its own) runs `--check` on Linux.
- **A probe beyond the acceptance, not a gate.** The same `--check` on a free `macos-latest` runner
  (arm64). Byte-identity there would extend S6-M-37 from two operating systems to three and from
  one architecture to two, which session 8's browser claim needs. A difference is reported as a
  finding, not hidden.
- After the round, only `map-inputs.json` changes, to point at the attempt. Any other change is
  reported as a change.

*Accepted when* the stand-in map exists, `--check` is byte-identical on Linux CI and on this
laptop, every outcome has words, and the lint holds.

**A7. The attempt's plan and its record.**
- The plan (section 8), with times, enters this record and lands on `main` in the record's pull
  request before the round.
- A fresh-context reviewer attacks A2, A3 and the plan before the record is written.
- Then `python -m scripts.confirm.attempt` writes the record (`confirm/attempt-record`).
- Beside it: `docs/truth/proof/SHA256SUMS-BLIND`, listing the blind artifacts and the record, with
  its OpenTimestamps stamp, so the words for every outcome are anchored in Bitcoin before the round.
  It is not a freeze and has no checker in `docs/truth/sealed/`; any later change to a listed file
  shows against it.
- It is merged on the operator's yes by 2026-12-10, and is the last merge to `main` before the
  attempt.

*Stage A accepted when* both rehearsals pass on `main`'s code through the workflow; the run checker
passes on the dry run and fails on every plant; the second verifier agrees on past rounds and seeds;
the blind map reproduces on Linux CI; the plan is in the record; and the attempt record is on `main`.

#### B. The attempt (after 2026-12-11T00:05Z, the operator present)

Run section 8's sequence:
- the emission is known from the clock;
- the plan is confirmed in writing with the operator just before;
- the workflow is dispatched once in attempt mode;
- nothing it produces is read until every part and the merge are done;
- then the run checker runs, and one pull request holds the results of both worlds, the parts
  compressed (`.json.gz`, binary in `.gitattributes`), the archive and the attestation bundles.

*Accepted when* results exist for both worlds, every part's sha256 matches the committed parts, the
run checker passes in full, no execution read the signature outside the run, and the archive is
committed.

#### C. The round, verified twice

- Both verifiers (Go reference, then noble) verify the signature recorded in the results against
  PREREG-1's sealed key, and re-derive every replicate's seed and the bootstrap seed, matching every
  row of both worlds. They read the committed results only; no relay is asked.
- Only then is R_C asked of the relays, `api3.drand.sh` first (the runner never used it), then the
  other three. Their raw JSON and `/info` are committed beside the results, because relays can stop
  serving a chain (R2).

*Accepted when* both verifications and the seed check are recorded with each implementation's name,
version and source.

#### D. The map

- `map-inputs.json` is pointed at the attempt, and the one command runs.
- The map is committed, and `--check` is byte-identical on Linux CI and on this laptop.

#### E. The proof page's content

- `PROOF.md` is finalised from the blind words.
- A fresh-context reader is a proxy first, labelled as one.
- *Accepted when* one person who did not see the work reads it cold and, within a minute, says what
  was claimed, what was found and how to check it. The operator names that person; until then it is
  recorded as unverified.

### 7. Alternatives rejected

- **Freezing the confirmatory workflow:** its attempt path cannot run before the round (S6-D-20).
- **A shadow attempt on a past round with patched constants:** it tests the patches.
- **Dispatching attempt mode before the round as a dry fire:** it would spend a record by the
  freeze's rule and muddy the record. The plan job's refusals are tested as functions instead.
- **matplotlib for the figures:** see A6.
- **The map from the results files alone:** it would not be a function of the parts.
- **A GitHub release as the durable store:** it is still GitHub. Git history is the store, and
  Software Heritage holds a copy (S7-D-07).
- **Rust `drand-verify` as a verifier:** dormant since 2024 (R2).
- **One verifier only:** authority (Go reference) and zero-install for the visitor (noble) are
  different needs, and each verifier serves one (S7-D-04).

### 8. The attempt's plan, and the pre-mortem

**The sequence.** T = **2026-12-11T04:30Z (10:00 IST)**, the operator's choice (S7-D-05), four and a
half hours after emission.
- **By 2026-12-10, T minus a day.**
  - The attempt record is merged; nothing merges into `main` after it until the results.
  - Every stage A acceptance holds.
  - The first Software Heritage save is recorded.
- **T minus 60 minutes (03:30Z, 09:00 IST).**
  - I re-read this record and run the checks:
    - `gh auth status`, with the owner by per-command token;
    - githubstatus.com;
    - `main`'s head is the record's merge commit;
    - no run of the workflow is queued or running;
    - the clock is past 00:05Z.
  - The operator avoids drand pages that show the latest round until the results are in.
- **T minus 10 minutes (04:20Z, 09:50 IST).** I state the dispatch in writing ("`confirm.yml` on
  `main`, mode `attempt`, nonce `<n>`, once"); the operator says yes.
- **T (04:30Z, 10:00 IST).** `gh workflow run confirm.yml --ref main -f mode=attempt -f nonce=<n>`,
  with the owner's token; the run id is recorded at once.
- **What is watched.** Jobs' status and duration only. A failed job's log is read only to diagnose;
  it holds no result.
- **T plus about 20 to 40 minutes.** The run completes. The run checker runs, then the archive and
  the results' pull request.

**Abort and repair rules, decided now.**
- **Before the read.** The plan job or preflight refuses: no part starts and nothing reads R_C. It
  is not an attempt (PREREG-1: an attempt reads the signature); the reason is recorded and fixed. A
  changed workflow means a new run, so a new record is pushed, and the refused run is reported.
- **After the read.**
  - Never cancel.
  - A part failing before its upload is re-run within the run.
  - A failed merge is re-run on the same parts.
  - A defect needs a new record and a corrected run with the same seeds, reported as a deviation
    beside the first complete run, which stays primary.

**Pre-mortem: the attempt failed. Why, what prevents it, and what is done.**

| Failure | Prevention | If it happens anyway |
|---|---|---|
| A relay down or slow at the hour. Relays have been out for 5.5 hours (`api.drand.sh`, 2025-12) and 47 hours (Cloudflare, 2023) (R2) | Three relays from two operators, 30 s each; the preflight requires two of the three to verify the past round, minutes before | The part fails before writing: re-run failed jobs later. If no public relay serves R_C by 2026-12-12T00:00Z, PREREG-1 replaces it, and the runner's constant needs a deviation. If only `api3` serves it, wait, then a deviation |
| GitHub outage or hours of queue | Check githubstatus first; R_C does not expire | Wait. Failed or cancelled parts are re-run within the run; uploaded parts stand |
| A part fails | 200 D3 replicates a cell ran through the same steps | Before its upload: re-run. A reproducible crash is a defect: a corrected run as a deviation |
| The merge fails | The same merge job ran on the dry run | Re-run the merge job on the same parts. A workflow bug that a re-run cannot fix means a merge in a new run on the same parts, reported as a deviation |
| A workflow bug found after the read | Attempt and dry-run share every step (tested); the runner checks the arguments before the read | As the rows above; never edit the run |
| The image or a wheel changes | Wheels pinned by hash, Python 3.11.18, image recorded | The run checker reports any image change. The numbers are deterministic across hosts (S6-M-36) |
| R_C fetched early, by us or a tool | Plan job clock-only; the second verifier reads only published results; a grep test; the operator's browser rule | Recorded as found. The run is deterministic, so an early read cannot select a result; it is reported |
| Two dispatches | One concurrency group; the plan job refuses a nonce another run carried | The second run refuses before any read |
| Operator unavailable | The round does not expire | Move T |
| The active GitHub account changes | `gh auth status` at T minus 60, owner token per command | A dispatch without rights fails harmlessly |
| A log or artifact deleted before it is archived | Artifacts kept 90 days; the run checker runs within the hour | None expected; the attestations stay in Rekor |
| Sigstore down at the hour | Attest before upload makes the failure re-runnable | Re-run failed jobs when it recovers |
| A reader takes the null for "does nothing", or for a hidden failure | Blind words, every interval, the cold read | Correct the words only through a recorded change, never silently |

### 9. Outside actions for the operator's yes

**The operator's answers at this gate (asked in plan mode before approval, 2026-12-01).**
- **S7-D-01.** Session 7 takes over session 6's close: #117's merge, the record's close and its pull
  request, and the prompt's last line.
- **S7-D-02.** Pushes and pull-request commands run as the owner, by the owner's stored login per
  command (S6-D-19 renewed). Standing approval to merge this session's pull requests, #117 and
  session 6's record included, each once green on a head synced with `main`. The attempt record's
  merge and the attempt itself are asked separately.
- **S7-D-03.** Restore the operator's identity: the repository-local `user.*` override is removed
  (F-61). Freeze C's commits stay as they are.
- **S7-D-04.** The operator's words: "if not installed, you have and I give all the access to
  download, whatever you want to install, document this permanently, and need to achieve the
  highest wise frontier, WISDOM." Read as:
  - every download and install the work needs is granted;
  - each is documented permanently, in this record, in the repository's README for the tool and in
    the session memory;
  - the second verification uses two independent implementations, drand's Go reference and noble
    (A5).
- **S7-D-05.** The attempt's hour: **2026-12-11, 10:00 IST (04:30Z)**, with the operator present.
- **S7-D-06.** Standing approval to dispatch `rehearse` and `dry-run` on `main`, attestations
  included, and again after a repaired failure.
- **S7-D-07.** Software Heritage: both saves, the IDs recorded.
- **S7-D-08.** Session 6's temporary branches: archive tags pushed now, branches deleted at this
  session's close.

| # | Action | Ask |
|---|---|---|
| O1 | Merge #117 (freeze C) now: green, synced, CLEAN | granted (S7-D-02) |
| O2 | Push `docs/truth-session-6` with the landed close; open its pull request; merge on green | granted (S7-D-02) |
| O3 | Push this session's branches and open their pull requests. Before the round: `docs/freeze-c-proof`, `ci/confirm-workflow`, `feat/second-verifier`, `feat/run-check`, `docs/confirm-rehearsal`, `feat/proof-map`, `docs/truth-session-7`, `confirm/attempt-record`. After it: the results, the map, the proof page and the record's close | yes |
| O4 | Merge each once green on a head synced with `main` | granted (S7-D-02) |
| O5 | Dispatch `confirm.yml` on `main`: `rehearse` and `dry-run`, and again after a repaired failure | granted (S7-D-06) |
| O6 | Attestations in every mode (public Sigstore and Rekor entries) | granted for rehearsals (S7-D-06); the attempt's with O10 |
| O7 | OpenTimestamps: install the pinned client from PyPI into a fresh venv; upgrade freeze C's proof; stamp `SHA256SUMS-BLIND` (A7) and upgrade it later; ask only the four calendars; read two block explorers | yes |
| O8 | Downloads and installs (granted wholesale by the operator, S7-D-04; each one recorded with source, version, size and sha256): PyPI hashes for the lock; `@noble/curves` 2.3.0 and `@noble/hashes` 2.3.0 from npm; Go 1.27.4 from go.dev and drand v2.1.8's modules through proxy.golang.org; the rehearsal runs' and the frozen dry run's artifacts and logs; the attempt's (stage B) | granted |
| O9 | Merge the attempt record by 2026-12-10 | separate yes, at the time |
| O10 | The attempt at T = 2026-12-11T04:30Z (10:00 IST), with the operator present; the dispatch confirmed in writing just before | hour chosen (S7-D-05); confirm at T |
| O11 | A Software Heritage "Save code now" of the public repository, anonymous, twice: once the attempt record is on `main` (a third time witness of the blind words and the record), and once the results are; SWHIDs recorded | granted (S7-D-07) |
| O12 | Push `archive/<branch>-<sha>` tags for session 6's temporary branches (`compute/s6-measure`, `s6-tune`, `s6-runs`, `s6-confirm`, `s6-launch`) now; delete the branches at the close | granted (S7-D-08) |
| - | Not requested: Docker, Colab, Google Cloud, any account or payment; the ruleset that would run the seals from `main` (the operator's setting); #114; #89; the root-cause template | - |

### 10. Verification, end to end

- **Per pull request:** its tests, each shown failing on a plant; the four checkers with `-I`;
  `seals.yml` and the add-only gate; ruff, format, `mypy --strict`; `gate_surface`,
  `workflow_shape_truth` and `doc_truth`; CI green on a synced head.
- **Before the round:**
  - the rehearse run's report shows three verified relays;
  - the dry-run comparison holds;
  - the run checker passes on the dry run and fails on every plant;
  - `node --test` and `go test` pass, and Python, JavaScript and Go agree on the seeds, in CI and on
    this laptop;
  - `python -m scripts.proof_map --check` gives the same bytes in CI and on this laptop (macOS
    probed).
- **After it:**
  - the run checker passes on the attempt;
  - both verifiers pass on the results;
  - the map's `--check` passes in CI and on this laptop.
- **At the close:**
  - `main` re-measured (verdict, the four checkers, the bench, the suites) and preservation
    re-checked by S7-M-03's recipe;
  - the panel, the scorecard and the final account;
  - session 8's prompt saved locally (git-ignored) and given to the operator.

### 10b. Return to Section 0, at the gate: what the prompt failed to ask, and what this gate does

- **Whether the session before actually closed.** The prompt was written before its author's close,
  and two of its premises never happened: freeze C's merge, and the close itself. The gate's first
  steps are now taking that close over (S7-M-01).
- **Whether the attempt rule holds before the results land.** The runner's "used" check reads only
  results files, so a second dispatch of the same nonce would read the round again. The workflow's
  plan job closes this.
- **Whose name is on the commits (F-61).**
- **Whether the frozen evidence itself expires.** The dry run that freeze C cites loses its parts on
  2026-12-31, so it is archived in A4.
- **Whether a stranger can read GitHub's logs at all.** They cannot without signing in, so the
  committed archive is a stranger's only path.
- **Whether a pinned action is the action it names.** attest-build-provenance v4.2.2 runs attest
  v4.2.1, so A2 pins the action that runs.
- **Whether the words, not only the code, can be anchored in time.** They can: `SHA256SUMS-BLIND`,
  OpenTimestamps and Software Heritage.
- **Whether verification depends on the beacon's operators staying up.** drand once stopped serving
  a whole chain. So the signature is committed, verification needs only PREREG-1's key, and the
  beacon's own trust (its threshold group) is stated as a limit.

### 11. The panel at the gate

- **Domain Expert: passes, with a condition.** The run is the one the world was promised. The
  condition is that the map says plainly where SYNAPSE is identical to the incumbent: in S2 and S3,
  where no challenger is trusted, the difference is exactly 0. It must also say that the null on
  superiority is the expected answer (F-43, F-44), as prominent as C1. Everything runs on free
  runners and public logs.
- **Architect: passes.**
  - One workflow, whose three modes share every step.
  - One run checker.
  - A map that calls the frozen merge's own code instead of re-implementing it.
  - A second verifier apart from the runner.
  - No new frozen code, and no dependency added to the kernel.
- **Adversary: passes, with notes.** The workflow is unfrozen, but every job's command, digest and
  launch record is checked against its log and the frozen sums. The plan job closes the repeat that
  the runner leaves open, and the run checker ties the attempt's commit to the Bitcoin-anchored sums,
  which closes the "seals run from the pull request's tree" gap for this run. Below Python and
  GitHub itself stay out of reach. They are bounded by Rekor, the run's determinism and two
  independent verifiers.
- **Verifier: passes if** every new check is shown failing on its plant: the workflow's shape tests,
  the run checker's seven plants, the sentence coverage and lint, the verifier's corruptions, and the
  map's `--check`.
- **Operator at 3 a.m.: passes, with a condition.** Every failure in section 8 has a response
  written before the round, and every refusal names its cause. The condition is that the archive is
  committed within the hour.
- **Release Engineer: passes, with a condition.** Eight pull requests before the round, in order,
  each synced. The attempt record merges last, and nothing merges after it until the results.
- **Maintainer: passes.** One ADR (ADR-065: the workflow, the run checker, the archive, the verifier
  and the map), landed with the record before the round, and this record.
- **Performance Engineer: passes, with a note.** The dry run's 100 parts took 12 to 16 minutes on
  runners (S6-M-36, S6-M-45); the attempt is the same work. Merging both worlds took 13 s on this
  laptop.
- **Craftsman: passes, with a note.** Four new pieces, each traced to an invariant of section 4 of
  the prompt. matplotlib was declined. The workflow test replaces review by eye.
- **User, Store Manager, Stranger: not yet.** The proof page's content is this session's; the cold
  reader is its test.
- **The skeptic who expects to be lied to: passes if the record shows four things.**
  - The attempt record was on `main` before the round, witnessed by GitHub's merge time and by a
    Bitcoin stamp.
  - Exactly one run carried its nonce: the plan job enforces it, the run checker lists every run,
    and the runner is deterministic.
  - Nothing could peek at the seeds. They derive from a signature that did not exist before
    2026-12-11, through code anchored in Bitcoin.
  - Every outcome's words were committed and stamped before the round.

  Hence the addition to A7: before the attempt record, a sums file of the blind artifacts (the
  sentences, the generator, its inputs, the proof page's skeleton, the workflow and its lock, the
  run checker, the second verifier and the attempt record) is committed and stamped through
  OpenTimestamps.

### Research returned (R1, R2)

**R1, GitHub Actions (reported 2026-12-01 by one read-only subagent, 25 calls; every SHA is re-checked
with `gh api repos/<r>/commits/<tag>` before A2 uses it).**
- **Pins (tags point straight at commits):**
  - checkout v7.0.1 `3d3c42e5aac5ba805825da76410c181273ba90b1`;
  - setup-python v7.1.0 `6d4fd22b20465ccc0f7354476588e8df7c9ca0e0`;
  - upload-artifact v7.0.2 `cf430e030ddbb5b0abf93d22962f4752f3646cd9`;
  - download-artifact v8.0.2 `9000827ccba6bdab643e8b6fd33ac0654aef8333`;
  - attest v4.2.2 `1e69f48acb82d1966a394da916b4c1698aa569d6`.

  **attest-build-provenance v4.2.2 (`4d101475...`) runs attest v4.2.1**, and its README sends new
  users to `actions/attest`. A2 pins `actions/attest` itself. Its `subject-path` takes globs (up to
  1,024 subjects), and a literal path must match a file. An empty subject input falls back to the
  runner's artifact list, so A2 attests a literal, checked path. Its outputs include `bundle-path`.
  Permissions: `id-token: write` and `attestations: write`.
- **The runner:**
  - `ubuntu-26.04` is GA, and `ubuntu-latest` is 26.04 (rollout 2026-10-19 to 11-19).
  - Images roll weekly (newest `ubuntu26/20261129.15`), and no label pins a build, so each job's
    image version is read from its log.
  - CPython 3.11.18 is the newest 3.11, preinstalled on the 26.04 image and in setup-python's
    manifest for 26.04 x64.
- **Retention.** The 2026-10-01 changelog is confirmed: checks, runs, statuses, artifacts and logs
  are kept at most 90 days in a public repository, and deleted data is not restored. Attestations'
  own retention is undocumented. Public repositories sign through Sigstore's public-good instance,
  with an immutable public log.
- **Offline verification works.** `gh attestation download` and `gh attestation trusted-root`
  while online, then `gh attestation verify --bundle ... --custom-trusted-root ...`. Offline, `-R`
  matches names only, so the run checker also compares the certificate's repository ID. Local `gh`
  is v2.82.0 (2025-10-15), whose flags match today's manual.
- **Logs.**
  - A `run:` step's log prints `##[group]Run ...` and then the script after `${{ }}` substitution,
    so the command is checkable from the log.
  - It also prints the step's effective `env:`.
  - The log header names the image and its version.
  - Logs need a token even for a public repository, so a stranger without an account cannot read
    them: the archive matters.
- **Concurrency.** With `cancel-in-progress: false`, a third queued run cancels the pending second;
  the plan job's nonce rule is what stops a repeat.
- **Limits.** A matrix holds up to 256 jobs, a job runs up to 6 hours and a run up to 35 days.
  About 20 hosted jobs run at once on the free plan.

**R2, drand, verifiers and practice (reported 2026-12-01, one read-only subagent; it read only
`/info` endpoints and round 34,000,000; marked unchecked where its fetches failed).**
- **Quicknet.**
  - It is running. `api.drand.sh`, `api2.drand.sh`, `api3.drand.sh` and `drand.cloudflare.com`
    serve identical `/info` (the sealed key, period 3, genesis 1692803367; group hash
    `f477d5c8...5d3e`).
  - `api.drand.secureweb3.com:6875` is unreachable and is not on drand's current relay pages.
  - No sunset of quicknet has been announced.
  - Round 34,000,000 gives a fresh test vector, served identically by two relays, with fields in a
    different order.
- **Relays fail, and chains end.**
  - Outages: Cloudflare's relays were down about 47 hours (2023-11); `api.drand.sh` returned 502s
    for 5.5 hours (2025-12-17); error rates were raised on 2026-04-22.
  - The fastnet precedent: drand stopped serving every round of a chain (2024-10-21) and deleted
    its keys.
  - drand v2.0 had a key-recovery bug (fixed 2025-02-19, reported unexploited). The beacon's
    unpredictability rests on the League's threshold; this record states that as a limit.
  - Consequence: verification must never need a relay later. The signature is committed with the
    results and verified against PREREG-1's sealed key.
- **The verifiers.**
  - `@noble/curves`: MIT, maintained, latest 2.4.0. **2.3.0** (with `@noble/hashes` 2.3.0, measured
    on npm today) is the release Trail of Bits audited in full scope in August 2026, and Cure53
    audited its BLS and hash-to-curve at 1.6.0 (2024). drand's official JS client verifies on it.
  - The 2.x API is `shortSignatures.hash(msg, DST)` then `shortSignatures.verify`. The DST is passed
    explicitly, because drand-client's helper falls back to fastnet's DST.
  - Rust `drand-verify`: Apache-2.0, 0.6.2 (2023-12), **dormant since 2024-05**.
  - Go reference: `crypto.SchemeFromName("bls-unchained-g1-rfc9380")` then `VerifyBeacon`;
    drand/drand is Apache-2.0 or MIT, and drand/kyber is MPL-2.0.
- **Software Heritage "Save code now".**
  - No account is needed (inferred).
  - Ingestion usually takes minutes.
  - It keeps everything committed, history and dates included, but no CI logs or release files.
  - So commit everything first, then save before and after the draw and record the SWHIDs. This
    gives a third time witness, beside GitHub and Bitcoin.
- **Practice (citations).**
  - COMPare (Goldacre et al., Trials 20, 2019, doi:10.1186/s13063-019-3173-2): 58 trials
    misreported against their own registrations. The practice it supports: report every
    pre-specified outcome, and label any other outcome as not pre-specified.
  - Klein and Roodman (Annu. Rev. Nucl. Part. Sci. 55:141, 2005): blind analysis.
  - Willroth and Atherton (preprint doi:10.31234/osf.io/dwx69): structured deviation tables.
  - Scheel, Schijen and Lakens 2021: about 96% positive results in standard reports against 44% in
    registered reports (recalled).
  - The 1969 US draft lottery (Fienberg, Science 171, 1971): poorly mixed capsules.
  - Platforms that deleted records: Google Code, Bitbucket's Mercurial repositories (2020), whose
    rescue came from Software Heritage, and travis-ci.org (recalled).
