# docs/truth/log/session-08 - the running record of session 8 (the kernel in the browser, Play, and the contest's reveal)

Written so that a successor with none of this session's context can resume. Newest entries at the
bottom of each section. Labels as in [`../LOG.md`](../LOG.md) and session 7's record:

- **measured:** a command run in this session; the command is given;
- **read**;
- **checked:** an outside page opened by the main session that day;
- **snippet:** a search result only;
- **reported:** a subagent's or CodeRabbit's return, not re-checked;
- **recalled**, **inferred**, **hypothesis**, **unknown**.

Identifiers: S8-M-nn measurements, S8-D-nn decisions, F-nn findings (continuing from F-69). Two kinds of entry
carry their label by convention, as in session 7:

- a merge note ("#N merged as X at T: K checks passed") is **read** from GitHub's API at the merge;
- a count of CodeRabbit's findings is **reported**, and each "held" was checked against the code before anything
  changed.

## How to resume

**Session 8 is closed (2026-12-22).** Read "The final account" first, then F-138. The steps below held while it ran.

0. **Where the work is.** This file is on branch `docs/truth-session-8` (worktree
   `.claude/worktrees/s8-record`). The approved gate is at the bottom ("The gate"), and the operator's answers
   are S8-D-00. The close's gate is S8-D-12, and its work is in "The close: check the checks". Each stage has its own branch and worktree, named in "Stages" when it is cut.
1. **What to read.** Read "State" below, then your stage under "Stages". Before any change, re-check the
   preservation snapshot by S7-M-03's recipe:
   `find .kiro/settings -type f | LC_ALL=C sort | xargs sha256sum | sha256sum | cut -c1-16`, run in the main
   checkout. The last value is in "State".
2. **The attempt boundary.** Never read R_C's signature (round 34714612) for parity, Play, the budget or the
   contest rehearsal. Under PREREG-1 section 5, an execution that reads it is an attempt. The one sanctioned
   exception is recomputing the map from the attempt's committed parts (stretch G). Re-running replicates on
   R_C-derived seeds needs the operator's yes, announced on `main` first.
3. **What must not change.** No sealed file, no file of freeze W or freeze C (or a new file in their closed
   trees), and no file `docs/truth/proof/SHA256SUMS-BLIND` lists. That list includes
   `scripts/beacon/confirm_core.mjs`, `scripts/proof_map/**` and `docs/truth/log/session-07.md`. Before each
   PR, the four sealed checkers run with `-I`, and so does `scripts.audit.sealed_add_only`.
4. **Subagents:** at most two at a time, each with a call cap, this file written first. **Waits:** one background
   timer; never poll PR CI.
5. **Identity:** before each commit, `git config --show-origin user.name` must name the global file, not
   `.git/config` (F-61).
6. **Pushes and `gh` calls** run as the owner, by the owner's stored login, per command (the prompt, Section 6;
   S7-D-02's practice). Never print the token, and never switch the CLI's account.
7. **Never commit** a session prompt, `.kiro/settings/` or `.gl_scratch/`.

## State

- **2026-12-12, 06:51Z. The gate is approved through plan mode (S8-D-00).**
  - The approval accepts every recommendation of the gate's ten decisions.
  - `origin/main` is `2bae2aa` (#161).
  - The record branch `docs/truth-session-8` is cut from it, in worktree `.claude/worktrees/s8-record`.
  - Preservation: `15f381d03b8eebcc`.
  - Next: P1, the exactness guard over the import closure; then P2, the browser engine, parity and provenance.
- **2026-12-12, 09:44Z. P1 is in review; P2's spike answered its riskiest questions.**
  - P1, the exactness guard over the browser's import closure, is #162 (CI running).
  - **In a real browser, in all three engines, the seven bench digests equal native's** (S8-M-12). Pyodide ran
    under the strict CSP without `'unsafe-eval'`.
  - **F-73:** F-49's recorded cause was wrong. Freeze W's `assert_frozen` refuses a clean kernel on every
    CPython from 3.12, natively too, because its `_same` compares a set's snapshot by identity. Decision 2's
    approved fallback applies: a new check beside the frozen one, with no deviation.
  - This session was restarted once (about 09:30Z), and its background tasks were lost with it, the spike's
    server among them. Nothing committed was lost.
  - Next: P2's production code in `.claude/worktrees/s8-web` (branch `feat/browser-kernel`).
- **2026-12-12, 15:10Z. Every stage from A to F is built and passes in three engines; none is merged yet.**
  - #162 (the guard, P1) is in its fifth review round, with every finding so far fixed (S8-M-25).
  - Built, each on its own branch and worktree:
    - P2, the engine, parity and provenance: `feat/browser-kernel` (`s8-web`);
    - P3, the budget: `feat/browser-budget` (`s8-budget`), stacked on P2;
    - P4, the contest program: `feat/contest-runner` (`s8-contest`), off `main`;
    - P6, Play: `feat/play` (`s8-play`), stacked on P3 with P4 merged in;
    - P5, the contest check: `feat/contest-check` (`s8-check`), stacked on Play.
  - **The budget is met:** at most 0.23 s per simulated day in any engine, against 3 s (S8-M-17).
  - **The contest rehearsal is met:** all 120 days equal the native reference, in three engines (S8-M-21).
  - **Play's privacy is measured:** zero requests in a game, and every plant was counted (S8-M-20).
  - Open:
    - the vendor plant (F-77);
    - the phone (pause 4);
    - landing the PRs in order: #162, then P2 with P3 (S8-D-02), then P4, Play and the contest check;
    - P7 and P8.
- **2026-12-14, 14:58Z. #162 is merged; #163 and #164 are open; P7's review is answered or scheduled.**
  - #162 merged as `729ea6b`.
  - #163 (the engine, parity, provenance and budget) carries the fixes for CodeRabbit's ten findings and
    the review's findings in its scope (`15ea416`, `43a6a90`).
  - #164 (the contest program) is in CI.
  - Play's and the contest page's branches carry the rest of the review's findings, and each opens its pull
    request after #163 merges.
  - Open: the phone (pause 4); G (scoped: S8-M-30, to come); the close (P8).
- **2026-12-18, 05:46Z. Resumed after four quiet days; the continuation plan is approved (S8-D-04 to S8-D-08).**
  - Nothing had moved since 2026-12-14, 15:12Z (S8-M-31). `origin/main` is still `729ea6b`. #163 and #164 are
    open, green and mergeable. Play and the contest check exist on this laptop only.
  - Two gaps were found and verified today. The contest program never computes its one sealed statistic (F-79).
    Its native command derives the seed from a round it never verifies (F-80).
  - G is the size parity already runs (S8-M-30). The map's figures are text, so all eight map files can be
    compared byte for byte (F-81).
  - The operator skipped the phone (S8-D-04).
  - Next, in order: land #163; finish #164 with the statistic and the round check, and land it; land Play; finish
    and land the contest check; then G (S8-D-07); then the close.

- **2026-12-18, 06:13Z. #164 carries the statistic and the round check; a torch release turned six checks red on
  every pull request, and #165 caps it.**
  - #164's head is `713f6ed`. It adds the sealed statistic (F-79, S8-D-05), the verified round and the isolated
    launcher (F-80, S8-D-06), and one test per output the sealed texts name (E-TP-43). 68 tests pass on the laptop
    (S8-M-33).
  - torch 2.16.0, released 2026-12-17, broke six checks on every pull request (F-82). #165 caps torch below 2.16
    (S8-D-09). #163 and #164 merge after it, each synced with `main`.
  - `main`'s nightly real-stack job has failed since 2026-12-14, because `ubuntu-latest` became Ubuntu 26.04
    (F-83). It does not run on pull requests.
  - Next: #165, then #163, then #164. The research for the record and session 9 runs alongside (Q6).

- **2026-12-18, 14:23Z. #164 is synced with `main` and its last two findings are fixed; G passes in three engines.**
  - #163 merged at 07:12Z (S8-M-37).
  - #164 has `main` merged in, as `65f9913`, and CodeRabbit's last two findings are fixed in `e8b64b6`. Its CI is
    running (S8-M-39).
  - G's first three-engine run refused in every engine. `SHA256SUMS-BLIND` lists a file that changes by design
    after the round (F-86). It is fixed without weakening any check (S8-D-10). Since then, 15 of 15 browser tests
    pass in Chromium, Firefox and WebKit (S8-M-38).
  - Play is synced with #164 as `1f8c0c7`. Its three-engine suite is running.
  - Next:
    - #164 merges once green;
    - Play, the contest check and G land in that order, each synced with `main`;
    - then the close.

- **2026-12-18, 15:35Z. #164 is merged; Play's review is answered; G's branch found and fixed F-88.**
  - #164 merged at 14:42:38Z as `6012d7b` (S8-M-40).
  - **Play (#166).** CodeRabbit's three findings held, and each was fixed after a test that failed first. Its
    second review asked for canonical JSON in the tests and a lowercase title, and both are done (S8-M-44). Its
    head is `e14c6b1`, and its CI is running.
  - The contest check and G each have Play merged in, as `cf5d4c3` and `42eb65e`.
  - **F-88.** Play's advice copies the incumbent, and Python then caches `__slotnames__` on its class. So the
    run-time check refused a clean kernel when it ran again after Play in the same process. It is fixed on G's
    branch (`ff61791`), and E-TP-45 records the trap.
  - Next: Play merges once green; then the contest check, G and the close.

- **2026-12-20, about 06:55Z. Play is merged; the contest check is in its last review; G, the follow-up and F-108
  wait behind it, each passing locally.**
  - #166 (Play) merged at 05:29:31Z on 2026-12-19, as `2648c8d`, the head of `main` since.
  - **#167, the contest check,** is at `1f0a677`. CodeRabbit is reviewing that head, and its CI is running.
  - **The findings since the last State entry,** F-89 to F-117, are in the section "Landing, continued (2026-12-18
    evening to 2026-12-20)". Each is fixed red first, or recorded as open with its reason.
  - **G, the map in the browser** (`feat/proof-in-browser`, local), is at `2da3fab`, with #167's head merged in. Its
    native checks pass at `c2e4d12` (207 passed, 2 skipped), and its guard, lint and `doc_truth` on the merge.
  - **The follow-up** (`fix/play-survives-its-worker`, local, F-96, F-97, F-111, F-113, F-115) is at `a1ac301`. Its
    whole browser suite is running in three engines.
  - **F-108** (`fix/vendor-from-the-lock`, local) is fixed red first: `d488d66` red, `d02579a` and `3f20324` green
    in Chromium (S8-M-73). Its native suite is running.
  - Next: #167 merges once its review and CI are clean; then G and F-108 open, each synced with `main`; then the
    follow-up; then the close.

- **2026-12-20, about 10:50Z. The contest check is merged; G is in review; F-108 and the follow-up are green
  locally.**
  - #167 merged at 10:27:16Z as `170c423`. Its last review found F-118, removed at run time in the follow-up.
  - G is #168, at `3219d06`, with its CI running.
  - F-108's branch is synced with `main` (`9823d3c`), and its whole browser suite is running in three engines.
  - The follow-up holds `main`, G's head and F-118's fix (`3dd77f9`). It opens once G has merged, and its whole
    suite runs once more on its final head.
  - Next: G merges once green and reviewed; F-108 opens beside it; then the follow-up; then the close.

- **2026-12-20, about 16:40Z. The close began (S8-D-12).**
  - The close's gate, "Check the checks", is approved through plan mode, with the operator's four answers.
  - `origin/main` is `0f3ad05` (#168). #170 is pushed at `ecd669c`; #169 and the follow-up wait behind it.
  - Preservation: `15f381d03b8eebcc`.
  - Next: land #170, #169 and the follow-up; run the census of causes 9 and 8; then write the record, the account
    and session 9's prompt.

- **2026-12-21, about 11:00Z. #170 is merged; CodeRabbit's trial has ended; the census found five more
  weaknesses, each fixed red first on its own branch.**
  - #170 merged at 10:13:51Z as `04f92bd`. It holds F-120, F-123, F-125, F-127, F-128, F-130, F-131, F-133 and
    F-135.
  - The operator ended CodeRabbit (S8-D-13), and #171 is closed.
  - The findings since the last State entry, F-126 to F-136, are in "The close: check the checks".
  - **#173** (F-126 and F-136, the seal checks) needs one more commit: its CI failed on a shallow clone
    (S8-M-105). The owner must then allow `pull_request_target` for `seals-base.yml`.
  - **#172** (F-132) stays open (S8-D-15).
  - **F-134** (`fix/check-where-visitors-read`) is local, merged with `main`.
  - **#169** is merged with `main` as `1186298`. Its native checks passed, and its browser run is going.
  - This record's privacy guard has no exception (S8-D-14).
  - Next: #173, #169, F-134 and the follow-up land in turn; then the final account, the record's pull request and
    session 9's prompt.

- **2026-12-22, about 06:30Z. The operator ended the close's loop and turned the work to the product (S8-D-16).**
  - Merged today: #169 at 05:30:37Z as `25688ce`, #173 at 06:02:58Z as `74c66e2`, and #174 at 06:09:50Z as
    `efe8b89`. #175 (Play's worker) and #176 (the workflow triggers) land next, in that order, and then this record
    (S8-D-17). `git log --first-parent main` gives each merge's id and time.
  - No further search for weaknesses in checks runs in this session. What was cut is listed in "The final account".
  - **F-138** came from asking what a win would need. It is exploratory, it reopens nothing that is sealed, and it is
    where the next session starts.
  - The owner's step: allow `pull_request_target` for `seals-base.yml` (Settings, Actions, Policies). Until then the
    second seal check does not run, and nothing on a pull request says so (S8-M-98).
  - Preservation: `15f381d03b8eebcc`.

## Decisions of this session

- **S8-D-00 (2026-12-12, 06:51Z). The gate, approved through plan mode.**
  - **The operator's action:** they approved the plan as written (the tool reported "User has approved your
    plan"). The gate says "approving this plan accepts each recommendation; to change one, name it", and none
    was named. So the answers are the recommendations, in plain words:
    1. **NumPy:** the browser runs Pyodide's own NumPy 2.4.6, through new browser entry points that record the
       version and pass the frozen stream check. Parity is measured, not assumed. A browser build of 2.4.4 is a
       stretch.
    2. **F-49:**
       - the page checks every file before computing, by git blob id and SHA-256 and against the sealed sums;
       - the frozen `assert_frozen` then runs unchanged, once the attribute Python 3.14 fills late has been
         filled first;
       - if a planted in-memory change then escapes, a separate new check sits beside it instead;
       - no deviation.
    3. **Where:** a new static folder `web/` with no build step and its own CI. Its Python tools go in
       `scripts/web/`, its Python entry points in `synapse_web/`. Not `frontend/`.
    4. **Privacy:** nothing leaves the device (D-15). The advice draw is shown to the player and kept in their
       browser. An optional "save my game" button writes a file to the player's own disk. Sharing stays a later
       decision.
    5. **Pyodide:** 314.0.8, self-hosted, each file pinned by SHA-256. SRI is used where browsers allow it, and
       the worker refuses any file not in the lock.
    6. **Browser CI:** a workflow of this session's own, pinned to `ubuntu-24.04` with the reason in a comment.
       #132 stays the operator's.
    7. **The relay:** this session fetches nothing (the rehearsal embeds round 34052212). The launch page's
       optional fetch button is the operator's yes in session 12.
    8. **Stretch G:** in, after A to F.
    9. **The contest program:** built now, in `synapse_contest/`, outside every frozen tree, and proven equal to
       the frozen engine. Its unsealed choices are recorded now and fixed at session 12's commit.
    10. **Play:** about six featured products, ordered at each cut-off. The rest follow the rule. One day by
        default, a week optional.
  - **Later ask (pause 4):** how the page reaches a phone for the timing: a local network address with a temporary
    firewall rule, a public preview deploy, or skip ("unknown").

- **S8-D-01 (2026-12-12). The contest program's open choices, recorded now (decision 9).** PREREG-1 section 9
  leaves the contest's implementation unsealed. These choices are fixed when the contest's commit is
  published (session 12, CONTEST-PROTOCOL.md section 2), and any change before then is recorded here first.
  Each is stated in `synapse_contest/world.py` and `run.py`:
  1. **The horizon:** the world's own 6-day warm-up precedes day 0, unpriced and unrevealed; days 0 to 119 are
     revealed.
  2. **Demand:** the frozen construction, extended to any horizon. Every draw is keyed by its hour and item, so
     the first 13 days equal a 13-day cell N replicate at the same seed.
  3. **Shock counts:** per type, Poisson with mean 120/14, by the kernel's exact sampler, from a purpose no
     frozen stream uses.
  4. **Onsets:** each uniform over the 120 revealed days. A shock may run past day 119, and the run simply
     ends.
  5. **Parameters:** as S1 to S3, each shock with draws of its own (slot = the shock's number).
  6. **Overlaps:** surges add, each from the frozen surge streams at index = its number (surge 0 is the
     frozen construction). An order lands at the latest of the times every active shock implies, each by the
     frozen rule.
  7. **The stores:** `rule` is the contest incumbent freeze W selected (I2-P), and `synapse` is freeze C's
     composition with W's parameters.
  8. **A day's record:** its number; the shocks active at any hour of it; and per store, the day's totals of
     units demanded, sold, lost, wasted and received, doubled unit-hours held, and its cost. The cost is the
     sealed objective's money for that store-day, without the division by 7, summed over items with
     `math.fsum` in item order.
  9. **The statistic** (added 2026-12-18 by S8-D-05, before any contest data exists). PREREG-1 section 8
     seals its kind: "the mean daily paired cost difference with a 95% moving-block bootstrap interval, block
     7 days, 10,000 resamples", its generator seeded as in section 7 from
     `"synapse/prereg-1/contest-bootstrap/" || sig` with the launch round's signature. What the text leaves
     open is fixed here:
     - a day's difference is SYNAPSE's day cost minus the rule's (section 7's sign), for days 0 to 119;
     - the estimate is their sequential mean, by the frozen `analysis.seq_mean`;
     - a resample joins 18 runs of 7 consecutive days and cuts the result to 120 days; each run's first day is
       uniform on days 0 to 113 (moving blocks, Kunsch 1989, recalled);
     - the first days come from the frozen `analysis.index_stream` at seed `analysis.bootstrap_seed(sig, label)`:
       one 10,000 by 114 matrix, of which each row's first 18 entries are that resample's first days;
     - each resample's mean comes from the frozen `analysis.resample_means`;
     - the interval is the percentile interval: the resample means' quantiles at 0.025 and 0.975 by numpy's
       `linear` rule, as the frozen `endpoint` takes its quantile;
     - when every difference is equal, both ends are that value (section 7's convention).
- **S8-D-02 (2026-12-12). The budget (P3) lands with the engine (P2), in one pull request.** The budget is
  small and only times P2's engine. One review instead of two saves a full CI and review cycle, and the
  pull request says so. P4, Play and the contest page stay one pull request each.
- **S8-D-03 (2026-12-12). WebKit's missing import-map integrity is recorded, not worked around (F-76).**
  Working around it would need `blob:` in `script-src` for every visitor, to cover a gap that only a hostile
  host can use, and that host could change the page anyway (F-72). The test pins each engine's measured
  behaviour, so it fails if WebKit ever begins to enforce the integrity.
- **S8-D-04 (2026-12-18). The phone is skipped, by the operator's choice.** Asked how the page should reach a
  phone for the timing (pause 4), the operator answered "Skip the phone". The phone's time per day is recorded
  "unknown, by the operator's choice". Acceptance item 3 is met on the laptop and unmet on a phone, for that
  reason. Session 9, which owns the phone mode (PLAN 9.1), measures it.
- **S8-D-05 (2026-12-18). F-79: the statistic is built now, in #164, through frozen code only.** Its choices
  are S8-D-01 item 9, recorded before any contest data exists. Two reasons for a percentile interval rather
  than section 7's BCa:
  - BCa's acceleration comes from a jackknife that leaves out one value at a time, which assumes independent
    values. Days are not independent, which is why the sealed text names a block bootstrap;
  - the percentile interval is the moving-block bootstrap's usual interval.

  A digest of the contest's resample indices is pinned, checked natively and in the browser. **What would prove
  this wrong:** a reading of section 8 the operator prefers, such as circular blocks or BCa. Any such change is
  recorded in S8-D-01 before session 12's commit.
- **S8-D-06 (2026-12-18). F-80: the native contest command verifies the round before using it.** It verifies
  the round with `synapse_beacon.verify` before deriving the seed. It runs through a new launcher,
  `python -I synapse_contest/launch.py ...`, which puts the repository root on `sys.path` itself. This answers
  CodeRabbit's `run.py:3` finding with a smaller form of `scripts/confirm/launch.py`'s pattern.
- **S8-D-07 (2026-12-18). Stretch G: the whole map, byte for byte, in the visitor's browser.**
  - **The mirror.** A new `synapse_web/proofmap.py` mirrors `scripts/proof_map/__main__.build()` and
    `recompute.recompute()` line for line. It calls the frozen and blind-listed code unchanged.
  - **Its two substitutions,** each named on the page:
    - NumPy's version is recorded instead of refused (decision 1: parity is measured, not assumed);
    - round 34714612's signature is verified by the blind-listed `scripts/beacon/confirm_core.mjs` (noble), in
      place of `py_ecc`.
  - **What the browser cannot import.** Modules Pyodide lacks, and that the map never calls, get stand-ins that
    raise if called.
  - **The proof of the mirror.** A native test shows the mirror's eight files equal
    `python -m scripts.proof_map`'s own build on NumPy 2.4.4.
  - **The attempt boundary.** G reads only the committed signature and re-runs no replicate: it is PROOF.md's
    own check, the one exception the boundary names.
  - It is the first thing cut if time runs short.
- **S8-D-08 (2026-12-18). No browser build of NumPy 2.4.4 in this session.** Parity is measured with Pyodide's
  2.4.6 in three engines and in Linux CI (S8-M-31). A 2.4.4 build would need Linux, `pyodide-build` and a proof
  that the build is reproducible. It is recorded as an unknown, with that work as what would settle it.
- **S8-D-09 (2026-12-18). The torch cap lands in this session, as its own pull request (#165).**
  - Six checks fail on every pull request (F-82), so no pull request of this session can merge green until torch
    is capped.
  - The cap changes no sealed, frozen or blind-listed file. It restores the environment of the last green run,
    torch 2.15.0 with pyro-ppl 1.9.2.
  - It is the smallest repair: an upper bound, the form CLAUDE.md's dependency rule already asks for. Lifting it
    waits for a pyro-ppl release that no longer calls `torch.jit.script`.
  - **Would prove it wrong:** #165's own CI failing a check that passes without the cap.

- **S8-D-10 (2026-12-18). The blind list's two designed changes are shown, not refused. Every other file it lists
  is still refused (F-86).**
  - **Which files.** The engine's check 4 (`web/engine/provenance.mjs`) treats as changing by design exactly the
    two files that the list's own writer names: `map-inputs.json` and `session-07.md`.
  - **What the page does with them.** A loaded one that differs from its line is shown on the page with both
    digests, as `changed_by_design`; it is not refused. Any other listed file that differs is refused, as before.
    The freezes (W, C and deviation 1) have no exception.
  - **What the changed inputs are bound to.** They are bound to something sealed before the round.
    `synapse_web.proofmap.head` requires that the inputs' nonce name an attempt record listed in
    `SHA256SUMS-BLIND`, which check 4 then holds to its line, and that the record name this round and freeze C's
    sums digest. The page shows that record: `docs/truth/confirm/attempts/8d6ae8ff07eee40ccbfe75eddd348ce4.json`,
    created 2026-12-08T11:22:04Z.
  - **Rejected alternatives.**
    - Dropping `SHA256SUMS-BLIND` from the page's checks. That would stop checking the verifier
      `confirm_core.mjs`, `sentences.json` and `PROOF.template.md` against their stamped lines.
    - Loading the inputs at their sealed version. That rebuilds the dry run's map, not the attempt's.
    - Changing the list. That is forbidden.
  - **Would prove it wrong:** a reading of the list's description under which a third listed file may change. Or
    inputs that name results other than the sealed attempt's while the page still passes.

- **S8-D-11 (2026-12-20). Each engine call's patience is ten times its longest healthy silence, and at least 20 s
  (F-113).**
  - **The rule.** A call's patience is the longer of 20 s and ten times its longest healthy silence on this laptop,
    in the slowest of Chromium 160, Firefox 162 and WebKit 27.2, rounded up. It was fixed before the measurement
    (S8-M-71).
  - **Why ten is reasoned, not measured.** The slowest device that matters, a phone, was not measured (S8-D-04).
    CI's WebKit and a phone are plausibly 2 to 8 times slower than the laptop.
  - **Rejected alternatives.**
    - One patience for every call. At 20 s, healthy parity and contest runs told the visitor they were still
      waiting (F-113).
    - No patience at all. A stalled engine then waits in silence (F-111).
    - Progress posted from inside each long computation. It is the better design, and goes to session 9: it needs a
      progress callback through four Python modules and their tests, and session 9 owns the phone.
  - **Would prove it wrong:** a device whose healthy silence in some call exceeds a tenth of that call's patience.
    Session 9 measures the phone.

- **S8-D-12 (2026-12-20). The close's gate, "Check the checks", is approved, with the operator's four answers.**
  - **What the close does.**
    - It lands the three finished fixes one at a time: #170, #169 and the follow-up.
    - It searches the whole project for the rest of causes 9 and 8, and fixes each instance red first on a branch
      of its own.
    - Then it writes this record, the final account and session 9's prompt.
  - **The operator's answers:**
    1. If a local plant, never pushed, shows that a pull request can switch the seal checks off, add a check that
       runs `main`'s own rules on it. The plant did (F-126).
    2. F-93: the general trigger gate.
    3. The close may run until 2026-12-23, and session 9 starts by 2026-12-24.
    4. Session 5's two lines with a local path are replaced with neutral words in the record's pull request, "so
       the new guard then has no exceptions" (S8-D-14).
  - **Accepted with the gate, for later, and carried in session 9's prompt:**
    - F-96's edge, option (B): session storage, built in session 9.
    - F-100: a WebKit canary, and "run the site from your own clone" on the front page.
    - Cause 6: a lock-file session after session 9.
    - #114: suggest closing it (superseded by #132, inferred from their diffs).
    - #132: revisited after session 9.
    - Session 9's public steps: the deploy to Cloudflare Pages at its gate; a phone at hand; session 12's fetch;
      three cold readers, chosen and invited now.
  - **The cut order, if time ran short:** B5 first, then B4, then B6, then B3's guards (keeping the census tables),
    then the census itself. The landings and every step of the close are never cut.
  - **Would prove it wrong:** a landing, the record or session 9's prompt left undone by 2026-12-23.

- **S8-D-13 (2026-12-21). CodeRabbit's trial has ended. Each pull request merges on its own evidence.**
  - **The operator, about 07:00Z:** "The CodeRabbit trial has ended ... No CodeRabbit here after."
  - **The merge rule from then on.**
    - CI is green on a head that holds `main`. A red in a job the pull request does not change is allowed only if it
      is shown to fail the same way on `main`, or on other pull requests.
    - The native checks pass, each step read by its own exit code.
    - Each fix is red first. A new guard has a planted failure, and a negative control that removes it.
    - The diff gets a review pass of its own before the merge.
  - **#171** (the review guidance) was closed unmerged; its branch is kept. Its privacy check's mechanical form is
    S8-D-14's guard.
  - **Would prove it wrong:** a weakness in a merged pull request, found later, that its own review pass should have
    found.

- **S8-D-14 (2026-12-21). The privacy guard has no exception: every home path and the other account's name are
  replaced, beyond the lines the gate named.**
  - **Why.** The operator's answer 4 asked for neutral words "so the new guard then has no exceptions". Its premise,
    two lines, was wrong (S8-M-106): `main` held 50 more home paths in three design documents, and CLAUDE.md named
    a second account. A guard with a list of exceptions would keep those names public, so every one is replaced in
    the record's pull request.
  - **Kept:** the confirmatory run's signed evidence. Its certificates name the repository's owner, and it never
    changes. The guard reads the owner's handle from `origin`, so it publishes no name.
  - **Limits.**
    - Git's history still holds every replaced string.
    - A name the guard cannot list without publishing it, such as another account or an e-mail address, is caught
      only by the rule to grep every diff and description before a push.
  - **Would prove it wrong:** a replaced line whose meaning changed (measured: each differs from the old one only by
    the name), or a home path in a form the guard's pattern does not read.

- **S8-D-15 (2026-12-21). #172 (F-132) stays open until `frontend.yml` can run.**
  - **Why.** The visual gate fails at its Playwright step, as it does on `main` (E-TP-33). So the steps #172 changes
    after the checkout, among them the push of baselines, cannot be shown working before a merge.
  - This is not the merge rule's exception: the red is in the job the pull request changes.
  - **Would prove it wrong:** a fork's or a late push's run reported on the wrong commit before #172 merges. Its
    exposure is small: the gate fails before it tests anything, and a fork's token cannot push.
  - **What lifts it:** #132, or another fix that makes `frontend.yml` green. Session 9's prompt carries it.

- **S8-D-16 (2026-12-22). The close ends here. The next session starts from the person who orders, not from the
  checks.**
  - **The operator:** "We got trapped in CodeRabbit's code review. Which went on forever. ... We have to take a new
    approach. ... Product win is the moat here, not perfecting the proof of the loss."
  - **The measurement agrees** (S8-M-114). Of the 21 pull requests merged between the one-time test and #169, one gives a
    visitor something to use. Of the lines added since that test, 6% are that.
  - **What follows.**
    - The finished fixes land, each read once.
    - Cut: an inventory of every boundary's planted fault (B4), why the browser is 1.9 times faster (B5), and any
      further census.
    - The sealed result stays exactly as published. No superiority was shown, and nothing in this session changes that.
  - **Would prove it wrong:** a fault that reaches a visitor, and that B4's inventory would have found.

- **S8-D-17 (2026-12-22). The last pull requests land as a stack.**
  - Each head is a merge that holds `main` and the pull requests before it, so CI tests the tree that will land.
  - Before each merge, that is checked: `git merge-tree --write-tree origin/main origin/<branch>` must print the
    branch's own tree, `git rev-parse origin/<branch>^{tree}`. Then no run needs repeating.
  - **Would prove it wrong:** a merge on `main` whose tree no run tested.

## Stages

### P0. The re-measure and the opening (2026-12-12, 06:17 to 06:51Z)

- **S8-M-01 Where the folder stood (measured, 06:17:49Z).**
  - `git rev-parse HEAD` in the main checkout gave `f78914c`.
  - `git rev-parse origin/main` and `git ls-remote origin refs/heads/main` both gave `2bae2aa` (#161, merged
    2026-12-12T05:24:33Z).
  - `git rev-list --count f78914c..2bae2aa` gave 283: the folder's CLAUDE.md was stale, so the rules were read
    from `origin/main`'s (E-TP-01 to E-TP-33).
  - `git status --short`: only `?? .kiro/settings/`.
- **S8-M-02 Preservation (measured, 06:17Z and again 06:51Z).** By S7-M-03's recipe: `15f381d03b8eebcc`,
  unchanged since session 7.
- **S8-M-03 The pull requests (measured, `gh pr view 132` and `gh pr list --state open`).**
  - #132 is OPEN, last updated 2026-12-03T04:23:22Z.
  - Also open: #126, #123, #122 (ADR-066 drafts), #114 and #89. None is this session's, and none is merged
    without the operator (pause 7).
- **S8-M-04 The verdict on `main` (measured, 06:20 to 06:22Z).**
  - **How it ran:** `git -c core.autocrlf=false archive 2bae2aa | tar -x` into the session scratchpad, then from
    that folder, with `PYTHONDONTWRITEBYTECODE=1` and the laptop's `.venv` (CPython 3.11.15, NumPy 2.4.4):
    `python -m scripts.verdict`.
  - **The result:** "VERDICT: PASS (exit 0) in 33.2 s on 12 logical CPUs, Windows, Python 3.11.15":
    - the orchestrator shard: 338 passed, 8 skipped;
    - sentinel+core: 336 passed, 18 skipped;
    - the E5 miniature: consensus 3.9073, tuned 2.5119, worse in 12 of 12;
    - the kernel Sentinel equals the consensus on 12 of 12;
    - both pins unchanged;
    - `orchestrator/tests/test_internal_only_routes.py` was left out (no `python-jose`, E-TP-03).
  - **Why the export is sound:** the `.venv` imports `synapse_common` from the main checkout's
    `packages/synapse_common`, an editable install. `git diff --stat f78914c 2bae2aa -- packages/synapse_common`
    is empty, so those are the same bytes as `main`'s.
- **S8-M-05 The bench on `main` (measured, the same export).** `python -m scripts.kernel.bench --json-out ...`
  gave all seven digests equal to S7-M-44's:
  - scenario `92c52f4ef9a0dd09`;
  - I1 `b222aeca8d9fddd5` (batch 1), `8408c832097e4fa1` (32), `edc844739e5d5789` (128);
  - I2 `7aa87417303e8111`, `b496815faa973cf8`, `da366049425c3802`.

  Times: a scenario 0.076 s; a simulated day of I1 0.00263 s and of I2 0.00287 s; 300 items; a 13-day horizon.
- **S8-M-06 The kernel's tree id (measured, `git rev-parse <commit>:synapse_kernel`).**
  - `synapse_kernel/` is tree `d90187290701bb5b06cf4f920d7604dea938c3f0` at three commits:
    - `3c2756c`, the record's merge, on which the confirmatory run ran;
    - `cc5eef7`, the results' merge;
    - `2bae2aa`.
  - `docs/truth/composition/` is `fc523b9a1956f421dda692ddf6acb688fa794a93`, and `docs/truth/challengers/` is
    `d40b34d8223bac50839d0655a8b809dd7b13a302`, at all three.
  - **Checked 2026-12-12:** Software Heritage's API
    (`archive.softwareheritage.org/api/1/directory/d90187290701bb5b06cf4f920d7604dea938c3f0/`) answers HTTP 200,
    with 13 entries. So the browser can show the kernel it ran as `swh:1:dir:d90187290701bb5b06cf4f920d7604dea938c3f0`,
    the confirmatory run's own kernel, which anyone can look up outside the page.
  - New browser code therefore lives outside `synapse_kernel/`, so this id stays the confirmatory run's.
- **S8-M-07 The machine (measured, CIM queries and tool versions).**
  - Lenovo 83GS, Intel Core i5-12450HX (8 cores, 12 logical, base 2.4 GHz), 15.7 GB RAM, Windows 11 Home
    Single Language. On mains, battery at 100%.
  - Node 24.11.0, npm 11.6.1, pnpm 10.20.0.
  - Playwright's browsers in `%LOCALAPPDATA%\ms-playwright`: Chromium 1248 only. Firefox and WebKit are not yet
    installed.
  - WSL: only the `docker-desktop` distribution, stopped. No Ubuntu, so a Linux build would run in CI.
- **S8-M-08 What the browser path may call (measured, `git grep` on `2bae2aa`, pathspec `-- synapse_kernel`).**
  - **Platform-dependent calls** (libm transcendentals, `numpy.random`, `random`) appear only in:
    - the legacy top-level kernel: `engine.py`, `lead_time.py`, `policies/base_stock.py` and
      `policies/sentinel.py`;
    - `proof/analysis.py:270`, the bootstrap's `np.random.Generator(np.random.PCG64(seed))`, whose stream
      `assert_stream_pinned` checks against `GOLDEN_DIGEST`.
    - None appears in `release/` or `challengers/`.
  - **Built-in `sum(` calls:**
    - legacy `engine.py:237` (integers), `engine.py:428` and `objective.py:54` (floats);
    - `release/harness.py:139` (integers);
    - `release/world.py:71` and `world.py:82` (`Fraction`s).

    `proof/analysis.py:17` and `:339` are docstrings. The challengers call none.
- **F-70 The contest's program does not exist (measured, 2026-12-12).**
  - `git grep -n -i contest -- synapse_kernel scripts tests` finds only the contest incumbent's selection
    (`scripts/kernel/tune_incumbent.py`, its test) and one comment.
  - PREREG-1 section 8 asks for cell N's world with shocks of all three types arriving as Poisson processes (rate
    one per 14 simulated days each), for 120 simulated days.
  - The frozen engine runs one shock per replicate, a horizon fixed by the world at 13 days, and reports totals
    only (read: `release/engine.py`, `scenario.py`, `world.py`).
  - So the contest needs a day-by-day engine of its own. PREREG-1 section 9 leaves the implementation unsealed,
    and CONTEST-PROTOCOL section 2 has it committed at least 72 hours before launch (session 12). Decision 9
    builds it now.
- **F-71 A libm call sits in the composition's import closure, never reached by its inputs (measured,
  2026-12-12).**
  - **Where:** `challengers/sentinel_release.py` imports `inverse_normal` from the legacy
    `synapse_kernel/policies/sentinel.py`, whose tails call `math.log` (lines 118 and 123). The tails are p below
    0.02425 or above 0.97575.
  - **Why it is never reached:** the challenger calls it at two values. `critical_fractile()` is
    `0x1.c71c71c71c71cp-1` (8/9), and `WORLD_FRACTILE` is `0x1.851eb851eb852p-2` (0.38). Both are central, where
    `inverse_normal` uses only `+ - * /`. Measured with the `.venv` on the export:
    `z = 0x1.387be2c5d219cp+0` and `-0x1.38cff4a42ac37p-2`.
  - **Why it matters:** an exactness guard scoped to the `challengers/` directory would not see the call, which
    lives outside it. So P1's guard scans the import closure, and the browser pins both z values' bits.
- **F-72 What a page can and cannot prove about itself (inferred, 2026-12-12).**
  - A host that controls the page can also alter the page's own checks, and the manifest beside the files. So an
    in-page check protects against a partial or accidental change, and lets a careful visitor verify elsewhere.
    It cannot stop a host that rewrites everything.
  - The page therefore shows anchors that live outside it:
    - the commit id;
    - the kernel's SWHID (S8-M-06);
    - every kernel file's SHA-256 against the sealed `SHA256SUMS-W` and `SHA256SUMS-C` (stamped in Bitcoin);
    - `confirm_core.mjs` against `SHA256SUMS-BLIND`;
    - a native command that downloads every served file and compares it with git.
  - The page says this limit in words.
- **Checked on 2026-12-12 for the gate** (each a primary page or API, opened by this session):
  - **Pyodide's deploy page** (version 314.0.8): the core files are `pyodide.asm.mjs`, `pyodide.asm.wasm`,
    `pyodide.mjs`, `python_stdlib.zip`, `pyodide-lock.json` and `package.json`. The full distribution is "200+
    megabytes".
  - **GitHub's release API for `pyodide/pyodide` 314.0.8:** published 2026-11-13T21:27:32Z, not a pre-release.
    `pyodide-core-314.0.8.tar.bz2` is 6,759,200 bytes, sha256
    `ff3e5f9d9bc8e98ff30b99515535fc24d375994f47a978c61975d653e162ca37`. `xbuildenv-314.0.8.tar.bz2` is 7,249,348
    bytes.
  - **jsDelivr's `pyodide-lock.json` for 314.0.8** (119,077 bytes): Python 3.14.2, `emscripten_5_0_3`, ABI
    `2026_0`, 357 packages. NumPy is 2.4.6, `numpy-2.4.6-cp314-cp314-pyemscripten_2026_0_wasm32.whl`, sha256
    `a292c1f5d7d8a2208cd5e94fc467604c131cabcd2fc14fed6eefde121e7fabdf`. There is no `hashlib`, `openssl` or
    `ssl` package.
  - **NumPy `v2.4.4`'s `.github/workflows/emscripten.yml`** (GitHub contents API): "Test Emscripten/Pyodide
    build" on `ubuntu-22.04`, `pypa/cibuildwheel` v3.3.0 with `CIBW_PLATFORM: pyodide` and `CIBW_BUILD:
    cp312-*`. So NumPy's own CI builds a Pyodide wheel for CPython 3.12 only.
  - **WebAssembly design, `Nondeterminism.md`:** the arithmetic nondeterminism is NaN bit patterns (fraction and
    sign) and the relaxed-SIMD instructions; resource limits may be exhausted.
  - **NEP 19:** stream compatibility is kept for a BitGenerator's `.bytes()`, `integers()` and `random()`. Other
    distributions may change, and "C long integers internally for integer distribution ... vary in size
    depending on the platform".
  - **Python 3.12's What's New:** "sum() now uses Neumaier summation to improve accuracy and commutativity when
    summing floats or mixed ints and floats" (gh-100425).
  - **CSP Level 3 (W3C Working Draft, 8 December 2026):**
    - a `WorkerGlobalScope`'s CSP list is its environment settings object's policy container's, so a worker's
      policy is its own;
    - WebAssembly compilation is blocked unless `script-src` holds `'unsafe-eval'` or `'wasm-unsafe-eval'`.
  - **Playwright's docs (network, `Page`, `BrowserContext`, service workers):** no per-engine statement that a
    dedicated worker's requests are reported; service workers are "only supported on Chromium-based browsers";
    `serviceWorkers: 'block'` is recommended for interception. **GitHub's API:** the latest release is v1.66.0
    (2026-12-10).
  - **The four drand relays,** asked for past round 34052212 (never R_C) with an `Origin` header, 06:46Z: each
    answered HTTP 200 with `Access-Control-Allow-Origin: *`.
  - **The arXiv abstracts:**
    - 2209.01874, Grand-Clement and Pauphilet (2022): recommendations that ignore partial adherence can perform
      arbitrarily badly;
    - 2607.00420, Zhao, Han, Chen and Zhu (2026-07-01): a smart-vending field experiment randomising 553 workers
      to no, free or constrained (two SKUs) downward override, where constrained override beat free;
    - 2602.12631, Baek, Fu, Ma and Peng (2026-02-13): InventoryBench, where OR-augmented LLM methods beat either
      alone.
  - **Snippet only:** pyodide-build's out-of-tree flow (the cross-build environment carries Emscripten; Linux
    only). **Recalled:** Schweitzer and Cachon (2000), Bostian, Holt and Smith (2008), and Dietvorst, Simmons and
    Massey (2015). **Not yet identified:** the 2020 *Decision Support Systems* study.
- **S8-M-09 The re-measure at approval (measured, 06:51:45Z).**
  - `date -u`; `git fetch origin` left `origin/main` at `2bae2aa`.
  - `git config --show-origin user.name` names the global configuration file in the operator's home folder.
  - The worktree path `.claude/worktrees/s8-record` was free (`ls` failed, and no `s8-` worktree existed), and so
    was the branch name. `git worktree add -b docs/truth-session-8 .claude/worktrees/s8-record origin/main`
    gave HEAD `2bae2aa` with 0 status lines.

### P1. The exactness guard over the import closure (2026-12-12, 06:55 to 09:40Z; #162)

- **Where:** worktree `.claude/worktrees/s8-guard`, branch `test/exactness-closure` off `2bae2aa`.
- **S8-M-10 What the browser path imports, and what offends in it (measured).**
  - Importing `scripts.kernel.bench`, `synapse_kernel.release.{harness,integrity}`,
    `synapse_kernel.challengers.{registry,composition}` and `synapse_kernel.proof.analysis` in a fresh interpreter
    loads 35 repository files. One is the legacy `synapse_kernel/policies/sentinel.py` (F-71), and one is the
    legacy `synapse_kernel/observation.py`.
  - `registry.py:109` imports the composition inside `build()`, and `composition.py:118` imports
    `challengers.shelf` inside a method. Both are deferred imports, and both stay inside the challenger tree.
    The guard names the composition as an entry, and requires every import the scanned code can execute to be
    scanned.
  - **With an empty allowlist the guard found seven sites, all frozen** (`SHA256SUMS-W` or `-C`):
    - `challengers/surge.py:98` and `release/rng.py:44`, two exact powers of two (`2.0**256`, `2.0**-53`);
    - `policies/sentinel.py:118` and `:123`, F-71's `math.log`;
    - `proof/analysis.py:270`, the bootstrap's `np.random.Generator(PCG64)`, which draws `integers()` only (read,
      lines 258 to 276);
    - `release/harness.py:139` (a `sum()` of integers) and `release/world.py:71` (a `sum()` of `Fraction`s).

    Each is allowlisted by path, line, exact text and reason. The facts the reasons rest on are asserted: both
    powers equal `math.ldexp`, and both inputs to `inverse_normal` are central.
- **The guard, failing on plants (measured, `python -m pytest tests/kernel/test_exactness_closure.py`,
  CPython 3.11.15, NumPy 2.4.4):**
  - clean: 11 passed;
  - **plant A:** `synapse_web/planted.py` holding `x = sum([0.1, 0.2]) + math.exp(1.0)`. The guard fails,
    naming both at line 3;
  - **plant B:** `_PLANT = sum([0.1, 0.2])` appended to `scripts/kernel/bench.py`. The guard fails, naming
    `scripts/kernel/bench.py:97`;
  - restored: 11 passed, with only the new file in `git status`.
- **E-TP-34's measurement (git 2.51.0.windows.2):** `git grep -l '^import numpy|^from numpy'` found 24 files
  with `-- 'synapse_kernel/**/*.py'`. It found 27 with `-- synapse_kernel`, and 27 with
  `-- ':(glob)synapse_kernel/**/*.py'`. The three missed are `deviation1.py`, `engine.py` and `lead_time.py`.
- **Gates (measured):**
  - the four sealed checkers with `-I`, each "OK";
  - `scripts.audit.sealed_add_only origin/main`: OK;
  - `scripts.audit.doc_truth`: 20/20;
  - `scripts.audit.gate_surface`: pass, with 853 surface rows;
  - `ruff check` and `ruff format --check` (0.14.14, CI's version): clean.
- **The light job's full selection, run locally:** it took 17 min 25 s and the shell exited 0. But pytest's
  summary line was lost to an output filter, and the exit code shown was the filter's, not pytest's. **So it
  is not evidence.** A re-run that captures pytest's own exit code follows below.
- #162 opened about 09:42Z.

### P2. The browser engine: the spike first (2026-12-12, 08:00 to 09:40Z)

- **S8-M-11 Downloads (measured; each from its official source, granted by S7-D-04).** Kept outside the
  repository unless named.
  - **Pyodide 314.0.8 core:** `https://github.com/pyodide/pyodide/releases/download/314.0.8/pyodide-core-314.0.8.tar.bz2`,
    6,759,200 bytes, sha256 `ff3e5f9d9bc8e98ff30b99515535fc24d375994f47a978c61975d653e162ca37`, equal to GitHub's
    recorded digest. Into the session's tools folder (`pyodide/314.0.8/`), outside the repository. Its files used (bytes, sha256):

    | File | Bytes | sha256 |
    |---|---|---|
    | `pyodide.mjs` | 17,758 | `1bb8cc14f9405aaa7cd4e00c12edd0a8539de9cc026618d6ee5a9663f367dc70` |
    | `pyodide.asm.mjs` | 1,250,259 | `22514b8be6980e28a02c8b1d6387ce8dfe666fc4edf8d547cff5dce29ff4d972` |
    | `pyodide.asm.wasm` | 9,597,892 | `e14d49ceca9b4a0e274ea918f3a898de2d3880b6e5573a6cfe1a2267ecc70329` |
    | `python_stdlib.zip` | 2,545,550 | `2bd3394a145bfbbe5bbc9d9d6ab9136abbb986c6fef6c142b3a2962227aa5c28` |
    | `pyodide-lock.json` | 119,077 | `5dc2fc119108bc148c7457dc86e7675b5c87e1cafd420b9c34c1eaef7b36c010` |

  - **NumPy 2.4.6 for Pyodide:**
    `https://cdn.jsdelivr.net/pyodide/v314.0.8/full/numpy-2.4.6-cp314-cp314-pyemscripten_2026_0_wasm32.whl`,
    2,960,568 bytes, sha256 `a292c1f5d7d8a2208cd5e94fc467604c131cabcd2fc14fed6eefde121e7fabdf`, equal to the
    lock's entry.
  - **npm:** `@playwright/test` 1.66.0 (Apache-2.0, `sha512-P+EWb/ZNUIcVi5oh...`), `@axe-core/playwright` 4.14.1
    and `axe-core` 4.14.1 (MPL-2.0), with `npm install --ignore-scripts` in `web/`. `web/package-lock.json`
    records each one's integrity.
  - **Playwright's browsers** (`npx playwright install chromium firefox webkit`, from `cdn.playwright.dev`, into
    `%LOCALAPPDATA%\ms-playwright`): Chrome for Testing 160.0.8195.19 (`chromium-1259`, 682 MB on disk),
    Chrome Headless Shell 160.0.8195.19 (293 MB), Firefox 162.0 (`firefox-1586`, 359 MB) and WebKit 27.2
    (`webkit-2405`, 178 MB).
  - **NumPy 2.4.4 from PyPI, for F-73's test only, into scratch virtual environments** (never a global Python):
    `numpy-2.4.4-cp312-cp312-win_amd64.whl`, 12,320,584 bytes, sha256
    `b5f0362dc928a6ecd9db58868fca5e48485205e3855957bdedea308f8672ea4a`; and
    `numpy-2.4.4-cp314-cp314-win_amd64.whl`, 12,449,181 bytes, sha256
    `715d1c092715954784bc79e1174fc2a90093dc4dc84ea15eb14dad8abdcdeb74`.
- **S8-M-12 The kernel in three real browsers (measured 2026-12-12, 08:50 to 09:30Z; a throwaway spike in the
  session scratchpad).**
  - **The setup:**
    - a page starts a module Web Worker;
    - the worker imports the self-hosted `pyodide.mjs`, loads Pyodide and the NumPy wheel from the same origin,
      and writes the kernel's files from `git archive 2bae2aa` into Pyodide's file system;
    - it runs `scripts.kernel.bench.measure` unchanged, then `integrity.assert_frozen()`;
    - every response carries `Content-Security-Policy: default-src 'none'; script-src 'self' 'wasm-unsafe-eval';
      worker-src 'self'; connect-src 'self'; style-src 'self'; img-src 'self'; base-uri 'none'; form-action
      'none'; frame-ancestors 'none'`;
    - Playwright 1.66.0 drives each engine headless.
  - **The results:**

    | Engine | Seven bench digests | Pyodide loaded | + NumPy | + kernel files | A day, I1 / I2 | wasm heap |
    |---|---|---|---|---|---|---|
    | Chromium 160.0.8195.19 | equal | 4.0 s | 4.7 s | 5.5 s | 0.0162 / 0.0165 s | 619 MB |
    | Firefox 162.0 | equal | 10.6 s | 11.7 s | 13.2 s | 0.0265 / 0.0329 s | 620 MB |
    | WebKit 27.2 | equal | 4.8 s | 5.6 s | 6.7 s | 0.0173 / 0.0158 s | 619 MB |

  - **So:**
    - all seven digests equal native's in every engine (`92c52f4ef9a0dd09`; I1 `b222aeca8d9fddd5`,
      `8408c832097e4fa1`, `edc844739e5d5789`; I2 `7aa87417303e8111`, `b496815faa973cf8`, `da366049425c3802`).
      The four batch-32 and batch-128 digests had never been measured under Pyodide before;
    - Pyodide needs no `'unsafe-eval'` in any of the three engines (the gate's premortem item 2);
    - the environment reported Python 3.14.2, NumPy 2.4.6, `Emscripten-5.0.3-wasm32-32bit`.
  - **The heap** is the bench's batch of 128 replicates, which holds every hour of 300 items. A single replicate
    needs far less, and P3 measures it, because iOS Safari is reported to limit wasm heaps to about 300 MB
    (snippet).
  - **The F-49 false alarm** appeared in all three, with the same message as S6-M-33.
- **F-73 F-49's cause, corrected by intervention (proven 2026-12-12).**
  - **What session 6 recorded:** Python 3.14 fills `__protocol_attrs__` lazily, after import.
  - **What the spike showed instead:** a snapshot of `ReleasePolicy`'s class dictionary was identical before
    `integrity` was imported, after it, and after a full bench run, in all three engines. Python 3.14.2's own
    `typing.py` (read, from Pyodide's `python_stdlib.zip`, line 1999) sets `cls.__protocol_attrs__ =
    _get_protocol_attrs(cls)` in `_ProtocolMeta.__init__`, when the class is created.
  - **The cause:** `integrity._state()` snapshots a set as a `frozenset`. But `integrity._same()` compares only
    identical objects, tuples, arrays and scalars, so two equal frozensets compare as different. Any set-valued
    member of a frozen class therefore reads as "changed in place". Python 3.12 added a set-valued
    `__protocol_attrs__` to every Protocol class.
  - **The intervention:** the same script, `f49probe.py` in the scratchpad, ran on the `2bae2aa` export with
    NumPy 2.4.4, right after import and with no simulation:

    | Interpreter | `ReleasePolicy` has `__protocol_attrs__` | contents equal | `_same` | `assert_frozen()` |
    |---|---|---|---|---|
    | CPython 3.11.15 (the laptop's `.venv`) | no | (none) | (none) | passes, 38 files |
    | CPython 3.12.10 (native) | yes | yes | False | refuses: "...`__protocol_attrs__` was changed in place in memory after import" |
    | CPython 3.14.0 (native) | yes | yes | False | refuses, the same message |

  - **What follows:**
    - freeze W's run-time check refuses a clean kernel on **every CPython from 3.12**, natively too, not only in
      the browser. The confirmatory run used CPython 3.11.18 and is unaffected (S7-M-37);
    - the gate's decision 2 assumed a late fill that could be made early. Nothing is filled late, so the frozen
      check cannot pass under 3.12 or later without changing `integrity.py`, a frozen byte;
    - **so decision 2's approved fallback applies:** a new check beside it (`synapse_web/frozen.py`). It reuses
      `integrity`'s own snapshot, bindings, states and sums, and compares a `frozenset` by value. Nothing frozen
      changes, and no deviation is owed.
    - The same F-73 refusal would stop anyone who runs the frozen runner on Python 3.12 or later. The runner
      runs on 3.11 only, so that is a note for the record and an E-TP entry, not a repair.

### P2. The browser engine, parity and provenance (2026-12-12, 09:45 to 10:30Z; branch `feat/browser-kernel`)

- **Where:** worktree `.claude/worktrees/s8-web`, branch `feat/browser-kernel` off `2bae2aa`. Commits
  `9809cb6`, `7957d97`, `a5230d2` and `2be93b7` (not yet a PR: it waits for #162, so that the guard covers
  its new code on `main`).
- **What it is.** Each part below runs natively as well as in the browser, except the page's JavaScript.
  - **`web/`:** a static site with no bundler (the files served are the files in git). The page starts a
    module Web Worker (`web/engine/worker.mjs`), which:
    - holds every fetch to the build's manifest (a repository file must be listed; a third-party file is
      fetched with its SRI hash; anything else is refused);
    - checks every repository file (`web/engine/provenance.mjs`) by size, git blob id and SHA-256, its git
      tree up to the root, the commit object, and the sealed sums;
    - starts self-hosted Pyodide 314.0.8 with NumPy 2.4.6;
    - runs `synapse_web.boot.prepare()` (freeze W's run-time check through `synapse_web/frozen.py`, F-73),
      then `synapse_web.parity.run_in_browser`, then the run-time check again.
  - **`synapse_web/parity.py`:** seven checks of exact values (hexadecimal floats, integers, digests). They
    are compared with the committed native reference `web/parity/native.json` **in Python**, because
    JavaScript's JSON would round the 64-bit seeds.
  - **`scripts/web/`:**
    - `vendor.py` downloads and verifies the pinned third-party files (`web/vendor.lock.json`);
    - `assemble.py` builds a site from a commit's git objects, with its manifest and five test plants, and
      refuses a clean build whose computed tree and commit ids are not git's own;
    - `serve.py` serves sites with each site's own `_headers` and counts requests;
    - `verify_served.py` checks a served site against git from outside the page (F-72).
  - **`.github/workflows/web.yml`:** the native tests, the reference recomputed on Linux and compared
    byte for byte, F-73 on Python 3.12, the browser tests in three engines on `ubuntu-24.04`, and an
    informational probe of `ubuntu-latest`.
- **S8-M-13 The native reference (measured 2026-12-12, `python -m synapse_web.parity --out
  web/parity/native.json`, CPython 3.11.15, NumPy 2.4.4, 2 min 05 s).** Every value equals what was fixed
  before this session:
  - the constants: `0x1.0000000000000p+256`, `0x1.0000000000000p-53`, z `0x1.387be2c5d219cp+0` and
    `-0x1.38cff4a42ac37p-2`;
  - the bootstrap stream: `GOLDEN_DIGEST`;
  - Phi's grid: `0202d657...`, `test_phi.py`'s golden;
  - the golden decisions: 52 orders, `9af66520...`;
  - the bench's seven digests;
  - the dry run's analysis of both worlds equals the committed results in every field but the NumPy label;
  - the ten sampled replicates (j = 0, five cells, two worlds), each equal to its committed row.

  The last item shows that building the composition in-process gives the frozen runner's child-process
  orders exactly.
- **F-74 A sealed file holds CR LF in git itself (proven 2026-12-12).**
  - **The symptom:** the page's first run refused a clean site, with "`docs/truth/sealed/deviation-1.json`:
    SHA-256 `24291243...` is not the `616b8a14...` that `SHA256SUMS-D1` seals".
  - **The cause (measured):** the file's committed blob holds 193 carriage returns, kept by
    `docs/truth/sealed/* -text`. Its sealed digest is the SHA-256 with each CR LF read as LF, the checkers'
    `canonical_sha256` (measured: `git cat-file blob ... | sed 's/\r$//' | sha256sum` gives `616b8a14...`).
    It is the only file listed in `SHA256SUMS-W`, `-C`, `-D1` or `-BLIND` whose blob holds a CR. The frozen
    `integrity.canonical_sha256` docstring says "No frozen file holds a carriage return of its own"; this
    file does.
  - **The repair** (`7957d97`): the page reads sealed files as the sealed checkers do. Nothing frozen
    changed.
- **A design error of mine, found by the first full run.**
  - **What happened:** `analyse` records `np.__version__` in its result (`analysis.py:554`). The first
    browser run reported the dry run's analysis as different, at `/W/labels/numpy: '2.4.6' != '2.4.4'` only.
  - **The repair** (`a5230d2`): the label now stays out of the comparison and is shown beside it. Every
    computed number is still compared.
- **S8-M-14 The browser suite, three engines (measured 2026-12-12, 10:15:52 to 10:23:53Z, `npx playwright
  test` in `web/`, Playwright 1.66.0, the sites assembled from `a5230d2`): 21 passed, 0 failed, 0 flaky, no
  retries.**

  | Test | Chromium 160 | Firefox 162 | WebKit 27.2 |
  |---|---|---|---|
  | The clean site: all seven checks identical to the native reference; the displayed commit is the real one; the kernel tree is `d901872...` | passed, 104.2 s | passed, 119.8 s | passed, 101.2 s |
  | `byte`: one served byte changed, so the page refuses and names `objective.py` | passed, 1.0 s | 1.5 s | 1.0 s |
  | `frozen`: a frozen file and its manifest changed together, so the commit id differs and `SHA256SUMS-W` refuses | passed, 1.2 s | 1.6 s | 1.1 s |
  | `ulp`: every sampled cost one unit in the last place up, so `dry_run_replicates` differs at `cost` while `constants` stays equal | passed, 38.1 s | 37.5 s | 32.9 s |
  | `reference`: the reference's `z_world` one unit in the last place off, so the comparison names it | passed, 6.3 s | 4.7 s | 3.8 s |
  | `memory`: a name added to a frozen module before the run-time check, which refuses | passed, 6.4 s | 4.5 s | 3.4 s |
  | The CSP is sent on the page and on the worker script, with no `'unsafe-eval'` | passed | passed | passed |

  So in all three engines the bench's seven digests, the 52 golden decisions, the bootstrap stream, Phi,
  the constants, the dry run's full exact-Phi analysis of both worlds, and the ten re-run replicates equal
  the native bytes. A one-ulp change fails the comparison, both in the computation and in the reference.
- **S8-M-15 The native tests of the web tooling (measured, `python -m pytest tests/web`).**
  - CPython 3.11.15: 20 passed, 1 skipped (the set-in-place plant needs 3.12 or later).
  - `tests/web/test_frozen.py` under scratch CPython 3.12.10: 7 passed. Under 3.14.0: 7 passed.
  - **Trial against P1:** run over the P2 tree, P1's guard refuses exactly one thing:
    `synapse_web/parity.py -> synapse_kernel/deviation1.py`, the deferred import that loads W-d1. P2 adds that
    entry after #162 merges.
- **S8-M-16 `verify_served` against the local server (measured):**
  - the clean site: exact, exit 0;
  - `plant-byte`: two problems (a test build; `repo/synapse_kernel/release/objective.py` is not the file at
    the commit), exit 1;
  - `plant-frozen` and `plant-ulp`: their commits are not in this clone, exit 1.
- **#162's review.** CodeRabbit gave six findings on the guard. Each held against the code:
  - aliased `math` and `numpy` imports;
  - numeric wildcard imports;
  - a `Fraction` to a float power;
  - `pow` by keyword;
  - dynamic imports;
  - a plant that did not call the gate.

  Repaired in `f15492a`, each with a plant. Measured on the previous file: it passed `import math as m;
  m.log`, `from math import *`, `Fraction(2, 1) ** 0.3` and `pow(base=2.0, exp=0.5)`, and refused
  `pow(3, 5, mod=7)`.

- **#162's later reviews (2026-12-12, 09:57 to 11:18Z).** CodeRabbit reviewed each new head. Every finding
  held against the code, was fixed with a plant, and the plant failed on the previous head first:
  - **Round 2** (`7986f7d`): `pow(2.0, 0.5, mod=None)` passed, since any `mod` keyword counted as three
    arguments; and a relative dynamic import was resolved from the wrong anchor.
  - **Round 3** (`6d403a7`): a relative `__import__` resolves against the globals it is passed (their
    `__package__`), not against the file it sits in; and a `"*"` from-list loads whatever the package's
    `__all__` names, which the guard dropped. The previous head saw one of five planted imports.
  - **Round 4** (`4cd2490`): importing `other.missing` runs `other/__init__.py` before Python finds the
    module missing. Wider than reported: every import of `a.b.c` runs `a/__init__.py` and `a/b/__init__.py`
    first, so the guard now requires every enclosing initializer to be scanned. The previous head reported
    none of the three planted initializers.
  - **The guard's stated limit** (`d440a4f`): it reads code as written, imports included. Code written to
    evade it (`exec` of a string, `getattr` with a computed name, a rebound built-in) is for review to
    catch, and its effect on the numbers is for the browser's bit-for-bit checks.
- **S8-M-25 The stricter guard over all of this session's unmerged code (measured 2026-12-12, about
  15:00Z).** The guard at `4cd2490`, copied over the contest page's branch (Play, the budget, the contest
  engine and page, the web tools all present), with `synapse_kernel.deviation1` added to its entries:
  15 passed. Without that entry it refuses exactly `synapse_web/parity.py -> synapse_kernel/deviation1.py`,
  as S8-M-15 found. The P2 pull request adds the entry.

### P3. The budget on the named laptop (2026-12-12; branch `feat/browser-budget`)

- **The laptop, named before measuring (the gate):** the Lenovo 83GS of S8-M-07 (Intel i5-12450HX, 8 cores and
  12 threads, 16 GB, Windows 11 Home), on mains, Balanced power plan, about 2% background load.
- **What is timed** (`synapse_web/budget.py`): the bench's own scenario (digest `92c52f4ef9a0dd09`, 300 items,
  a 13-day replicate), once per arm. **Cold** is the first replicate in a fresh worker, divided by its 13
  days; **warm** is the second, in the same worker. The rule is cell N's selected incumbent I2-N, and
  SYNAPSE is freeze C's composition with W's parameters.
- **S8-M-17 The budget in three browsers (measured 2026-12-12, 10:46 to 10:47Z; Playwright 1.66.0, each run in
  a fresh browser context with an empty cache).**

  | | Chromium 160 | Firefox 162 | WebKit 27.2 |
  |---|---|---|---|
  | First load, page start to engine ready | 4.93 s | 5.09 s | 3.00 s |
  | of which: files fetched and verified | 0.46 s | 0.65 s | 0.26 s |
  | Pyodide started | 3.66 s | 3.27 s | 1.86 s |
  | NumPy loaded | 3.93 s | 3.69 s | 2.14 s |
  | Bytes fetched | 22,740,705 | 22,741,335 | 22,740,705 |
  | **The rule, one simulated day: cold / warm** | 0.0066 / 0.0049 s | 0.0112 / 0.0076 s | 0.0068 / 0.0047 s |
  | **SYNAPSE, one simulated day: cold / warm** | 0.2005 / 0.1942 s | 0.2229 / 0.2137 s | 0.1923 / 0.1864 s |
  | WebAssembly heap at the end | 113 MB | 113 MB | 113 MB |

  - **The verdict for acceptance item 3:** a simulated day takes at most 0.23 s in any engine, for either arm,
    cold or warm, against the 3 s budget. That is at least 13 times inside it. The first load moves about
    22.7 MB and takes 3.0 to 5.1 s.
  - Every run printed Python 3.14.2, NumPy 2.4.6, Emscripten 5.0.3, and freeze W's 38 files checked by
    `synapse_web.frozen` (F-73).
  - The reference to beat was Node's 0.26 s a day (S6-M-33). Every engine beat it, measured the same way
    (one replicate over its 13 days).
- **S8-M-18 The same scenario natively (measured 2026-12-12, CPython 3.11.15, NumPy 2.4.4).**
  - The rule takes 0.0030 s a day, and SYNAPSE 0.36 s a day.
  - Under scratch CPython 3.12.10 and 3.14.0 (NumPy 2.4.4 wheels, S8-M-11), SYNAPSE takes 0.34 to 0.40 s a day.
    The Python version does not explain the browser's speed.
  - Pinned by processor affinity to one performance core: 0.38 s. To one efficiency core: 0.53 s.
  - **The browser runs SYNAPSE about 1.9 times faster than native CPython on the same laptop. The cause is
    unknown.** One hypothesis: the composition keeps running SHA-256 digests, and Pyodide has no OpenSSL, so
    its `hashlib` uses CPython's built-in SHA-256, whose cost per small update may be lower than OpenSSL's.
    A profile of both would settle it. It does not affect any result: the digests are equal (S8-M-14).
- **F-75 DevTools CPU throttling does not reach a dedicated worker (measured 2026-12-12).**
  - The gate planned a Chromium run at 4x CPU throttling as a labelled stand-in for slower laptops.
  - With the throttle set through the DevTools protocol (`Emulation.setCPUThrottlingRate`, rate 4), SYNAPSE's
    warm day took 0.191 s against 0.194 s unthrottled: unchanged. The throttle slows the page's main
    thread, not the worker where the kernel runs.
  - So that stand-in measures nothing here, and its test was removed. The slow-device evidence is the efficiency
    core's 0.53 s natively (S8-M-18) and the phone (pause 4).

### P4. The contest program (2026-12-12; branch `feat/contest-runner`)

- **What was built** (`synapse_contest/`, outside every frozen tree; F-70; decision 9):
  - `world.py`: PREREG-1 section 8's world, cell N for 120 revealed days, with Poisson shocks of each type at
    one per 14 days.
  - `engine.py`: the frozen hourly physics day by day. It is a line-for-line transcription of
    `synapse_kernel.release.engine.run`, plus per-day ledgers, and it reuses the frozen `observe`,
    `initial_stock`, `_batch_slots` and `_check_orders`.
  - `protocol.py`: the seed of CONTEST-PROTOCOL.md section 3 and the chain of section 4.
  - `run.py`: both stores and the reveal. The rule is the contest incumbent I2-P (freeze W's
    `contest_incumbent`), and SYNAPSE is freeze C's composition with W's parameters.
  - The choices the sealed text leaves open are S8-D-01.
- **S8-M-19 The contest program computes what the frozen engine computes (measured 2026-12-12).**
  - `tests/contest/test_engine.py`: 13 passed in 4 min 36 s.
    - On the release world's 13-day scenarios, cells N, L, S1, S2 and S3, every `Outcome` field equals the
      frozen `release.engine.run`'s. That holds for the incumbent over 20 exploratory seeds per cell
      (k 64 to 83) and for SYNAPSE over 4 per cell (k 84 to 87).
    - One shock lands every order where the frozen rule does, and several take the latest.
  - `tests/contest/test_world.py` and `test_protocol.py`: 11 passed.
    - The contest's first 13 days of demand equal a cell N replicate at the same seed.
    - A longer run extends a shorter one.
    - Revealing fewer days gives the same first days.
    - A changed day changes its own digest and every later one.
  - **The rehearsal, natively** (`python -m synapse_contest.run --round
    tests/beacon/fixtures/quicknet-round-34052212.json --commit 2bae2aa5ca24802857f9b7dd204aa1400ade731a
    --upto 119`), run twice with identical output (51.8 s; then 55 s, 11:18:52 to 11:19:47Z):
    - seed `1928133904864080040`, 19 shocks;
    - d<sub>-1</sub> `cb7f98c1cccb6f1095f5d30226f5955f73b5e3c2687c0353b4ca25a153ab7f32`;
    - d<sub>0</sub> `3dc8b8d0a94f93b7...`, d<sub>6</sub> `86574f3c49a802c0...`,
      d<sub>119</sub> `95a2c81977b3b6f3...`;
    - the 120 days' file `web/contest/native.json`: 57,787 bytes, sha256 `136b064d...`.
  - On days with no shock active, the two stores' day records are identical: SYNAPSE ordered what the rule
    ordered (read from the reference, inferred to hold in general from S2's and S3's identity).

### P6. Play (2026-12-12; branch `feat/play`)

- **What was built:**
  - `synapse_web/play.py`: six featured products, the fastest and the middle seller of each supplier by rate.
    The visitor orders them at each cut-off whose order lands inside the game (a day: hours 137, 142, 146
    and 155, so four orders; a week: 28). The other 294 products follow the rule.
    - The visitor's store replays from hour 0 with the frozen engine untouched.
    - SYNAPSE's advice comes from a copy of SYNAPSE that watched the visitor's own store. That copy is
      snapshotted between decisions by a deep copy that copies its SHA-256 objects by their own `copy()`.
  - `web/play/`: the page, keyboard-operable, English only, colours from the tokens. At Start, the
    browser's `crypto.getRandomValues` draws three 32-bit numbers. The first one's lowest bit decides the
    advice arm, and the other two give the 63-bit seed. Both are shown, and nothing can change them.
  - `web/play/REPORTS.md`: what the visitor is shown, fixed before release, and the C6 exploratory analysis
    should sharing ever be approved.
- **S8-M-20 Play, measured 2026-12-12.**
  - **Native** (`tests/web/test_play.py`): 6 passed.
    - A visitor who enters exactly the rule's orders gets exactly the rule's store.
    - The advice from the snapshot equals a fresh copy's that watched the visitor's store from hour 0.
    - A day is the four decisions at hours 137, 142, 146 and 155.
  - **Three engines** (`web/tests/play.spec.mjs`, 11:07:59 to 11:09:17Z): 15 passed.
    - A whole day is played by keyboard alone, with zero requests after Play is ready. The test server
      counted zero, and so did Playwright's request events.
    - With the CSP off (a second server), the counter caught every planted request: from the page, by
      `fetch`, same-origin and to another origin; from the worker, by `XMLHttpRequest`, the same two.
    - The engine's guard refused a planted `fetch` of an unlisted URL from the worker before it left.
    - With the CSP on, planted requests to another origin were refused from the page and the worker.
    - The CSP is sent on the Play page and on the worker script.
    - axe found no serious or critical violation, before or after a game.
  - **A plant only the counter can see** (added after: 6 passed, three engines). A same-origin `fetch` of a
    file the manifest lists passes both the engine's guard and the CSP, with the CSP on as well. The counter
    counted it each time. So "nothing is sent" rests on the count being zero during a real game, not on the
    CSP alone.
  - **A defect found on the way:** Play's first browser run stalled at "Preparing the next decision". The
    store group did not load `synapse_contest`, which `play.py` imports, and the page swallowed the error.
    The group now loads it. The page now shows any error, and the test fails on one.

### P5. The contest check, rehearsed (2026-12-12; branch `feat/contest-check`)

- **What was built:**
  - `synapse_web/contest.py`: reveals days 0..k with `synapse_contest.run.reveal`, the code that wrote the
    reference. Each day is compared exactly: its JSON byte for byte, and its digest as a string. On a
    mismatch it names the first differing value.
  - `web/contest/`: the page.
    - The engine verifies every file, among them the beacon verifier `scripts/beacon/confirm_core.mjs`,
      against SHA256SUMS-BLIND, stamped in Bitcoin.
    - Only then does the page import the verifier, unchanged, through an import map. The map resolves
      `@noble/curves` and `@noble/hashes` to vendored files and pins each module's SHA-256.
    - It verifies round 34052212's BLS signature, which is shipped with the page: nothing is fetched from a
      relay, as decision 7 says.
    - It derives the seed twice, in JavaScript and in the simulator.
    - It runs days 0 to 6, and all 120 on request, comparing each d<sub>k</sub> with `web/contest/native.json`.
    - The copy states the protocol's own limits (sections 3 and 7): the hourly reveal is pacing, not
      secrecy, and only the target form keeps the authors from knowing a day before it is revealed.
  - The CSP gains one hash: that of the import map's exact text. `tests/web/test_contest_page.py`
    recomputes it, and checks that the map pins exactly the BLIND-sealed verifier and the locked files.
- **S8-M-23 `@noble/curves` 2.3.0, vendored (downloaded earlier this session, S8-M-11; checked 2026-12-12).**
  - The tarball: 411,586 bytes, sha256 `c1de520e0b8c4d6154aecd5bc119a1b1f31eadd028af04f34e897f2c389da9c0`.
    Its sha512 equals `scripts/beacon/package-lock.json`'s integrity, `sha512-v7cY+4oW...`.
  - **What the verifier loads, measured by loading it in Node** with every resolved file recorded:
    - 9 files of `@noble/curves`: `bls12-381.js`, `utils.js`, and `abstract/` `bls`, `curve`, `der`,
      `hash-to-curve`, `modular`, `tower` and `weierstrass`;
    - 6 of `@noble/hashes`: `_md`, `_u64`, `hmac`, `legacy`, `sha2` and `utils`. `hmac.js` was the one not
      already vendored.
  - A first estimate by regular expression counted 28 files: it also matched import examples inside comments.
    Only the measured graph was pinned.
- **S8-M-21 The contest page in three engines (measured 2026-12-12, 15:02:13 to 15:05:28Z).** 14 passed, then
  15 once WebKit's behaviour (S8-M-22) was written into its test.
  - **The clean site, in each engine:**
    - the round's signature verifies;
    - JavaScript and the simulator agree on the seed, `1928133904864080040`;
    - days 0 to 6 equal the reference;
    - then all 120 days equal it: 120 rows the same, d<sub>119</sub> `95a2c819...`.
    - **All 120 days took 31.9 s in Chromium, 37.3 s in Firefox and 31.3 s in WebKit**, including the
      six warm-up days the stores run first.
  - **`plant-contest-reference`**, one hex digit of the reference's d<sub>3</sub> changed: in each engine, a
    mismatch at day 3 and nowhere else, with "the day's results are equal; the digest is not".
  - **`plant-byte`**: refused before any day runs, naming `synapse_kernel/release/objective.py`.
  - **`plant-verifier`**, one byte appended to the served verifier: the engine refuses it, naming
    `scripts/beacon/confirm_core.mjs`, in all three engines. A direct import of it from the page then fails
    in Chromium and Firefox. **WebKit loads it.**
- **S8-M-22 What each engine enforces of SRI (measured 2026-12-12, about 15:05 to 15:10Z).**
  - `fetch()` with a wrong `integrity`, in the page: refused in all three engines.
  - **An import map's `integrity`: enforced by Chromium 160 and Firefox 162, not by WebKit 27.2.**
  - `modulepreload` links with `integrity`, added as a probe: WebKit still loaded the changed verifier. The
    probe was not kept.
  - Two other readings of the probe were confounded and are not results. A module script element reused a
    module already loaded. In the worker, the engine's guard replaced the probe's wrong hash with the
    lock's.
- **F-76 In WebKit, the page's second check of the verifier does not exist (measured, S8-M-22).**
  - The worker's provenance check refuses a changed verifier in all three engines, before the page would
    import it. That check binds the bytes the worker fetched.
  - The page's import is a second fetch. Chromium and Firefox hold it to the pinned hash, and WebKit does
    not. So in WebKit, a server that sent different bytes to the two fetches would go unnoticed.
  - Such a server is the hostile host of F-72, which could change the page's own script just as well. So
    the outside anchors stay the defence against it: `verify_served`, the commit, the SWHID and the sealed
    sums.
  - Closing the gap in-page would need `blob:` in `script-src` and re-served copies of 16 modules. That
    weakens the CSP for every visitor to cover an attack the page cannot stop anyway, so it was not done
    (S8-D-03).
- **F-77 No plant ever showed a changed third-party file refused (inferred 2026-12-12; to be measured).**
  - `worker.mjs` says a third-party file is "fetched with its SRI hash, so the browser itself refuses
    altered bytes". Those files are the NumPy wheel, Pyodide's runtime, its standard library and its lock:
    the code that computes every number.
  - P2's plants changed repository files only. S8-M-22 shows `fetch()` with a wrong hash is refused in the
    page in all three engines, but the worker's own path was never planted.
  - The P2 pull request adds a `vendor` plant, one byte of the served NumPy wheel, which must be refused in
    all three engines.
  - The JavaScript the page and worker load by `import` is a different case: `worker.mjs`, `provenance.mjs`,
    `hash.mjs`, `@noble/hashes`, `pyodide.mjs` and `pyodide.asm.mjs`. No page can check what runs it, so
    `verify_served` checks those from outside (F-72), as the worker's header says for Pyodide's half.
- **A test trap found on the way (2026-12-12).** `tests/web/test_assemble.py`'s "the committed reference is
  canonical JSON" read the working copy. In this fresh Windows worktree that copy has CR LF, since
  `core.autocrlf` rewrites LF on checkout, while git, and so the site, hold LF. The test now reads git's
  blob, and the contest reference gets the same test. E-TP-38 records the trap.

### Landing, and P7's review (2026-12-14)

- **S8-M-26 The state on resuming (measured 2026-12-14, 14:03Z).**
  - `origin/main` was still `2bae2aa`: nothing had merged in two days.
  - #162 (the guard) stood at `0e32892`: 31 checks, none failing or pending. All 12 review threads were
    resolved; CodeRabbit's last review, of `d440a4f`, had one finding, which `0e32892` fixes.
  - **#162 merged at 14:04:40Z as `729ea6b`**, its head matched by `--match-head-commit`.
- **#163 (P2 with P3, S8-D-02) opened at about 14:08Z**, after the full pre-PR set on its head `361e517`:
  - the four sealed checkers with `-I` and `sealed_add_only`: OK;
  - `scripts.verdict`: exit 0 in 74 s;
  - the bench's seven digests: unchanged;
  - `proof_map --check`: byte for byte, 8 files;
  - `gate_surface --write`: 898 rows, then `readme_gen` and `ledger_gen` (unchanged; 56 PASS, 0 FAIL, 12 SKIP of
    68);
  - `doc_truth`: 20 of 20, and `workflow_shape_truth`: pass;
  - ruff and `mypy --strict`: clean;
  - the guard, with `synapse_kernel.deviation1` added to its entries: 16 passed;
  - preservation: `15f381d03b8eebcc`.
  - Its browser suite in three engines, on the laptop: **27 of 27** (2026-12-12, 15:16:36 to 15:25:09Z): parity, the
    six plants then present, and the budget.
- **#163's first CI run: one red, and ten CodeRabbit findings, all of which held.** The red was the native job:
  `actions/checkout` clones one commit, so `tests/web/test_assemble.py` could not read the confirmatory commit
  `3c2756c`'s tree. The job now fetches the whole history, and the test keeps its full strength.
- **#164 (P4) opened at about 14:20Z** after the same pre-PR set (40 tests in 8 min 52 s: the guard and the
  contest suite). It adds a `contest` job to `kernel.yml`.
- **P7, the one independent review (2026-12-14, finished about 14:45Z).** One fresh-context subagent, read-only,
  capped at 30 calls (it used 26), checked A to F against the prompt's Section 7.
  - **Verdicts:**
    - parity: partly met, since no Linux CI run was recorded yet;
    - provenance: met on the parity page only;
    - budget: partly met, since the phone is open;
    - Play: partly met;
    - contest: met;
    - guard: partly met;
    - close: not met yet.
  - **Verified by the reviewer:** no unmerged code reads round 34714612's signature or the confirmatory archive,
    and the diff touches nothing frozen, sealed or blind-listed.
  - **Its 13 findings, each checked in code before acting, and what became of each:**
    1. The guard never ran in CI on a change to `synapse_web/`, `synapse_contest/` or `scripts/web/` alone (only
       `kernel.yml` ran it). **Fixed in #163:** `web.yml`'s native job runs it too.
    2. The test server counted only GET requests: a POST or a HEAD was answered 501, unseen.
       - **Fixed in #163:** every request is counted whatever its method, with its query string, and planted
         tests show it.
       - **In Play:** POST and HEAD plants are counted, and the engine's `fetch` refuses any method but GET.
    3. The vendor plant flipped a bit mid-wheel, which also breaks the zip's CRC, so the refusal did not show
       SRI. See S8-M-28.
    4. Play and the contest page did not show the commit their files were checked against. **Fixed** for Play
       on its branch; the contest page follows.
    5. Both byte plants appended bytes, so only the size check refused. **Fixed in #163:** the byte plant keeps
       the size, and the blob id refuses it.
    6. No test tied showing the advice to the draw. **Fixed on Play's branch:**
       - the coin is forced each way, and the advice column follows its lowest bit at every decision;
       - natively, with advice off none is computed.
    7. The sealed-sums list came from the manifest it guards. **Fixed in #163:**
       - `provenance.mjs` pins the four sums files and requires freeze W's and freeze C's;
       - the parity page shows each sums file's own SHA-256, to compare with its Bitcoin timestamp;
       - the comment says what that check cannot do.
    8. The counter was reset after "ready", which would erase a request fired at that moment. **Fixed on Play's
       branch:**
       - Play counts from before the page loads, with no reset;
       - up to "ready", each request is a GET of a distinct path with no query;
       - the game adds none.
    9. "Cold" did not include the imports the docstring said it did, and SYNAPSE runs after the rule in one
       worker. **Fixed in #163:** the definition and the page's label now say what is measured. The stronger
       bound holds: the whole first 13-day SYNAPSE replicate took 2.61 s in Chromium, 2.90 s in Firefox and
       2.50 s in WebKit (S8-M-17's own `replicate_seconds`). So no single day of it can have taken 3 s.
    10. The built-in `sum` named as a value (`map(sum, rows)`, `builtins.sum`) passed the guard. **Fixed in #163,**
        with plants.
    11. The contest's mismatch was shown only for a changed reference, never a changed computation, and the
        contest reference was not recomputed on Linux. **To fix** in the contest page's pull request.
    12. In WebKit nothing on the page checked the 16 vendored noble modules. Also, `verify_served` checked no
        response header, and fetched `_headers`, which Cloudflare Pages does not serve.
        - **Fixed in #163:** `verify_served` checks every page's and the worker script's headers against
          `_headers`, and no longer fetches it.
        - **The noble modules:** the worker is to verify them, in the contest page's pull request.
    13. The "real commit" assertion compared the page's commit with the manifest's, which the page already
        enforces. **Fixed in #163:** the clean site's commit must equal `git rev-parse HEAD`.
- **S8-M-28 F-77 measured: the worker's SRI refuses a changed wheel, in all three engines (2026-12-14).**
  - **The bit-flip plant, first.** In each engine the refusal's own detail, which Pyodide passes on, was a
    fetch failure, never an unpacking error:
    - Chromium: "Failed to fetch";
    - Firefox: "NetworkError when attempting to fetch resource.";
    - WebKit: "Load failed".
    The wheel was refused at the fetch, so the SRI hash refused it, not its broken CRC.
  - **The plant is now stronger** (`repack_with_comment`): the wheel repacked with an archive comment, a valid
    zip with the same files and other bytes, which only an SRI hash can refuse. Its test requires one of the
    three fetch failures and no unpacking error.
- **S8-M-29 `verify_served` against the local server, from outside the page (measured 2026-12-14, after
  `15ea416`):**
  - the clean site: exact, its headers included;
  - `plant-byte`: two problems (a test build; `repo/synapse_kernel/release/objective.py` is not the file at the
    commit);
  - `plant-vendor-manifest`: two problems (a test build; "manifest field 'vendor' is not what the lock ... pins").
- **F-78 Two browser suites on one port tested one build (measured 2026-12-14).**
  - The full-stack suite was running in the contest page's worktree on ports 8787 and 8797. Playwright's
    `reuseExistingServer`, true outside CI, reuses any server already on its port, whatever site it serves. So a
    second run in another worktree would have tested the first's build.
  - My own ad-hoc `verify_served` run on 8797 read that worktree's sites. Believing it my own, I then stopped the
    process holding the port. That process may have been serving the running suite, so its CSP-off tests may fail
    spuriously, and they are to be rerun.
  - **Fixed in #163:**
    - the browser tests never reuse a server, so a taken port fails loudly;
    - ad-hoc servers use free ports, checked first;
    - each server is stopped by its own process id (E-TP-41).

### Resuming: the state, two gaps, and G's size (2026-12-18)

- **S8-M-31 The state on resuming (measured 2026-12-18, 05:18 to 05:46Z).**
  - `git ls-remote origin refs/heads/main` gave `729ea6b`, as on 2026-12-14.
  - **Nothing had moved since 2026-12-14, 15:12Z.** The newest commit on any of the session's branches is
    `b70646a` (the contest check), at 15:10:20Z. The newest file write is that worktree's uncommitted
    `docs/state/GATE_SURFACE.md`, at 15:11:54Z (its modification time).
  - **#163** (`feat/browser-budget`): head `593cde4`, mergeable, 32 checks passed and 5 skipped
    (`gh pr view 163`).
    - Its checks include "Parity and provenance" in Chromium, Firefox and WebKit on `ubuntu-24.04`. **So parity
      now holds in Linux CI too.** That was P7's open point under parity.
    - One CodeRabbit thread is open, on `scripts/web/assemble.py:295`: parse the wheel archive in an isolated
      interpreter. The local commit `e5cb02e` answers it and is unpushed. Its parent is the pull request's head.
  - **#164** (`feat/contest-runner`): head `7e39938`, mergeable, 26 checks passed and 5 skipped. Four CodeRabbit
    threads are open, all from 2026-12-14, 15:10Z:
    - one Major: F-79;
    - three Minor: the package points to this record, which `main` does not hold; the command should run under
      `python -I` through a launcher; the guards other than the shock counts lack rejection tests.
  - **Play** (`feat/play`, `fd86476`) and **the contest check** (`feat/contest-check`, `b70646a`) have no upstream.
  - **The contest check's uncommitted work:** 85 lines in 8 files (`git diff --ignore-cr-at-eol --stat`):
    - the `noble` and `contest-computation` plants;
    - the worker's SRI fetch of the noble modules (F-76);
    - the page's build commit;
    - three tests;
    - CI's Linux recompute of the 120-day reference;
    - E-TP-42.

    These answer P7 findings 4, 11 and 12.
  - Preservation: `15f381d03b8eebcc`. Identity: `user.name` comes from the global file.
  - The CLI's active account was the owner's (`gh auth status`). Every call still passes the owner's token, per
    command.
  - **Tooling on disk:** Pyodide 314.0.8 with its NumPy 2.4.6 wheel; Playwright's Chromium, Firefox and WebKit;
    `web/node_modules` in each web worktree. No server listened on ports 87xx or 88xx.
- **S8-M-30 G's size (measured 2026-12-18, from `origin/main`'s tree; no signature read).**
  - `docs/truth/composition/power.json`: all ten cells have n_c = 200, the dry run's size, which parity already
    analyses in three engines.
  - The attempt's parts: 100 files, 6,501,815 bytes (`git ls-tree -r -l`). The whole archive is 315 files,
    12,598,430 bytes.
  - The frozen runner, `scripts/confirm/run.py`, imports three modules at its top that a browser may lack:
    `subprocess`, `urllib.request` and `concurrent.futures.ProcessPoolExecutor`. Pyodide has no
    `_multiprocessing` (snippet: Pyodide's notes on WebAssembly's limits). G starts with a probe that settles
    which imports fail.
- **F-79 The contest program never computes its one pre-registered statistic (reported by CodeRabbit on #164,
  2026-12-14T15:10Z; verified 2026-12-18).**
  - PREREG-1 section 8 (read): "Its one statistic, computed once after the last day: the mean daily paired cost
    difference with a 95% moving-block bootstrap interval, block 7 days, 10,000 resamples". The same sentence
    seeds its generator "as in section 7 from `"synapse/prereg-1/contest-bootstrap/" || sig` with the launch
    round's signature".
  - `git grep -c -i -E 'bootstrap|statistic|moving.block' origin/feat/contest-runner -- synapse_contest
    tests/contest` found nothing (exit 1; measured).
  - **Why it matters.** Session 12 publishes the runner's commit, which fixes its code. A statistic first
    written after the contest's days exist could be bent toward its result; one written now cannot.
  - **Why no check caught it.** Every test proves an output the code makes; none lists the outputs the sealed
    text names.
  - **The repair:** S8-D-05, and a test with one assertion per output that PREREG-1 section 8 and CONTEST-PROTOCOL
    sections 2 to 5 name.
- **F-80 The native contest command derives the seed from a round it never verifies (read 2026-12-18).**
  - `synapse_contest/run.py`'s `main()` reads the round file's `signature` and derives the seed from it
    unverified.
  - CONTEST-PROTOCOL section 5: "Fetch `R_L` from any relay ..., verify its signature, derive the seed, run the
    committed code".
  - The contest page verifies the round with noble (P5). The native path, which session 12 runs and anyone may
    run, did not. A wrong round would give a wrong seed, and every digest would still agree with that seed.
  - **The repair:** S8-D-06.
- **F-81 The map's figures are text; no font is measured (read 2026-12-18).**
  - `scripts/proof_map/render.py` imports only `hashlib`, `json`, `typing` and the map's own `words`.
  - It writes each SVG as a string, with `font-family="sans-serif"` (line 80), and measures no text.
  - So a browser can rebuild all eight map files byte for byte, the two figures included. The gate had expected
    to compare only the numbers. To be measured in G.
- **S8-M-32 The verdict, the bench and the map on `main` (measured 2026-12-18, 05:47 to 05:49Z).**
  - **How it ran:** as S8-M-04, on `729ea6b`. `git -c core.autocrlf=false archive 729ea6b | tar -x` into the
    session scratchpad, then from that folder with `PYTHONDONTWRITEBYTECODE=1` and the laptop's `.venv` (CPython
    3.11.15, NumPy 2.4.4). `git diff --stat f78914c 729ea6b -- packages/synapse_common` is empty, so the editable
    install's bytes are `main`'s.
  - `python -m scripts.verdict`: "VERDICT: PASS (exit 0) in 55.8 s on 12 logical CPUs, Windows, Python 3.11.15":
    - the orchestrator shard: 338 passed, 8 skipped;
    - sentinel+core: 336 passed, 18 skipped;
    - the E5 miniature: consensus 3.9073, tuned 2.5119, worse in 12 of 12;
    - the kernel Sentinel equals the consensus on 12 of 12;
    - both pins unchanged;
    - `orchestrator/tests/test_internal_only_routes.py` was left out (no `python-jose`, E-TP-03).
  - `python -m scripts.kernel.bench`: **all seven digests equal S7-M-44's** (scenario `92c52f4ef9a0dd09`; I1
    `b222aeca8d9fddd5`, `8408c832097e4fa1`, `edc844739e5d5789`; I2 `7aa87417303e8111`, `b496815faa973cf8`,
    `da366049425c3802`). A simulated day took 0.00292 s for I1 and 0.00284 s for I2.
  - `python -m scripts.proof_map --check`: "the map reproduces byte for byte: 8 files".

### Landing, continued (2026-12-18)

- **S8-M-33 #164's statistic and round check (measured 2026-12-18, 05:52 to 06:11Z).** On the laptop's `.venv`
  (CPython 3.11.15, NumPy 2.4.4):
  - **The contest's resample stream.** `statistic.GOLDEN_DIGEST` is the digest of
    `resample_days(analysis.GOLDEN_SEED, 120)`:
    `c2bdb5488e93f108aca4e99c350330433597d4118bb4c9e159c92a98b1798c50`. The matrix is 10,000 by 120, its days run
    from 0 to 119, and an independent construction from `Generator(PCG64)` gives the same matrix.
  - **The rehearsal's statistic.** This is round 34052212 with the stand-in commit: a rehearsal, never a contest
    result.
    - The estimate is -0.3319099362633163, with an interval from -0.7254738017265959 to 0.14734343244625406.
    - The seed is 740351101825013946.
    - The 120 days were revealed in 60.9 s, with 19 shocks.
    - `tests/contest/test_statistic.py` pins it bit for bit.
  - **The checks.**
    - `pytest tests/contest tests/kernel/test_exactness_closure.py`: 68 passed in 305.9 s.
    - ruff: clean. `mypy --strict --explicit-package-bases synapse_contest/`: no issues in 7 files.
    - The generated documents: `gate_surface --write` gave 864 rows, with the 4 rows of the contest job's two
      renamed steps changed. `readme_gen` and `ledger_gen` changed nothing. `doc_truth` matched 20 of 20 claims,
      and `workflow_shape_truth` passed.
    - The four sealed checkers under `-I`, and `sealed_add_only`, passed.
  - Pushed as `713f6ed` at 06:11Z.
- **F-82 A torch release turned six checks red on every pull request (measured 2026-12-18).**
  - **What failed.** #163's head `e5cb02e` was pushed at 05:52Z. Six of its checks failed: CI's unit tests and its
    uplift jobs, the metamorphic relations, and the verdict (runs 50235558062, 50235558065 and 50235558352). The
    same checks had passed on `593cde4` (2026-12-14). The push changed only `scripts/web/` and `tests/web/`.
  - **One cause.** Every failure is the same traceback:
    - `pyro/distributions/util.py:184` calls `torch.jit.script`;
    - the error is "module 'torch.jit' has no attribute 'script'";
    - the jobs had installed **torch 2.16.0**, first uploaded to PyPI at 2026-12-17T15:29:08Z (PyPI's JSON API);
    - the last green run (49317492615, 2026-12-14) had installed torch 2.15.0, with the same pyro-ppl 1.9.2.
  - **Why nothing stopped it.** The requirement files allowed `torch>=2.2.0,<3.0`. Several jobs install
    `agents/requirements-sprint3.txt` alone: the metamorphic job, the integration job and several gates. There
    torch arrives through pyro-ppl and sentence-transformers, with no cap at all.
  - **The repair: #165** (`fix/torch-below-2.16`, opened 06:09Z). It caps torch below 2.16 in the seven files that
    named torch, and adds the same cap to the Sprint 3 file (S8-D-09).
- **F-83 `main`'s nightly real-stack job has failed since 2026-12-14, because `ubuntu-latest` became Ubuntu 26.04
  (read 2026-12-18).**
  - **The job.** The integration workflow's "Real_Stack_Run - Console fidelity (Req 5)" runs only off pull
    requests (`if: github.event_name != 'pull_request'`). All four of its scheduled runs on `729ea6b` failed,
    from 2026-12-14 to 12-17.
  - **The logs.** The first and the last of those runs (49382175443 and 50034064035) both end at "Failed to
    install browsers", with "Playwright does not support chromium on ubuntu26.04-x64".
  - **What it means.** The runner image moved, and the frontend's Playwright did not. This is the `ubuntu-latest`
    evidence the plan meant to read for the operator's #132.
  - **Scope.** It is not this session's change, and it gates no pull request. It is named here, for #132.
- **Q6 The research, dispatched (2026-12-18).** One read-only research subagent, capped at 40 web calls. It writes
  a dated file in the session scratchpad, with every claim labelled. Its topics:
  - P32's comparison: Box2D's determinism, Random123's and JAX's counter-based generators, and
    reproducible-builds' independent rebuilds.
  - Session 9's offline design: self-hosting Pyodide, caching, worker patterns, SRI's reach, and a service worker.
  - Numerics: wasm SIMD in Pyodide's NumPy, and musl's libm.
  - Play's science (P36).
  - How commit-and-reveal designs with public beacons are presented elsewhere.
  - Künsch 1989, and the percentile interval (S8-D-05).

  Until I open the primary page myself, each finding stays "reported".

- **S8-M-34 Every guard of #164 is shown by its test (measured 2026-12-18, 06:13 to 06:20Z).**
  - **How it ran.** A scratch export of `713f6ed` (`git archive`, no line-end conversion), one fresh copy per
    mutant. One guard was removed from each copy, then only that guard's tests were run.
  - **Results.** Every mutant was caught:

    | Guard removed | Tests that failed |
    |---|---|
    | The engine's start of measurement | 2 |
    | The world's day count | 2 |
    | The shocks of one type | 1 |
    | The reveal's last day | 2 |
    | The round check (F-80) | 1 |
    | The statistic in `reveal()` (F-79) | 4 of `test_sealed_outputs.py`'s 12 |
- **S8-M-35 #165 merged; the cap restored the green environment (measured 2026-12-18).**
  - **The checks.** On #165's head `b6288fd`, 25 checks passed, 5 were skipped and none failed. Among those
    passing are the six that had failed: CI's unit tests, all uplift jobs, the metamorphic relations and the
    verdict.
  - **The environment.** The integration run installed torch 2.15.0 with pyro-ppl 1.9.2, so the cap, not an
    accident, made it green.
  - **The record of the eighth file.** A comment on #165 says that the second commit extends the cap to the
    Sprint 3 file, which makes eight files, not the seven the description counts. The description was not edited
    while CodeRabbit's checks ran.
  - **The merge.** #165 merged at 06:32:56Z as `d2bd820`. #163 merged `main` in (`b183ade`) and was pushed, so its
    CI runs again with the cap.
  - **#163's open thread** (`assemble.py`, the wheel parsed in an isolated interpreter) was answered and resolved.
    My first reply said its test plants a module beside the helper. It does not: it runs the helper under `-I` and
    checks the output. The reply was corrected within minutes, to say what the test does.
- **F-84 Pyodide's NumPy is built without BLAS, and native NumPy is not; nothing the browser runs depends on the
  difference (research reported 2026-12-18; the code measured the same day).**
  - **Reported.** The research subagent read the Pyodide recipe on its main branch: NumPy is built with
    `-Dallow-noblas=true`. Native NumPy wheels link OpenBLAS. So `np.dot`, `@`, `matmul`, `linalg` and similar
    calls may sum in a different order in the browser than on a laptop.
  - **Measured.** `git grep` finds none of `@`, `dot`, `matmul`, `vdot`, `inner`, `outer`, `tensordot`, `einsum`,
    `linalg` or `kron` in any of these:
    - `synapse_kernel`, `synapse_web` and `synapse_contest`;
    - `scripts/web`, `scripts/proof_map` and `scripts/confirm`;
    - `synapse_beacon`.

    The only match was a docstring naming `@noble/curves`. So the hazard is latent, not live, and parity's equal
    digests stand.
  - **The gate it calls for.** Extend the exactness guard to refuse these calls in new code, shown failing on a
    plant (G, which adds the map's code to the guard's scan).
- **F-85 Safari's import-map integrity is unmeasured; the measurement is of Playwright's WebKit (read
  2026-12-18).**
  - **What MDN says.** MDN's browser-compatibility data lists `script/type/importmap/integrity` as supported in
    Chrome 127, Firefox 138 and Safari 18. This is the main branch's `html/elements/script.json`, fetched
    2026-12-18: 52,127 bytes, sha256 `172d449f1a6d304d...`.
  - **What was measured.** S8-M-22 measured WebKit 27.2 as Playwright ships it, on Windows and on Linux. That
    build loads a module whose bytes differ from the map's hash. Those builds are not Safari.
  - **What changes.** E-TP-42 and the comments that cite it now name Playwright's WebKit and say that Safari is
    unmeasured. This is in the contest check's branch.
  - **Why it matters.** The worker's SRI fetch (F-76) refuses a changed module in every engine, so the page is
    safe either way. Only the claim about Safari was too broad.
- **Q6's findings, as reported (each stays "reported" until I open its primary page; those a verdict rests on are
  checked in the close).**
  - **Box2D v3 is the closest comparator for P32** (Catto, 2024-08-27). It hashes all body transforms in one
    scenario and compares the hash across MSVC, Clang and GCC, on x64 and ARM, in CI. That needs
    `-ffp-contract=off`, no fast math, and its own `atan2f`. No table of results is published.
  - **Reproducible builds** promise the same bits only from the same declared toolchain. JAX's identity across
    devices is a row in a table. Random123 checks integer outputs. None claims equal floats across different
    builds.
  - **WebAssembly is deterministic** except for NaN bits, relaxed SIMD, threads, resource limits and the host. So
    three browsers agreeing on one `.wasm` is expected. **The stronger evidence is the browser agreeing with native
    Windows and Linux.**
  - **libm.** Gladman, Innocente, Mather, Ozaki and Zimmermann (August 2026) find that none of glibc 2.44,
    musl 1.2.6 or MSVC 2026 is correctly rounded for `exp`, `log`, `pow` or `sin`. This is why the kernel avoids
    libm (to be checked against the PDF's rendered table).
  - **The statistic.** The percentile interval with the moving-block bootstrap is first-order accurate. Lee and
    Lai (2008) find block intervals beat the normal approximation only with studentization. A blockwise BCa exists
    (Götze and Künsch 1996, a search snippet). So the defensible wording is the one S8-D-05 and
    `statistic.py` use: section 7's BCa takes its acceleration from a jackknife over independent values. It is
    not "BCa is invalid for dependent data".
  - **Künsch 1989** is confirmed as Annals of Statistics 17(3):1217-1241 (a search snippet).
  - **Play's science** (P36): pull-to-center (Schweitzer and Cachon 2000), demand chasing (Bostian, Holt and
    Smith 2008), and algorithm aversion after seeing a rule err (Dietvorst, Simmons and Massey 2015). The three
    arXiv papers (2209.01874, 2607.00420 and 2602.12631) study people working with algorithms, not against them.
  - The file is in the session scratchpad, with each claim's URL and label.

- **S8-M-36 G's probe: the whole map rebuilds byte for byte under Pyodide (measured 2026-12-18, 06:55 to 07:12Z).**
  - **How it ran.** Node 24.11.0 ran the vendored Pyodide 314.0.8 (CPython 3.14.2) with its NumPy 2.4.6 wheel,
    offline, over a `git archive` export of `origin/main` (`d2bd820`). The scripts are in the scratchpad, and nothing
    is committed.
  - **Imports.** Every module the map needs imports under Pyodide:
    - `scripts.confirm.run`, with its `concurrent.futures.ProcessPoolExecutor`, `subprocess` and `urllib.request`;
    - `multiprocessing`, `platform` and `sysconfig`;
    - `scripts.challengers.isolate` and `scripts.challengers.child`;
    - `scripts.proof_map`'s `words`, `render`, `recompute` and `__main__`.

    Pyodide lacks `_multiprocessing` (snippet), but importing did not need it. No stub is needed.
  - **The recompute.** The frozen `analyse_world` ran both worlds from the attempt's 100 committed parts, in 12.4 s
    and 13.6 s.
    - Against the committed results, **one field differs in each world: `analysis/numpy`**, the NumPy version
      the analysis records. It is "2.4.6" here and "2.4.4" in the committed results.
    - **Every number is equal, bit for bit.**
  - **The files.** The substitutions:
    - the numpy field is named, not skipped: the recomputed value must be the browser's own NumPy, and the
      committed one the runner's 2.4.4;
    - the round's signature is verified by the page's noble verifier instead (S8-D-07).

    With them, **all eight map files equal the committed ones, byte for byte, the two SVG figures included** (F-81
    confirmed):

    | File | Bytes |
    |---|---|
    | `MAP.md` | 16,638 |
    | `PROOF.md` | 11,821 |
    | `map.json` | 65,951 |
    | `per-item-W.csv` | 118,433 |
    | `per-item-W-d1.csv` | 117,405 |
    | `figures/forest-W.svg` | 3,188 |
    | `figures/forest-W-d1.svg` | 3,193 |
    | `SHA256SUMS-MAP` | 565 |

    The build took 26.7 s. Natively, on the laptop, `scripts.proof_map.__main__.build()` takes 24.9 s.
  - **What the build opens.** An audit hook on `open`, run natively, lists:
    - 23 data files;
    - the 100 parts;
    - 52 Python files. Four of these are read only to be hashed: `docs/truth/sealed/check_deviation_1.py`,
      `scripts/kernel/deviation_1.py` and two tests under `tests/kernel/release/`.

    That list is G's file group.
  - **The boundary.** The probe reads the attempt's committed signature, as G's sanctioned recompute does (pause
    3's exception), and uses it only inside the map's own recompute.

- **S8-M-37 #163 merged; the contest page in three engines; G built and pending (measured 2026-12-18).**
  - **#163** merged at 2026-12-18T07:12:00Z as `21c9b42`. Its head `b183ade` contains `main` `d2bd820`. 32 checks passed,
    none failed and 5 were skipped. All 11 review threads are resolved, and CodeRabbit passed.
  - **The contest page** (`feat/contest-check`, `5a93be3`, local): 24 of 24 browser tests passed in Chromium,
    Firefox and WebKit in 14.9 min, the statistic plant included.
  - **G** is built locally on `feat/proof-in-browser` (worktree `s8-proof`, work-in-progress commits, unpushed),
    stacked on the contest check:
    - `synapse_web/proofmap.py` mirrors the map's build with the two named substitutions;
      `synapse_web/jsondiff.py` holds the difference finder both pages use;
    - the page `web/proof/` uses the contest page's import map, byte for byte, so one CSP hash covers both;
    - its group has 212 files and 17.0 MB, and the engine has a `proofmap` module with actions `head` and
      `map`;
    - two plants: `proof-part`, one cost one unit in the last place off, which natively is refused in
      `analysis`, `parts` and `rows`; and `proof-map`, MAP.md saying C1 fails on W.
  - **The guard:**
    - **New entries:** `synapse_web.proofmap`, `scripts.proof_map.__main__`, `scripts.confirm.run` and
      `scripts.challengers.measure`.
    - **Six frozen sites allowlisted:**
      - `run.py` lines 703, 704 and 728 sum integers. All 8,000 summed counts in the attempt's and the dry
        run's parts are `int`, and a test asserts it.
      - `measure.py` lines 38, 290 and 291 sit in functions the map never calls. Its only call into that
        module is `code_digest`, traced by a profile in a fresh `-I` interpreter.
    - **F-84's rule:** `@`, `dot`, `vdot`, `inner`, `matmul`, `tensordot`, `einsum` and `linalg` are refused
      on any scanned module. It catches all 15 planted forms, passes the exact elementwise ones, and finds
      none in the browser's code.
    - **Results:** the guard's 19 tests pass, and `tests/web/test_proofmap.py` and `test_groups.py` pass
      (10 tests, 40 s). The native mirror rebuilds all eight files byte for byte, and round 34714612's
      signature verifies with `synapse_beacon`.
  - **Still to do for G:**
    - the three-engine run of `web/tests/proof.spec.mjs`, started at about 07:50Z with its log in the session
      scratchpad (`g/proof-3engines.log`);
    - proper commits in place of the work-in-progress ones;
    - `web.yml`, then the PR.

- **F-86 The blind words' sums list a file that changes by design after the round. The page's provenance check
  refused it (measured 2026-12-18).**
  - **What happened.** The proof page's first three-engine run, begun at about 07:50Z, failed in every engine
    before any computation. Provenance refused `docs/truth/proof/map-inputs.json`. Its SHA-256, `99cf116f...`, is
    not the `6cdd461c...` that `docs/truth/proof/SHA256SUMS-BLIND` seals.
  - **Why (read).** `SHA256SUMS-BLIND` was stamped before the round, and it is not a freeze.
    - Its writer's description, in `scripts/attempt_ops/blind_sums.py`, names two listed files that "change by
      design after the round": `map-inputs.json`, to point at the attempt, and `session-07.md`.
    - The inputs changed at `585c785` (2026-12-11) to point at the attempt, as designed.
    - Check 4 held every listed file a page loads to its line.
    - The parity, Play and contest pages load neither file, so the case first arose with G.
  - **The fix:** S8-D-10.
  - **The gate.**
    - CLAUDE.md E-TP-44.
    - A test pins the page's exception list to the two files the writer names, and checks both are listed.
    - A new plant, `proof-blind`, makes `sentences.json` one byte longer, with its manifest rebuilt. The page
      must still refuse it by the list.
- **S8-M-38 G passes in three engines once F-86 is fixed (measured 2026-12-18).**
  - **The browser run.** `web/tests/proof.spec.mjs` passed 15 of 15 in Chromium, Firefox and WebKit, from 13:50 to
    13:53Z. The test sites were assembled from `ca1eef8` and served on port 8851. Each case and what it showed:

    | Case | What it showed |
    |---|---|
    | The clean site | Round 34714612 verified; both seeds derived in JavaScript and in Python; all eight map files equal byte for byte; C1 holds. The inputs are shown as changed by design and bound to the sealed attempt record. |
    | `plant-proof-part` | The committed results are refused at the first difference: `/analysis/cells/L/ablations/surge_today@P/surge/low90: -1.1368683772161603e-15 here, 0.0 in the reference`. |
    | `plant-proof-map` | `MAP.md` differs; the other seven files are equal. |
    | `plant-proof-blind` (new) | Refused, naming `sentences.json` and the line in `SHA256SUMS-BLIND`. |
    | `plant-byte` | Refused before anything runs. |

  - **The page's timings.** `seconds_page` runs from navigation to the verdict. `seconds_rebuild` is the map's
    rebuild and comparison inside Pyodide; it leaves out the BLS check, which the page does in JavaScript.

    | Engine | `seconds_page` | `seconds_rebuild` |
    |---|---|---|
    | Chromium | 21.5 s | 10.5 s |
    | Firefox | 20.8 s | 13.9 s |
    | WebKit | 13.9 s | 9.2 s |

  - **Native.** `tests/web/test_proofmap.py` and `test_groups.py` passed 14 tests in 47.9 s. The measured fixture
    now runs the worker's order: the boot check, then `head`, then the map, all under the audit hook. So the page's
    group is shown to hold every file `head` opens, the attempt record among them.
- **S8-M-39 #164 is synced with `main`, and CodeRabbit's last two findings are fixed (measured 2026-12-18).**
  - **The merge.** `origin/main` (`21c9b42`) is merged into `feat/contest-runner` as `65f9913`. Three conflicts,
    each resolved as a union:
    - CLAUDE.md: `main`'s E-TP-36 to E-TP-41, then this branch's E-TP-43;
    - the guard's `ENTRIES`: both `synapse_kernel.deviation1` and `synapse_beacon`;
    - `GATE_SURFACE.md`: regenerated (909 rows), not merged by hand.

    The four sealed checkers and `sealed_add_only` pass. `tests/contest` and the guard passed 69 tests in 584 s.
  - **CodeRabbit's two new threads** (2026-12-18T06:20Z), each checked in code:
    - **The round's range** (Minor, confirmed). With a valid signature, `checked_round` accepted round -1, 0 or
      2**64. The verifier's 8-byte encoding then raised `OverflowError`, which escaped the `ValueError` contract
      and the command's refusal.
      - **Fix (`e8b64b6`):** a round outside 1 to 2**64 - 1 is refused as "not a drand round".
      - **Test:** the new assertions fail with `OverflowError` when the check is removed (measured) and pass with
        it.
    - **The action pins** (Minor). The contest job's checkout and setup-python are now pinned by SHA, the same
      pins `web.yml` uses on `main`.
  - **Status.** Both threads are answered and resolved, and `e8b64b6` is pushed. The contest and guard tests
    passed 29 in 126 s after the fix; CI is running.

- **S8-M-40 #164's third finding, and its merge (measured 2026-12-18).**
  - **The finding.** CodeRabbit (14:17Z) found that a round of `1e309` made `int()` raise `OverflowError`, past
    `checked_round`'s contract.
  - **Measured at `e8b64b6`, on an export.** The problem was wider:
    - infinity raised `OverflowError`;
    - `34052212.5` was accepted as round 34052212;
    - `"34052212"` was accepted as that round;
    - `true` was refused only because round 1's signature does not verify.
  - **The fix (`c0c4826`).** A round must be a JSON integer, an `int` and not a `bool`, or it is "not a drand
    round". The test covers all four values and fails when the check is removed.
  - **The merge.**
    - The thread was answered and resolved.
    - #164 merged at 2026-12-18T14:42:38Z as `6012d7b`.
    - Its head `c0c4826` contained `main` `21c9b42`.
    - 32 checks passed, none failed and 5 were skipped. CodeRabbit passed, and no thread was left open.
  - **A slip on the way (no effect).** My first merge command carried a mistyped full commit id. GitHub refused
    it ("Head branch was modified"), and nothing changed. I retried with the id read from git.
- **F-87 The test server's listen backlog refused a page's burst of fetches (measured 2026-12-18).**
  - **What failed.** Play's first three-engine run since resuming had 20 passed and 1 failed. In Chromium, the
    CSP-off test's page stopped at "Checked 70 of 71 files" with "Failed to fetch".
  - **What the trace shows.** `GET .../repo/synapse_kernel/release/objective.py` failed with
    `net::ERR_CONNECTION_REFUSED` after 69 ms, while the requests before and after it returned 200.
  - **The cause, measured.** `scripts/web/serve.py` used `http.server.ThreadingHTTPServer`, whose listen backlog
    is `socketserver`'s default of 5. With the server bound but nothing accepting, 35 of 40 connections were
    refused at 5, and none at 128. A loaded Windows laptop is slow to accept, and a page checks dozens of files
    at once.
  - **Fixed on Play's branch (`4d68544`).** `serve.Server` sets a backlog of 128 for the site, control and foreign
    servers. Its test holds 40 unaccepted connections and fails at the default.
  - **Why it matters beyond the flake.** A browser test that fails for the server's sake would have been read as
    Play failing.
- **S8-M-41 Play in three engines, after F-87 (measured 2026-12-18, 14:35:05 to 14:41:43Z).**
  - `web/tests/play.spec.mjs` passed 21 of 21 in Chromium, Firefox and WebKit. The sites were assembled from
    `4d68544` and served on port 8861.
  - Among them, WebKit's CSP-off test passed. F-78's stray server had spoiled it.
  - Natively, `tests/web` and the guard passed 58 and skipped 2, at `cc1638b` (Play with `main` merged).
  - Play's pull request is #166.
- **S8-M-42 The budget on a second named machine: GitHub's `ubuntu-24.04` runner (measured 2026-12-18).**
  - **Source.** `main`'s own `web.yml` run after #163 merged: run 50246130101, push of `21c9b42`, 07:12Z. Its
    three `web-timings-*` artifacts are 810 to 868 bytes each, downloaded 2026-12-18.
  - **The JSON files' SHA-256:**
    - Chromium: `fefc78c50f40373e...`;
    - Firefox: `717fe6d8d8c53996...`;
    - WebKit: `2789c785751bed76...`.
  - **The runner.** It reports 4 hardware threads. The user-agent strings name Windows and macOS because
    Playwright's desktop presets set them; the host is Linux.

    | | Chromium 160 | Firefox 162 | WebKit 27.2 |
    |---|---|---|---|
    | First load to ready | 2.88 s | 4.69 s | 3.94 s |
    | Bytes transferred | 22,744,817 | 22,745,447 | 22,744,817 |
    | The rule, one day: cold / warm | 0.0070 / 0.0055 s | 0.0138 / 0.0134 s | 0.0123 / 0.0079 s |
    | SYNAPSE, one day: cold / warm | 0.189 / 0.186 s | 0.275 / 0.273 s | 0.234 / 0.227 s |
    | SYNAPSE's whole first replicate, 13 days | 2.46 s | 3.57 s | 3.04 s |
    | WebAssembly heap | 113 MB | 113 MB | 113 MB |

  - **So** a simulated day takes at most 0.275 s on the runner too, about eleven times inside the 3 s budget.
- **S8-M-43 The research's verdict-bearing claims, opened myself (checked 2026-12-18).**
  - **Box2D (P32's comparator).** Checked at `box2d.org/posts/2024/08/determinism/`, dated Aug 27, 2024.
    - **The method.** Box2D runs a determinism test, "Falling Hinges", in GitHub Actions on every pull request,
      on MSVC, Clang and GCC, on x64 and ARM.
    - **What must match.** Two numbers: the steps until every body sleeps, and a hash of all the bodies'
      transforms.
    - **A video** shows an Apple M2 giving the same result as an AMD Ryzen.
    - **Its traps.** Fast-math and FMA are disabled. `atan2f` is replaced, because it differed across platforms.
  - **Lee and Lai (2008), arXiv:0804.4361.** Checked: the abstract says a block bootstrap interval can beat the
    normal approximation "only with non-trivial Studentization". So the contest's percentile interval is
    first-order only. The final account says so.
  - **Götze and Künsch (1996).** Not checked: Project Euclid showed a CAPTCHA, which this session does not
    complete. The claim that they adapt BCa to dependent data stays reported, from a search snippet.
  - **This changes no wording.** `synapse_contest/statistic.py` already says only that section 7's BCa
    "assumes independent values". It does not say BCa cannot work for dependent data.

- **S8-M-44 Play's review: CodeRabbit's three findings, each held, each shown failing first (measured
  2026-12-18).**
  - **The review.** CodeRabbit reviewed #166 at `cc1638b` at 14:56:49Z (reported), with three Minor findings.
    Each was checked in the code before anything changed, and each held:
    1. **A quantity was truncated before it was checked.** `play.handle` converted each quantity with `int()`
       before `Game.submit` saw it, so 2.5 was recorded as 2 and `true` as 1 on the worker's path. The
       documented `ValueError` never fired there.
    2. **A null method passed the GET-only guard.** The engine's fetch guard read `init.method ?? 'GET'`, so a
       null method counted as absent, while fetch sends it as the method "null".
    3. **A tie read as a win.** A visitor who tied the better store was told "You lost less money than both".
  - **The tests came first,** in `73b7b0e`, with the sites built from that commit:
    - natively, `handle` was driven with 2.5, true, "3", null, NaN and Infinity, and failed with "DID NOT
      RAISE";
    - in Chromium, the planted null-method fetch of a listed file was **sent** ("Received string: "sent"");
    - the summary test failed, because the module did not exist yet. In Node, the old rule called
      (10, 10, 12) a win and (10.004, 12, 10) "0.00 more", against a table that shows 10.00 and 10.00.
  - **The fixes,** in `b0cd691`:
    - `handle` passes each quantity through unchanged, and `submit` refuses anything but a whole number from 0
      to 10,000;
    - the guard treats only an absent method as GET, and handles a null `init`;
    - `web/play/summary.mjs` compares the cents the table shows.
  - **After the fixes, measured at `b0cd691`.**
    - In the browser, every test on the branch passed, 51 of 51, in Chromium 160, Firefox 162 and WebKit 27.2:
      the budget, parity and Play. The run took 10.3 min, 15:03:48 to 15:14:08Z, on port 8901.
    - Natively, `tests/web` and the guard passed 59 and skipped 2.
  - **The threads.** Each was answered with its evidence and resolved, and a PR comment summed up the fixes.
  - **CodeRabbit's second review** (15:22:34Z, on `b0cd691`) opened no thread. Its body asked for two things:
    - **The repository's canonical JSON in the new tests.** Held, against CLAUDE.md's rule for all JSON. In
      `e14c6b1`, all four calls go through one helper, and NaN and infinity stay allowed because the tests send
      them on purpose. The same commit types the test log's two lists. `mypy --strict` had found two errors
      there, both already present before the change. It is now clean on `synapse_web` and `tests/web`.
    - **A lowercase title.** Its pre-merge "Title Convention" check failed on "Play - run the store yourself".
      The title became "run the store yourself in Play, ...", which keeps Play's capital as a name.
- **F-88 Copying an object of a frozen class made the run-time check refuse a clean kernel (measured
  2026-12-18).**
  - **What failed.** On G's branch, after it merged Play, `tests/web` and the guard had 1 failed, 83 passed and 2
    skipped. `test_proofmap.py`'s refusal test failed with "synapse_kernel.release.incumbent.Incumbent.__slotnames__
    was added in memory after import".
  - **The cause, measured.**
    - Copying or pickling an object makes `copyreg._slotnames` cache its class's slot names in `__slotnames__`. On
      a class with no slots the cache is an empty list (CPython 3.11.15).
    - Play's advice deep-copies the incumbent (`play.snapshot`). One `Game.state()` added two caches:
      `Incumbent.__slotnames__` and `IncumbentTables.__slotnames__`.
    - In a fresh `-I` interpreter, one `copy.deepcopy(object.__new__(Incumbent))` reproduces it.
    - Freeze W's run-time check lists every member of every frozen class, dunders included, so the cache reads as
      a binding added after import. The frozen `integrity.assert_frozen` refuses it on 3.11 too.
  - **Why it stayed hidden.**
    - In the browser, each page has a worker of its own, and Play's runs the check only at boot, before anything
      is copied.
    - Natively, pytest runs `test_parity.py` before `test_play.py`, in alphabetical order. So no re-check followed
      Play until G's `test_proofmap.py`.
  - **The fix (G's branch, `ff61791`).**
    - `synapse_web.frozen` accepts an added `__slotnames__` only when it is a list of plain `str`, equal to what
      `copyreg` computes for that class by its own walk. Anything else is refused.
    - `integrity.py` is frozen and unchanged.
  - **The tests, each shown failing first:**
    - the real cache is accepted (this failed against the old check);
    - four planted values are refused;
    - `slot_names` equals `copyreg._slotnames` on five shapes of `__slots__`, and does not write the cache;
    - a `str` subclass that lies about equality is refused (this failed with the `str` guard removed).

    Then `tests/web` and the guard passed 91 and skipped 2. CLAUDE.md gains E-TP-45.
  - **Why it matters.** A check that refuses a clean kernel teaches people to ignore its refusals. Accepting the
    cache by name alone would let any value through under that name. A cache equal to what Python computes leaves
    the kernel behaving as it did without one (inferred: `copyreg` returns the cached list in place of computing
    the same one).

### Research (Q6, 2026-12-18): what it found

One general-purpose subagent, read-only and capped at 40 web calls (it used 40), wrote a dated, labelled file in
the session scratchpad. That file is not durable, so what matters is kept here. In this subsection **reported**
means the subagent opened the page; a snippet is labelled. The claims a verdict rests on were opened by the main
session (S8-M-43, **checked**).

- **Parity's reference points (P32).**
  - **Box2D v3:** one scenario, two values per run, compared across MSVC, Clang and GCC on x64 and ARM in CI on
    every pull request. No table of results is published (checked, S8-M-43).
  - **Random123:** identity is claimed for the integer output of a (counter, key) pair only, checked by
    known-answer tests on each platform. Its float conversions are outside the claim (reported, the library's
    docs, version 1.09).
  - **JAX:** a table ticks "identical across CPU/GPU/TPU" for Threefry and Philox, and names no demonstration
    (reported, `jax.random`'s docs).
  - **Reproducible builds:** identity for the same declared toolchain, with the environment perturbed. Debian's
    pairs share the architecture and the CPU type (reported, reproducible-builds.org and Debian's test pages,
    the latter updated 2026-12-18).
  - **So** SYNAPSE's parity is Box2D's kind of claim. It hashes more scenarios and publishes its digests, and it
    covers one instruction set (inferred).
- **Offline Pyodide, for session 9.**
  - **Self-hosting:** the core files and `pyodide-lock.json`, plus the wheels used. Any host with the WebAssembly
    MIME type and CORS headers works (reported, pyodide.org's deploy page).
  - **Wheel integrity:** `loadPackage`'s `checkIntegrity` defaults to true and checks the lock's sha256
    (reported, the JS API page).
  - **SRI's reach:** `<script>`, `modulepreload` and `fetch()`'s `integrity` option (reported, MDN, modified
    2026-04-14). caniuse lists import-map integrity for Chrome 127+, Firefox 138+ and Safari 18.0+ (reported,
    usage data of November 2026). Session 8 measured that WebKit 27.2, as Playwright ships it, does not enforce
    import-map integrity (F-76).
  - **Service workers:** inside one, a `fetch()` with an integrity option fails unless the hashes match
    (reported, F. Braun, 2017-03-25). Whether a page's SRI is checked again against a response its service worker
    supplies from its cache is **unknown**. The Fetch standard's main fetch and WPT's SRI tests would settle it.
    A design that does not depend on the answer is to hash every cached file in the page's own code before using
    it (inferred).
  - **Compiled WebAssembly:** V8 caches it only after streaming compilation, for modules of at least 128 kB,
    keyed by URL (reported, v8.dev, 2019-06-17).
- **Numerics.**
  - **No BLAS in the browser:** Pyodide's NumPy recipe on `pyodide-recipes`' `main` builds with
    `-Dallow-noblas=true` and sets no `-msimd128` (reported). Its cross file was not read, and `main` may differ
    from 314.0.8's build. Native NumPy links a BLAS, so `@`, `dot` and `linalg` can differ between the two by
    construction. F-84's rule in the guard refuses them.
  - **WebAssembly:** it allows nondeterminism only in a few listed places, NaN bits and relaxed SIMD among them
    (reported, its design repository's `Nondeterminism.md`). So engines that run the same binary are expected to
    agree. Agreement with native code is the stronger evidence.
  - **libm:** exp, log, pow and sin differ below one ulp among glibc 2.44, musl 1.2.6 and Microsoft's library
    (reported, Gladman, Innocente, Mather, Ozaki and Zimmermann, August 2026, Table 3, read from the PDF's text
    layer). Keeping libm out of the decision path is what makes parity possible (inferred).
- **Play's science (P36).**
  - **Pull to center:** players order toward mean demand, so a tuned rule should usually win (snippets:
    Schweitzer and Cachon 2000, Management Science 46(3); Bostian, Holt and Smith 2008, MSOM 10(4)).
  - **Algorithm aversion:** seeing an algorithm err lowers trust in it (snippet: Dietvorst, Simmons and Massey
    2015, JEP: General 144(1)). So Play reports the rule's errors and the player's in the same way.
  - **The 2020 *Decision Support Systems* study is found:** Feng and Gao, "Is optimal recommendation the best? A
    laboratory investigation under the newsvendor problem", DSS 131 (2020) 113251. Showing the optimal order
    reduces the pull to center but does not remove it (snippet).
  - **Humans with algorithms, not against a rule:** the three arXiv papers read at the gate (2209.01874,
    2607.00420 and 2602.12631) all study the first. So Play is a baseline for the player, not evidence about
    collaboration (inferred).
- **Commit and reveal, as practised.**
  - **drand's quicknet:** its launch post (2023-10-16) gives the chain hash, genesis 1692803367, a 3-second
    period and the scheme `bls-unchained-g1-rfc9380` (reported).
  - **NIST's beacon** signs and hash-chains its pulses (reported).
  - **Colorado's risk-limiting audits** set their seed by rolling 20 ten-sided dice at a public meeting
    (snippet).
  - **What a reader must check:** that the commitment precedes the round, that the signature verifies, that the
    seed follows from it, and that the digests reproduce (inferred). CONTEST-PROTOCOL section 5 asks exactly
    these.
- **The contest's statistic.**
  - **Künsch (1989)** is confirmed as the citation for moving blocks (reported).
  - **The percentile interval is first-order only** (Lee and Lai 2008, checked).
  - **Why 7:** a block of 7 days holds each weekday once, a reason the general block-length rates do not give
    (inferred). A sensitivity interval at 14 days was suggested (reported). Being outside the sealed text, it
    would be reported only as exploratory.


### Landing, continued (2026-12-18 evening to 2026-12-20)

- **F-89 Every page loaded every other page's Python, so any page could refuse on code it never runs (reported
  by CodeRabbit 2026-12-18; measured).**
  - **The finding.** CodeRabbit's third review of #166 raised an architecture finding, minor: the parity page's
    group selected every file under `synapse_web`, which now held `play.py`. So a mismatched `play.py` would stop
    the parity check.
  - **Measured, it was wider.** I measured with the group test's own import closure:
    - on Play's branch, the parity group held `budget.py` and `play.py`;
    - the store group (budget and Play) held `parity.py` and five contest modules it never imports;
    - by G's branch, the parity group held five other pages' modules: `budget`, `contest`, `jsondiff`, `play`
      and `proofmap`.

    Each new page widened every group.
  - **Why it matters.** A page refuses to boot when any file of its group is missing or differs. So a page that
    depends on code it never runs can be stopped by a stale or partial deploy of another page. It then reports
    that no check ran, although its own inputs were intact.
  - **Narrowing costs nothing.**
    - Provenance recomputes each tree id from its entries, so loading fewer files weakens no check.
    - The kernel's whole tree stays loaded on purpose, because the page shows its tree id.
    - Every file a sealed list names stays, as data for the run-time checks. The challenger, confirm and map
      scripts G loads are all on freeze C's list or the blind list.
  - **The fix (Play's branch, `df4a5a1`).**
    - `assemble.PYTHON` lists each group's Python: `synapse_web.boot`, which the worker runs first on every page;
      the page's entry modules; and every module those can import.
    - `tests/web/test_groups.py` holds each list equal to that closure in both directions, and every group must
      declare its entry modules.
    - Both new tests failed before the fix.
    - The contest check and G declare their own lists.
  - **The test caught the next mistake at once.** When the contest check merged Play's fix, its contest group,
    built on the store group, lacked `contest.py` and four contest modules. The test named all five before any
    browser ran.
- **F-90 Play's exchange between page and worker was not safe to repeat (reported by CodeRabbit 2026-12-18T15:58Z;
  measured red 2026-12-19).**
  - **The symptom.** CodeRabbit's fourth review of #166 rated it trivial: after a failure, the visitor could be
    refused, or have an order counted twice.
  - **Reproduced first.** Commit `14e6105` adds five tests, run on the code as it stood.
    - Natively, all four new tests failed:
      - the rollback test recorded `[{65: 2, 93: 2}]`;
      - the resend was refused, "product 65 does not take orders now";
      - the last resend was refused, "every decision is made";
      - an order without a number was not refused.
    - In Chromium, a lost answer was planted after the worker acted. The retry was refused, "product 65 does not
      take orders now": the worker tried to record decision 1's order again, at decision 2.
  - **Cause (proven by switching it on and off with the same tests).** Two things had to be true together.
    1. `Game.submit` recorded before computing the next state, so it was not atomic.
    2. A request carried no identity, so a retry could not be told from a new order.

    The page's only recovery was to submit again.
  - **Why it was made.** The worker runs on the same computer, so the exchange was designed as if it could not
    fail, and failure was never specified.
  - **Why it survived.** Every test exercised a successful game or a refused input. None let the worker act and
    then lost its answer.
  - **Why no one saw it.** P7 and CodeRabbit's earlier rounds read inputs and outputs, not what a repeated
    request does.
  - **The class, searched.** Play's game is the only state any page's worker keeps:
    - the contest worker computes each request afresh from its inputs, so `check(upto)` is idempotent by
      construction;
    - parity and the budget keep no state;
    - the proof page's two requests, `head` and `map`, are computed afresh too (read on G, 2026-12-19).
  - **Fix, at the level of design (`ac5e287`).**
    - An order is recorded all or nothing.
    - Every order names its decision by number, and the worker refuses one that does not.
    - A resend of the last order, with the same quantities, gets the current state and records nothing.
    - After the last decision, a resend brings back the end, so the results can be asked for again.
    - Other quantities under that number, or any other number, are refused, so nothing is silently dropped.
    - The page sends the number on screen, and clears a stale error once a retry succeeds.
    - Reloading starts a new game, by design: nothing is kept outside the worker's memory.
  - **The guard.**
    - The five tests: the four native ones, plus the browser test that plants a lost answer at the message
      boundary in three engines, at decision 1 and at the results.
    - The browser test checks the exact sequence of requests: submit 1, 1, 2, 3, 4, results, submit 4,
      results.
  - **A first fix that treated the symptom, replaced before any commit.** My first change kept the worker's
    rollback and added a page-side flag, `turn.mjs`, so that after the last order a retry would ask only for the
    results. It covered the two failure paths the review named. It did not cover an answer lost in transport after
    the worker had recorded, because the page still could not tell the worker which order it was resending. Naming
    each order by its decision makes every retry safe, wherever the failure happened, with no state in the page.
    The flag and its browser test were deleted unrun. The rollback and its native test were kept.
  - **Considered and not pursued.**
    - A timeout on the page's calls. No hang has been observed, and any fixed limit would be arbitrary while the
      phone's speed is unknown (S8-D-04).
    - Re-enabling Start after a failed `new`. Reloading already recovers, since nothing was recorded.
- **S8-M-45 How failures are best investigated, and where this session's practice already stands (read
  2026-12-19, for the operator's mandate of that day).**
  - **Sources, read at the primary page through a fetch, 2026-12-19:**
    - Cloudflare's postmortem of its 18 November 2025 outage (blog.cloudflare.com/18-november-2025-outage/);
    - Richard Cook, "How Complex Systems Fail" (how.complexsystems.fail; copyright 1998 to 2000), points 7 and 8.
  - **Reported only, from search results:**
    - Leveson's CAST, which treats a loss as a failure of control across software, people and organisation
      rather than a chain of failures;
    - Card's critique in BMJ Quality & Safety (2017): "five whys" forces a single pathway and a single root.
  - **A first diagnosis that was confident and wrong.** Cloudflare's team first suspected a very large attack.
    - Two observations fitted that story:
      - its status page, hosted elsewhere, went down at the same time, by coincidence;
      - the failure came and went, which the post calls very unusual for an internal error.
    - It came and went because a database cluster was being updated gradually. The five-minute job that built a
      configuration file produced a good file or a bad one, depending on which part of the cluster ran it.
    - The real cause was a permissions change that doubled that file past a fixed limit. Impact began at 11:20 UTC,
      and the team was confident of the file at 13:37.
  - **What it says about this session's findings.**
    - A coincidence that fits a story is not evidence. F-78 (a stray server) and F-87 (a listen backlog) were
      harness failures that could have been read as product failures. Each was told apart only by measuring
      the harness itself.
    - An intermittent failure points to a partly changed state. F-88 appeared only when Play's tests ran before
      the proof check in one process, an order that alphabetical test order gave on one branch only.
    - Cook's point 7, that there is no single root cause, matches what F-88 and F-90 needed:
      - F-90 needed two conditions together: an order recorded before the next step was computed, and no
        identity on a request;
      - F-88 needed three: a copy, Python's cache, and a run-time check that lists dunders.
    - Cook's point 8, hindsight, is why each finding here records why its weakness made sense when it was
      written.
  - **Where the best method stops, and what this project does beyond it.** CAST and Cook analyse a loss after
    it happens. Here, every cause found becomes a switch the next session can flip:
    - a plant or a red-first test that puts the cause back and shows the weakness return (S8-M-34, F-88, F-89,
      F-90);
    - a CLAUDE.md error pattern that the next session reads before it starts.

    What is not yet mechanical: a check that every finding marked removed names a guard that cites it. Session
    9's prompt proposes it.
- **State at 2026-12-19, about 04:20Z (resumed after the session ended overnight).**
  - **The overnight stop.** Play's three-engine run on `df4a5a1` had passed 43 of 51 tests, failed none, and was
    still running when the session ended. The 8 remaining tests, all in WebKit, never ran. No server was left
    listening on 8901 to 8913 (measured).
  - **The contest check.**
    - Its native run on the merged group change passed: 124 passed and 2 skipped, and `mypy --strict` was clean
      on 29 files.
    - That change is committed as `427582a`.
  - **Play, F-90.**
    - Tests red first in `14e6105`: natively 4 failed; in Chromium the lost-answer test failed.
    - The fix, `ac5e287`: natively 12 of 12 passed. The four sealed checkers and `sealed_add_only` pass, ruff is
      clean, and `mypy --strict` is clean on `synapse_web` and `tests/web`.
    - The three-engine suite began at 04:06:40Z.
  - **Preservation.** `15f381d03b8eebcc`, unchanged by S7-M-03's recipe. The main checkout is still at `f78914c`, with
    only `.kiro/settings/` untracked.
  - **G.** The contest check merged in cleanly. Its contest and proof groups now declare their Python, and the
    group test passes, 4 of 4. Not yet committed.
- **F-91 Eleven files the pages load could change without the pages being run (measured 2026-12-19; latent).**
  - **How it was found.** It was the Mandate's question for F-89's cause, scope set by folder: where else does it
    live? `web.yml` starts the browser tests only when a changed file matches one of its 18 path patterns, and
    those are folders.
  - **Measured on G.** Of the 328 files the four page groups load, 11 match no pattern, for either
    `pull_request` or `push`:
    - **nine on a sealed list,** held as data for the run-time checks:
      - `docs/truth/world/fit-report.json`, `incumbent-report.json` and `incumbent-report-d1.json`;
      - `scripts/kernel/tune_incumbent.py` and `scripts/kernel/deviation_1.py`;
      - `scripts/world/__init__.py` and `scripts/world/fit_release_world.py`;
      - deviation 1's two tests;
    - **two on none:**
      - `scripts/kernel/__init__.py`, which parity imports;
      - `tests/beacon/fixtures/quicknet-round-34052212.json`, the round the contest page verifies.
  - **Latent, not live.** Each was last changed before `web.yml` existed (it was created at `2be93b7`,
    2026-12-12). So no pull request has yet skipped the pages this way.
  - **What its return would look like.** A pull request that touched only one of these files would pass without
    the browser tests. Its breakage would then surface on a later, unrelated pull request. That is the signature
    of this cause.
  - **The rest of the class, measured.** P7 found one instance before this: the exactness guard ran only in
    `kernel.yml`, which a change to `synapse_web/` alone does not trigger. Today, every one of the 71 files the
    guard scans triggers `kernel.yml` or `web.yml`, for both events.
  - **The fix, on G.**
    - `web.yml`'s triggers name the eleven files and their folders.
    - `tests/web/test_groups.py` reads both trigger lists and holds them to the union of the groups. It is shown
      failing first, with the eleven files named.
    - Its negative control plants an uncovered path, and an unreadable workflow.
- **F-92. The retry re-read the order from inputs the visitor could still change (measured 2026-12-19).**
  - **How it was found.** CodeRabbit's fifth review of #166, at 04:28:39Z on `ac5e287`, rated it Minor.
  - **The weakness.** F-90 made the worker answer a resent order without recording it again. But the page rebuilt
    each retry from inputs that stayed editable after a lost answer. A visitor who changed a number then resent the
    old decision number with new quantities. The worker refused that as a changed order, and the page kept no copy
    to recover with.
  - **The cause.** F-90's fix was incomplete, on the page's side, and my diagnosis of F-90 did not reach this half.
    An idempotent exchange has two halves: a worker that answers a repeat, and a page that repeats exactly what it
    sent. The page held the number of the order but not the order itself.
  - **The proof, red then green.**
    - Red: `f963350`. After the planted loss, the test checks that every input is locked, that typing changes
      nothing, and that each retry's quantities equal the first send's. On the old page, Chromium failed at
      `not.toBeEditable()` (Received: editable).
    - Green: `a5118d5`. The page keeps `pending = { quantities, number }` and locks the inputs with `readOnly`, so
      they stay focusable and announced. A retry resends the copy, and the failure message says the order stands
      as sent.
  - **Measured on `a5118d5`:** `play.spec.mjs` passed 27 of 27 (9 in each engine); `tests/web` passed 47 with 2
    skipped.
  - **The class.** No other page keeps state across requests (F-90's search), so this is its only instance.
  - **Where it is recorded.** On the review thread, `discussion_r4986224591`, which is resolved. E-TP-47 on G names
    both halves.
- **F-93. The kernel's comparison with the legacy harness does not run when the legacy side changes (measured
  2026-12-19; latent; for the operator).**
  - **How it was found.** It is F-91's cause, sought one workflow further. `kernel.yml` is path-filtered too.
    Measured over its tests' import closure, by the guard's own import walk:
    - the closure is 190 files, from 43 test files;
    - 48 of them match none of its trigger patterns: 23 in `orchestrator/`, 9 in `agents/inventory_sentinel/`,
      8 in `agents/disruption_shield/`, 6 in `agents/sustainability_agent/`, and 2 in `scripts/proof_map/`, which
      is blind-listed;
    - two tests reach them through `uplift/`: `tests/kernel/test_legacy_parity.py` and
      `tests/kernel/test_sentinel_parity.py`;
    - two dynamic imports are not settled by a literal (`uplift/consensus_arm.py:1104` and
      `agents/inventory_sentinel/models/__init__.py:27`), so the true closure may be larger.
  - **Why it matters.** `kernel.yml`'s `parity` job ("Kernel equals the legacy harness to the bit") is the only
    place those tests run:
    - the verdict runs `tests/uplift`, `tests/verify`, `orchestrator/tests` and the sentinel's tests, not these
      two;
    - `ci.yml` does not run `tests/kernel`.

    So a change to the legacy side, the side that still evolves, does not run the comparison. A break would
    surface on a later, unrelated kernel change.
  - **Latent.** Five merges since `kernel.yml` was created (`807a8dd`, 2026-11-18) touched those folders: #154,
    #156, #157, #159 and #165. None changed a file in the 48.
  - **Not fixed here, and why.** It is outside session 8's surfaces, and fixing it is the operator's choice on two
    counts:
    - **cost:** the `parity` job installs every agent's requirements and has a 45-minute limit, so triggering it
      on `agents/` and `orchestrator/` runs it on most product pull requests;
    - **meaning:** whether "the kernel equals the legacy harness" must hold forever. If it must, a legacy change
      must run the comparison. If it was a port-time check, the test should pin a snapshot of the legacy side
      instead.
  - **The class-level fix, for whichever is chosen.** A repository gate that computes, for each path-filtered
    workflow, the import closure of what its jobs run, and fails on any file that does not trigger it. That is
    `tests/web/test_groups.py`'s trigger test generalised. It is named in session 9's prompt as a stretch item.
- **F-94. A failed start stranded the visitor, and could leave a half-made game (measured 2026-12-19).**
  - **How it was found.** CodeRabbit's sixth review of #166, at 04:45:05Z on `a5118d5`: an architecture finding,
    rated trivial.
  - **The weakness, confirmed in code.**
    - **The page:** Start is disabled before the request, and on failure the page only reported the error. The
      reset control appears only after results, so the visitor was left on the coin screen.
    - **The worker:** `handle("new")` installed the game before computing its first decision.
  - **The cause.** It is F-90's, at the third of Play's three actions. My class search for F-90 checked every other
    page's worker, which keeps no state, but not each of Play's own actions. So the search's scope was too narrow,
    and the reviewer found the instance it missed. That is a wrong diagnosis of the class's extent, recorded as such.
  - **The proof, red then green.**
    - **Red,** `70ba8c2`. Natively, a start whose first decision fails must leave the game in place: failed, because
      the half-made game was installed. In Chromium, with the first answer to `new` planted as lost, a focused "Try
      again" must appear: failed, element not found.
    - **Green,** `71eb99a`.
      - The worker installs a game all or nothing.
      - The page keeps the coin as drawn and offers "Try again", which resends the same start. A native test pins
        that a resent start gives the same game, byte for byte.
      - A failed start cannot be used to draw the coin again.
  - **Measured on `71eb99a`:**
    - `play.spec.mjs` passed 30 of 30, 10 in each engine, by keyboard for the new test;
    - `tests/web` and the guard passed 66, with 2 skipped;
    - the sealed checks pass.
  - **The class, now closed for Play.** All three actions, `new`, `submit` and `results`, are safe to repeat. The
    other pages' workers keep no state, re-read on G: contest (`rehearsal`, `check`), proof (`head`, `map`), parity
    and the budget.
  - **Where it is recorded.** On #166, issuecomment-7861328997.
- **F-95. No page tells a visitor what to do after a failure (read 2026-12-19; not fixed; for session 9).**
  - **How it was found.** The Mandate's search for root B, failure outside the design, past Play. On each page,
    every `catch` was read: `contest.mjs`, `proof.mjs`, `parity.mjs`, `budget.mjs`, and Play's boot.
  - **What it is.** Those pages run on load and hold no visitor state, so a reload recovers completely. But the
    message only says "The check could not run: ...", or "The simulator could not start: ...". A visitor who is not
    technical is left without a next step. A refusal ("Refused: ...") is different and correct: reloading will not
    change a file that differs from the published one.
  - **Why not here.** It is a plain-words gap, not a wrong result. Fixing it touches five pages on three branches,
    two of them already on `main`. Session 9 owns the public site's words and its three cold readers, who are the
    right test of them.
  - **Recorded in** session 9's prompt.
- **F-96. Play's game lives only in its worker, and a silent worker stranded it (reported by CodeRabbit
  2026-12-19, 05:13Z, at `71eb99a`, rated Trivial; confirmed by reading, then measured).**
  - **The weakness.** `web/engine/client.mjs` rejects every pending request when the worker raises an error, but it
    sets no deadline. A worker that stalls, or dies without an error event, left the page waiting in silence.
    Reloading starts afresh and loses the game. My lost-answer tests plant an explicit error, so they covered a
    different failure.
  - **Measured red** at `92b7d6b`, in Chromium: with the start's answer held, `#busy` still read "Preparing the next
    decision." after 60 s. Separately, the start retry's message named no step after a retry that keeps failing.
  - **The cause, below the missing deadline.** The game's only copy of its history is in the worker. The page cannot
    tell a slow worker from a stalled one, nor a lost answer from a worker whose game is gone.
  - **A diagnosis of my own that turned out wrong, caught before building.** My first design (issuecomment-7861591411)
    replaced a stalled engine with a fresh one and replayed the game. A fresh engine fetches the site's files after
    Play is ready, which acceptance item 4 forbids (the test server's counter checks it). I re-read the acceptance and
    the spec's header before implementing, and corrected the design in public (issuecomment-7861909356).
  - **The fix in this session, the part within the rules (`63f5593`).**
    - After 20 seconds without an answer, the page says so. It says a slow device may still be working, and that
      reloading starts a new game. It keeps waiting, so a late answer still counts and nothing is sent twice.
    - Every failure message names the step after a retry that keeps failing.
    - The class it removes: a wait with no word and no next step.
  - **What stays open, the operator's choice: should a game outlive its engine?**
    - **(A)** an in-page restart that fetches the site's files again after ready, then replays from the page's memory;
    - **(B)** the game's start and orders kept in the tab's session storage (never sent, erased when the tab closes),
      replayed after a reload. This also covers a phone that discards the tab, and matches the page's own words: "Your
      game stays in this browser tab." **Recommended.**
  - **Accepted for #166's merge,** on the record: issuecomment-7861591411.
- **F-97. Budget boots Play's files (reported by CodeRabbit 2026-12-19, 05:13Z, rated Trivial; confirmed).**
  - **The weakness.** Budget and Play boot one group, `store`. So a Play-only file that fails verification also
    stops Budget, and the CI job that writes the timing record.
  - **The cause.** E-TP-46's, one level finer: F-89 held each group to its worker's closure, but that group was drawn
    per pair of pages, not per page.
  - **The fix (the follow-up pull request).** One group per page, and `tests/web/test_groups.py` holds each to its
    own page's closure.
  - **Accepted for #166's merge,** on the same comment.
- **S8-M-46 #166 (Play) merged (measured 2026-12-19).**
  - **Its head:** `71eb99a`. All 28 checks passed and 5 were skipped. CodeRabbit's checks passed, and no review
    thread was open.
  - **Its last two reviews:**
    - the fifth found F-92, the sixth found F-94; both were fixed red first;
    - the reassessment kept F-96 and F-97, which are accepted for this merge on the record
      (issuecomment-7861591411), with the follow-up design. The description was updated to say so, at 05:28:58Z.
  - **The merge:** at 05:29:31Z, as `2648c8d`, by `--match-head-commit` with the head taken from git.
- **F-98. The contest page imported a third-party module before the engine's check (reported by CodeRabbit on #167,
  2026-12-19 05:46Z, Major, security; measured).**
  - **The report.** `web/contest/contest.mjs:11` imported noble's `sha2.js` statically. The report's premise: WebKit
    does not enforce the import map's integrity, so a changed `sha2.js` would run in the page before the worker's
    SRI sweep refused it.
  - **Measured red** at `ba3003c`, with the new `noble-hashes` plant. The plant changes `sha2.js`, keeping its
    18,997 bytes, so that running it sets a global.
    - In all three engines the page stopped at "Loading and checking the simulator.", with no refusal by name.
    - The traces show why: Chromium 160, Firefox 162 **and WebKit 27.2** each refused the static import by the
      import map's integrity. WebKit's words were "Failed integrity metadata check".
  - **A premise that turned out wrong, CodeRabbit's and mine.** I predicted that WebKit would run the changed module.
    It refused it. WebKit 27.2 enforces the map on a static import, but not on `import()`: S8-M-22, measured again in
    every three-engine run by the verifier test. E-TP-42 had generalised from that one dynamic-import measurement to
    "the map's integrity is not enforced"; it now records both.
  - **The real weakness.** A silent one: a changed third-party module stopped the page's whole script, so the visitor
    was told nothing. The design says that the worker refuses a changed module by name before the page imports it.
    For a static import, that order was impossible.
  - **The cause.** The order "check, then import" was kept by convention for the verifier (`import()` after boot),
    and nothing held it for every import. Cause 3's class, scope by enumeration: E-TP-46.
  - **The fix (`c016ea1`).** `sha2.js` is imported by `import()` after boot, beside the verifier.
  - **The guard: `tests/web/test_page_imports.py`.**
    - It walks every page's static imports and fails on any third-party or repository module. It has five negative
      controls.
    - A worker has no import map, so the worker's own imports run unchecked in every engine. They are the engine's own
      code, checked from outside by `verify_served`: noble's `legacy.js` and `sha2.js`, and Pyodide's `pyodide.mjs`.
    - The worker's opening comment named only `pyodide.asm.mjs`. It now names each module, and the test holds the
      list to the imports.
  - **G's proof page has the same static import.** The guard meets it when G syncs with `main`.
- **F-99. The contest page's claim, that its verifier is the one the Blind sums seal, rested on a manifest the page
  did not check (reported by CodeRabbit on #167, 2026-12-19, an architecture finding rated trivial; confirmed by
  reading).**
  - **The weakness.** `web/engine/provenance.mjs` requires freeze W's and freeze C's sums, and skips any other sealed
    sums file a group does not load. A served manifest whose contest group left out
    `docs/truth/proof/SHA256SUMS-BLIND`, or the verifier, would pass the blob, tree and commit checks, since what it
    does list is the commit's. The page would then show the verified round with the seal never compared.
  - **The cause.** Cause 1's class, a description standing in for the thing described. The guarantee was written on
    the page and in the worker's header, but enforced only by the build's choice of group contents, which the host
    serves.
  - **The fix.** The pages that run the verifier (`VERIFYING`, now one set in `provenance.mjs`, which the worker's
    noble sweep also uses) require the Blind sums loaded, and the verifier loaded and compared with them, whatever
    the manifest says.
  - **The guard.** Two plants, `blind-unloaded` and `verifier-unloaded`, one per refusal path, each refused by name
    in three engines.
- **F-100. On a browser that does not hold `import()` to the import map, the page runs the verifier from its own
  fetch, not the bytes the worker checked (CodeRabbit on #167, 2026-12-19, architecture, minor; inferred from
  S8-M-22).**
  - **Why it exists.** In Chromium and Firefox the page's import is held to the pinned hash, the same bytes the
    worker checked. In Playwright's WebKit, `import()` is not held to the map, so the two are bound only by the host
    serving one URL the same bytes twice.
  - **Why it is not fixed here.** A host that serves different bytes to two fetches of one URL is a host rewriting what
    it serves. F-72 records that the page cannot detect that from inside: the commit shown, checked against GitHub or
    Software Heritage, and `verify_served` from outside, are the checks for it.
  - **What would fix the disclosure, for session 9.** A canary module in the import map with a deliberately wrong
    hash, imported by `import()`. If it loads, the page says that this browser does not bind its own imports to the
    check. Safari itself is unmeasured (F-85).
- **S8-M-47. The contest check at `c016ea1`, F-98's fix (measured 2026-12-19).**
  - The full browser suite, every page in three engines: **84 of 84** in 23.1 min (06:12:20 to 06:35:28Z).
  - Natively: `tests/web`, `tests/contest` and the guard, 137 passed and 2 skipped in 7:12. `mypy --strict` is clean
    on 15 code files and 16 test files; ruff and format are clean; the four sealed checkers exit 0; `sealed_add_only`
    is OK.
- **S8-M-48. F-99, red then green (measured 2026-12-19).**
  - **Red at `ff03707`, in Chromium:** both new plants, `blind-unloaded` and `verifier-unloaded`, showed "verified".
  - **Green at `3ccca41`, in Chromium:** the clean site and both plants passed, 3 of 3 in 41.9 s.
  - **Natively at `3ccca41`:** 141 passed and 2 skipped in 6:49, the 4 new guard cases included. mypy (15 and 16
    files), ruff and format (36 files) are clean, the sealed checkers exit 0, `sealed_add_only` is OK, and `doc_truth`
    is 20/20.
  - **The full browser suite at `3ccca41`:** 90 of 90 in 20.0 min (06:38:38 to 06:58:40Z), F-98's and F-99's plants included in each engine.
- **S8-M-49. A clean merge that does not parse (measured 2026-12-19, about 06:50Z).** I previewed G's merge with
  #167's head using `git merge-tree`. `web/engine/worker.mjs` merged with no conflict, into a module that declares
  `VERIFYING` twice: #167 imports it from `provenance.mjs`, while G defines its own. `node --check` on the preview gave
  `SyntaxError: Identifier 'VERIFYING' has already been declared`. Git saw two edits on different lines. Every page
  would fail at its first test, so the browser suite catches it. It is resolved by hand at G's merge: one set, in
  `provenance.mjs`, holding both pages.
- **S8-M-50. G takes #167's guard and its seal requirement (measured 2026-12-19, about 07:00 to 07:25Z).**
  - **The merge.** `fdf5149` merges `3ccca41` into G, ahead of #167's merge to main. The two conflicts resolve as
    unions. The worker's duplicate `VERIFYING` (S8-M-49) is removed by hand, and `provenance.mjs`'s set holds both
    pages that run the verifier.
  - **F-98, the class reaching a second page.** At `fdf5149`, `tests/web/test_page_imports.py` failed on
    `proof/proof.mjs` ("loads ['vendor/noble-hashes/sha2.js'] by static import"), the guard's first catch beyond the
    page it was written for. At `51a160c`, in Chromium, the proof page with `plant-noble-hashes` never settled: the
    test's 2.5 min ran out. Fixed at `98d670d`, as on the contest page.
  - **F-99 on the proof page, switched off and on.** With the proof page taken out of `VERIFYING` at a temporary
    commit, `b7ad62e`, which was not kept:
    - `plant-blind-unloaded` gave "error";
    - `plant-verifier-unloaded` gave **"verified"**. The proof page would have shown the confirmatory map verified
      with its verifier never compared to the seal.
    With the page in the set, both are refused by name. At `98d670d`, in Chromium, 6 of 6 passed: the noble plant
    and both seal plants, on both pages.
  - **The full suite in three engines, and native, at `98d670d`:** not completed. The runs that started at 07:14Z stopped with the session at its usage limit: the browser run after test 16 of 114, all 16 passing, and the native run before its first result line (read from `g/browser-98d670d.log` and `g/native-98d670d.log`). They are superseded by the runs at `ea2ed27` (S8-M-53).
- **S8-M-51. Resource timing, per engine (measured 2026-12-19, about 07:35Z).** I ran a temporary probe on the clean
  contest page at `3ccca41`; it was deleted after the run.
  - **All three engines** list the page's module imports, with `initiatorType` "script", including `import()` after
    boot.
  - **Chromium also lists the dedicated worker's own module imports:** `provenance.mjs`, `hash.mjs`, and noble's
    `legacy.js`, `sha2.js`, `_md.js`, `utils.js` and `_u64.js`, at 312 to 374 ms, just after `worker.mjs` at 308 ms.
  - **Firefox and WebKit** list only `worker.mjs`, as "other".
- **F-101. The import guard read HTML and JavaScript by regular expression (CodeRabbit on #167 at `3ccca41`, thread
  PRRT_kwDOR7DHks7GclOV, Minor; reported, valid by reading).** It missed:
  - `<script src=... type=module>`, an unquoted `type=module` and single quotes;
  - inline module scripts and classic scripts;
  - an import after another statement on its line, such as `const x = 1; import ... from '../vendor/z.js'`.

  **Plan, red first.**
  - **The instance:**
    - `html.parser` for every script element, classified as the HTML spec does;
    - imports found after a statement boundary, `(?:^|(?<=[;}])|(?<=\*/))[ \t]*(?:import|export)...`;
    - pages taken from every served `.html` file;
    - one plant per form.
  - **The class, the browser's own record:**
    - `client.mjs` marks `synapse:worker` before `new Worker` and `synapse:checked` when boot resolves;
    - a new spec reads `performance.getEntriesByType('resource')`;
    - **rule 1, all engines:** no `vendor/` or `repo/` fetch before the worker starts;
    - **rule 2:** none before the check, except the worker's own unchecked closure in Chromium (S8-M-51);
    - **positive control:** `sha2.js` and `confirm_core.mjs` after the check, on the contest page and the proof page;
    - **negative controls,** by `page.route`: a prepended static import, and an early `import()` after `startEngine`.
- **F-100 extended (CodeRabbit on #167, thread PRRT_kwDOR7DHks7GclOY, Major): `sha2.js` by `import()` is not held in
  WebKit to the pinned bytes, under mixed responses. Decision: record, do not fix.**
  - **Read:** nothing pins the page's own modules. `web/contest/index.html:10` has no integrity, and the import map's
    integrity keys are only `../repo/...` and `../vendor/...`.
  - **Read:** nothing pins the worker either. `client.mjs:4` builds it from a URL, and no import map or integrity
    applies to a worker script.
  - So a host that serves different bytes to different requests can swap `contest.mjs` or `worker.mjs` in every
    engine. That is F-72's class, and its defence is outside the page: the commit shown, checked on GitHub or
    Software Heritage, or the files run from that commit.
  - Reply on the thread with this, and resolve it.
- **State at the stop (2026-12-19, about 07:45Z; usage limit).**
  - **#167:** head `3ccca41` pushed, CI 31 passing and 0 failing, the two threads above open, not merged.
  - **G (`s8-proof`, local):**
    - `fdf5149`, the merge of `3ccca41`, worker resolved by hand;
    - `51a160c`, red tests;
    - `98d670d`, the fix;
    - its full browser suite (`g/browser-98d670d.log`) and native run (`g/native-98d670d.log`) were still running.
    - It needs #167's F-101 changes merged in too, and the browser-record spec on `/proof/`.
  - **Follow-up (`s8-sturdy`):** unchanged at `63f5593`.
  - **Record (`s8-record`):** unchanged at `9b0c653`.
- **State at the resume (2026-12-19, by 10:05Z).** Nothing had moved while the session was stopped: #167 still at
  `3ccca41` with its two threads open, G at `98d670d`, the follow-up at `63f5593`, the record at `9b0c653`. G's two
  interrupted runs were not read as results, and were run again at G's later head (S8-M-53).
- **F-101, fixed (2026-12-19, 10:05 to 10:20Z).**
  - **The reading.** Red at `0a0dbf0`: 6 of 12 failed, with the old regex behind the new `page_scripts` interface.
    Green at `3b81f6d`, 12 of 12:
    - pages from the build's own served list;
    - `html.parser`, classified as the HTML standard does;
    - a classic script from `vendor/` or `repo/` caught, and inline modules scanned (an inline classic script, or
      one of the site's own, was not read: F-105);
    - imports found after `;`, `}` or `*/`;
    - a count of every script element. On the real contest page the old reading saw 1 of 2 elements, missing the
      import map.
  - **The class: a guard that reads code sees only the forms it was written for.** `web/tests/before-the-check.spec.mjs`
    reads each page's resource timing against two marks the client sets, `synapse:worker` and `synapse:checked`.
    - **The rules:** nothing from `vendor/` or `repo/` before the worker starts, in all three engines; and nothing
      before the check, leaving out only the worker's own five noble modules in Chromium (S8-M-51).
    - **The controls:** a positive control (the verifier and `sha2.js` after the check, on the contest page) and
      two plants rewriting `contest.mjs` in flight (a static import; an `import()` before boot).
    - **Red at `b5859f6`:** the clean contest page timed out in Chromium, since no marks existed.
    - **Green at `da6a185`:** 21 of 21 in three engines, in 3.5 min.
    - **The second plant is the case the static guard cannot see:** an early `import()`.
  - **E-TP-48** (`fa374d2`) records S8-M-51.
  - **The cause.** Cause 3's class, scope by enumeration, at its finest grain: the guard's scope was the syntax its
    patterns knew. Removed for the property itself, which is now measured in each engine.
- **G after F-101.**
  - **`520dff9`** merges `fa374d2`. The only conflict is CLAUDE.md's trap list, resolved as a union (44 to 47, then
    48).
  - **`ea2ed27`** adds the proof page to the spec's positive control.
  - **The follow-up's merge with `ea2ed27`** was previewed read-only first: no conflict, and every merged module
    parses. Its group test already lists the proof page, since the follow-up was built on G. It was merged at
    `9fc6506` (11:16Z), and every module parses there too.
- **S8-M-52. The contest check at `fa374d2` (measured 2026-12-19).**
  - **The full browser suite, every page in three engines:** 111 of 111 in 46.6 min (10:21:05 to 11:07:52Z),
    sharing the laptop with two native runs. Chromium's clean parity test took 4.6 min, against 1.7 min alone.
  - **Natively:** 146 passed and 2 skipped in 17:45. mypy (15 and 16 files), ruff and format (36) are clean, the
    sealed checkers exit 0, `sealed_add_only` is OK, and `doc_truth` is 20/20.
  - **Pushed** 11:12Z, after the description update at 11:12:38Z. Both of the round's threads were answered and
    resolved: `discussion_r4987535064` (F-101) and `discussion_r4987535126` (F-100 extended).
- **S8-M-53. G at `ea2ed27`, natively (measured 2026-12-19).** 168 passed and 2 skipped in 15:57 (10:43 to 11:00Z,
  beside the contest check's browser suite). mypy (17 and 17 files), ruff and format (39) are clean, the sealed
  checkers exit 0, `sealed_add_only` is OK, and `doc_truth` is 20/20. The full browser suite started at about 11:10Z
  (`g/browser-ea2ed27.log`).
- **F-102. In Chromium the before-the-check spec excused the worker's own modules by path (CodeRabbit on #167 at
  `fa374d2`, 11:24:21Z, thread PRRT_kwDOR7DHks7Gei_u, Minor; confirmed by measurement).**
  - **The weakness.** A page that imported one of the worker's five noble modules before its check passed in
    Chromium, since the spec excused those paths whoever fetched them. Firefox and WebKit list only the page's
    fetches, and caught it.
  - **The cause.** My note on S8-M-51 said that in Chromium the worker's modules "cannot be told apart" from the
    page's. I never measured that. Cause 2's class: behaviour assumed, not measured. It led to an exemption by path,
    cause 3's form.
  - **Measured (2026-12-19, about 11:30 to 11:36Z), by two temporary probes deleted after the runs:**
    - **The label.** In all three engines the page's module fetches and, in Chromium, the worker's static imports
      carry initiatorType "script", and `worker.mjs` itself "other". So the label cannot tell them apart.
    - **The count.** Chromium lists a page's fetch of a module the worker also imports as an entry of its own,
      with its full transfer size, in either order:
      - the page's `import()` before boot came first: `sha2.js` at 619 ms, the worker's at 863 ms;
      - the page's `import()` three seconds after the worker's own fetch: the worker's at 444 ms, the page's at
        3332 ms.
  - **Red at `8227ac6`:** the two plants, one per order, both passed unseen in Chromium (`Received array: []`), and
    the two older plants were caught.
  - **Green at `255db2e`:**
    - in Chromium each of the worker's modules is excused once, and a further fetch of it is the page's;
    - a module that is not listed at all is reported, so a Chromium that stopped listing them fails;
    - the spec passed 27 of 27 in three engines in 2.0 min (11:40:05 to 11:42:05Z);
    - the missing-module report was shown firing by a temporary edit, not kept, that named `noble-hashes/hmac.js`,
      which the worker never imports.
  - **E-TP-48** now says to subtract the worker's imports once each, never by path. `doc_truth` is 20/20.
  - **Pushed** at 11:43Z, after the description update at 11:43:23Z. Answered and resolved: `discussion_r4987645677`.
- **S8-M-54. The follow-up at `9fc6506`, natively (measured 2026-12-19).** 170 passed and 2 skipped in 18:27 (11:15:51
  to 11:35:57Z, beside G's browser suite). mypy (17 and 17 files), ruff and format (39) are clean, the sealed checkers
  exit 0, `sealed_add_only` is OK, and `doc_truth` is 20/20.
- **F-103. Both import guards identified a fetch by the text of its path (found 2026-12-19, about 11:45Z, by asking
  where else F-102's cause lives; measured).**
  - **The weakness.** `scripts/web/serve.py` decodes a request's path and drops its empty segments before it serves a
    file (read, lines 128 to 136). So `..//vendor/x.js` and `../%76endor/x.js` fetch the file `../vendor/x.js`
    names. The browser spec read a fetch's raw path, and the static guard decoded nothing (`posixpath.normpath`
    already collapsed a doubled slash).
  - **The cause.** A guard's identity of a resource differed from the server's: a description, the path's text,
    standing in for the thing, the file served. Root A.
  - **Red at `610d74d`:**
    - in all three engines, two plants imported noble-curves' `utils.js` before the check, one spelled with a
      doubled slash and one with a percent-escape. Neither was seen: the record showed only the module's own import
      of noble-hashes' `utils.js`, which the import map spells normally;
    - the static guard's new negative control failed with `KeyError: '%72epo/w.mjs'`: it read the escaped path as
      one of the site's own modules. On a real page it would crash on a missing file rather than name the import.
  - **Green at `6d52b86`:**
    - `resolve()` percent-decodes a specifier before `normpath`;
    - the spec decodes each segment of a fetch's path, drops the empty ones, and matches `vendor/` and `repo/` in any
      case, since the laptop's file system serves either case;
    - the static guard passed 13 of 13, and the spec 33 of 33 in three engines in 2.4 min (11:48:59 to 11:51:24Z).
  - **Pushed** at 11:52Z, after the description update at 11:52:01Z. CodeRabbit's review of `255db2e`, at 11:50:34Z,
    opened no thread.
- **S8-M-55. G after #167's last fixes (measured 2026-12-19).**
  - **The whole suite at `ea2ed27`:** 138 of 138 in 38.4 min (11:12:20 to 11:50:51Z), the proof page's eight tests
    passing in each engine.
  - **The merge, `f843c49`:**
    - it merges `6d52b86`, with two conflicts, each resolved as the contest check's text plus G's own lines;
    - CLAUDE.md keeps E-TP-44 to E-TP-47 and takes E-TP-48's new wording;
    - the spec takes the contest check's text, plus the proof page in its walk and its positive control. Checked by
      `diff` against each side.
  - **At `f843c49`:**
    - the before-the-check spec passed 36 of 36 in three engines in 2.6 min;
    - the static guards passed 19;
    - `doc_truth` is 20/20.
  - **The proof page alone, each engine in turn, with nothing else running (11:58:25 to 11:59:22Z):**
    - the page took 13.9 s in Chromium, 19.8 s in Firefox and 13.5 s in WebKit;
    - the rebuild alone took 9.5 s, 12.3 s and 8.9 s.

    An earlier run's WebKit figures, 37.1 s and 23.2 s, were taken while the laptop was shared. So the sharing is the
    likely cause. That is inferred from one run of each, not isolated further.
  - **The follow-up**, merged with `f843c49` at `a09b64d` with no conflict. Every module parses. Its whole suite
    started at about 12:01Z (`q5/browser-a09b64d.log`).
- **S8-M-56. The follow-up's whole suite at `a09b64d` (measured 2026-12-19).** 153 of 153 in three engines in 23.7 min
  (12:01:02 to 12:24:44Z), the proof page's tests included (`q5/browser-a09b64d.log`).
- **F-104. F-103's fix gave each guard a copy of another component's rules, and each copy missed spellings
  (CodeRabbit on #167 at `6d52b86`, 12:01:05Z, two Minor threads, PRRT_kwDOR7DHks7Ge4HS and PRRT_kwDOR7DHks7Ge4HT;
  measured).**
  - **The weakness.**
    - The static guard read `./../vendor//../z.js` from `page/a.mjs` as the site's own `z.js`. `posixpath.normpath`
      drops the empty segment before `..` removes it; the browser keeps it, and requests `vendor/z.js`.
    - The browser spec decoded each segment after splitting, so an encoded slash (`../%2fvendor/...`) and an
      encoded `..` (`./..%2fvendor/...`) reached `vendor/` unseen.
  - **The cause, proven by measurement (2026-12-19, about 12:15Z).** The test server on the laptop serves
    `vendor/x.js` for ten spellings of its path: an encoded slash, an encoded `..`, a doubled slash, capitals in the
    path and in the site, an encoded backslash (`%5c`), a trailing dot, a trailing space, and `..` through the site.
    Node's WHATWG URL parser rewrites some spellings (a backslash, a tab, `%2e%2e`) and keeps others as written (`%2f`,
    `%76`, capitals, a trailing dot, empty segments) (`q4/f104/urls.mjs`, `served.py`). A guard's copy of these rules
    missed two spellings at F-103 and three more here, and measurement found three that no review named. So the
    weakness is the copy, not any one rule. Root A again: a description of the thing (the path's text, read by
    copied rules) standing in for the thing (the file served).
  - **Diagnosis corrected on the way.** The encoded-`..` plant was first spelled `..%2fvendor/...`. Every engine
    refused it ("Failed to resolve module specifier"): a module specifier is relative only when it starts with `/`,
    `./` or `../`, so `..%2f` is a bare name. The static guard had decoded before testing that, and read it as
    `vendor/x.js`. The plant now starts with `./`.
  - **Red, at `11bffc3`, `42a5297` and `de955a9`:**
    - the encoded slash, missed in all three engines (`q4/red-f104.log`); the encoded `..`, missed in all three
      (`q4/red-f104b.log`);
    - the static guard on eleven spellings: it passed `./../vendor//../z.js`, read `..%2fvendor/z.js` as vendor,
      and failed the encoded backslash, the backslash, capitals and the trailing dot and space only by accident, as a
      `KeyError` for an own file that does not exist;
    - the server tests: no `served_file`, and no `POST /served`.
  - **Removed at the design level, at `8d96dca`:**
    - `scripts/web/serve.py` has one mapping, `served_file`, which the site handler serves by. The control port
      answers from it which file each request reached (`POST /served`);
    - the browser spec asks it about every fetch the page recorded, and holds no reading of a path of its own;
    - the static guard, which cannot ask a server, reads only plainly spelled paths and refuses every other
      spelling, F-103's included. It also refuses a path from the host's root, which the deployed host and the test
      server read differently;
    - CLAUDE.md E-TP-49: ask the server, never copy its rules.
  - **Green:** the static guard 18 of 18, the server tests 6 passed and 1 skipped, and the before-the-check spec 39
    of 39 in three engines in 2.5 min (12:28:23 to 12:30:54Z, `q4/green-f104.log`).
  - **A departure from the review's wording, stated in the reply.** It asked for `..//vendor/z.js` to be read as
    `vendor/z.js`. It is refused: reading it means copying a host's rules, and the deployed host's are not measured.
  - **Where else the cause could live (read, 2026-12-19).**
    - The worker's fetch guard keys its allowlist by the browser's own parse of each URL, `new URL(...).href`, on both
      sides (`web/engine/worker.mjs:33-43`). It holds no copy, and a fetch spelled any other way is refused as "not
      in the manifest".
    - `scripts/web/verify_served.py` joins only the manifest's own paths, which `assemble` writes.
    - `tests/web/test_groups.py` and `scripts/web/assemble.py` read no request paths.

    So the two guards were the only copies.
- **F-105. Three page elements change what a page runs, and the static guard read none of them (found 2026-12-19,
  about 12:20Z, by asking where else F-104's cause lives).**
  - A classic script runs while the page is parsed, before any module, and may `import()`. The guard returned no
    foreign module for an inline classic script, or for one of the site's own.
  - A base element moves every relative URL of the page.
  - An import map may map a path as well as a bare name, so a page's own `./b.mjs` could fetch `vendor/z.js`.
  - **Red at `de955a9`:** each passed the guard. **Refused at `8d96dca`.** The site has none of them (read: every
    page's script elements). The contest page's import map maps two bare prefixes, which is read.
  - **The browser spec's rule catches each, measured (2026-12-19, 12:49 to 12:50Z).** A temporary probe, deleted
    after the run and never committed, planted each on the contest page on the server with the CSP off; the CSP
    would block each planted inline script before any fetch. In all three engines, each made the page fetch
    `vendor/noble-curves/utils.js` before the worker started, and the spec's rule, with the server's mapping, listed
    it: 9 of 9 (`q4/f105/probe.log`, `zz-probe-f105.spec.mjs`).
- **S8-M-57. The contest check at `8d96dca` and `9fdb763` (measured 2026-12-19).**
  - The before-the-check spec: 39 of 39 in three engines in 2.5 min (12:28:23 to 12:30:54Z).
  - Native at `8d96dca`: 154 passed and 2 skipped in 7:37 (from 12:31:25Z). `mypy --strict` is clean on 17 code files
    and 16 test files, and ruff and format on 36 files. The four sealed checkers and `sealed_add_only` pass, and
    `doc_truth` is 20/20 (`q4/native-8d96dca.log`).
  - `9fdb763` corrects three comments that overstated which earlier copy read which spelling wrongly; it changes no
    code. Its two test files passed again: 24, with 1 skipped.
  - Description v6 at 12:42:18Z, pushed at 12:42:21Z. Both threads were answered and resolved:
    `discussion_r4987889584` (A, with the departure from the review's wording stated) and `discussion_r4987889742` (B).
- **S8-M-58. G and the follow-up after F-104 and F-105 (measured 2026-12-19).**
  - G merged `8d96dca` at `ef7117c` with no conflict, and `9fdb763` at `4e31f77`. Every module parses. Its static
    guards, group tests and server tests passed 30, with 1 skipped. Its before-the-check spec passed 42 of 42 in three
    engines in 3.0 min (12:35:58 to 12:39:02Z), with the proof page and its positive control. The proof page's import
    map maps bare names only, so the plain-spelling guard reads it.
  - The follow-up merged G at `4f13ed4` and `d60ec69`, with no conflict. Its static tests passed 32, with 1 skipped,
    and its before-the-check spec 42 of 42 in 2.7 min (12:44:03 to 12:46:54Z): Play and Budget, each booting a group
    of its own, fetch nothing from `vendor/` or `repo/` before the check.
- **S8-M-59. G's native checks at `4e31f77` (measured 2026-12-19).** 176 passed and 2 skipped in 6:56 (from
  12:42:50Z). `mypy --strict` is clean on 19 code files and 17 test files, and ruff and format on 39 files. The four
  sealed checkers and `sealed_add_only` pass, and `doc_truth` is 20/20 (`g/native-4e31f77.log`).
- **CodeRabbit's review of `9fdb763` (2026-12-19, 12:54Z; review 6423690109).** Three items, outside threads.
  In the resolved thread on F-104, it also retracted its instruction to accept empty path segments: "Refusing them
  also prevents the reported bypass" (4987950471, 12:58Z).
- **F-106. The import guard read a page short, and passed (reported Minor; confirmed and widened).**
  - **The weakness (measured 2026-12-19).** The positive control's module script was never closed, and
    `html.parser` reports a script element only at its end tag. So the control passed without reading its module:
    `read == []` where `page/a.mjs` was expected (red at `e0b4fa7`).
  - **The cause: the guard trusted `html.parser`'s reading, and where it differs from a browser's, read less with
    no warning.** The served pages were held to a count of their `<script`, but fixtures were not. Each difference was measured in
    Chromium 160, Firefox 162 and WebKit 27.2, against CPython 3.11.15:
    - a script element never closed: each browser's document holds it; `html.parser` reports none;
    - a script that holds `<!--<script>`: each browser reads its text past the first `</script>` to the next (the
      HTML tokenizer's escaped states). `html.parser` stops at the first, so the text it never reads can hold a
      static import. `node --check` parses that whole text as a module, so a browser would fetch the import;
    - a script element in a comment: neither reads one, but its `<script` is counted.
  - **What it read correctly, measured the same way:** of 47 attribute sets (types, languages, case, whitespace,
    parameters, duplicates), every one a browser runs, the guard reads as classic or module, never as data. Where
    they differ, the guard reads more (a no-break space stripped, `" module "` read as a module where Chromium and
    WebKit run nothing), which is safe.
  - **The fix, design level (`2c7cb2f`).** `page_scripts` refuses a page unless each `<script` in its text is a
    whole script element. Every reading is held to it, fixtures included, and the served pages' count is that refusal.
    With the fix alone, the unclosed control was refused by the guard itself ("2 '<script' and 1 whole script
    elements"). Closed, it reads `page/a.mjs`.
  - **Green:** the guard's tests 21 of 21; `test_serve_and_verify` 6 passed and 1 skipped; ruff, format and mypy
    clean (scripts in the session scratchpad, `q6/parse.mjs`, `q6/types.mjs`, `q6/types.py`).
- **S8-M-60. F-107's red, in three engines (measured 2026-12-19).**
  - Against the spec before the fix, at `d955af2` (13:20:16 to 13:27:14Z, beside G's browser suite): 20 of 21 failed.
    Each failure was the missing expectation, with the check passed: `Received array: []` for every plant except two
    in Chromium, which listed only other fetches (`q6/red-record.log`).
  - The in-flight plant held by Playwright's route ten seconds, at `9f71aaf` (13:28:24 to 13:30:01Z): Chromium and
    WebKit failed; Firefox passed again (`q6/red-inflight.log`).
  - A probe (15:24 to 15:25:47Z, a spec file deleted after the run, never committed), measured in milliseconds after
    the test started:

    | Engine | Check's mark | Held fetch's start in the record | `page.goto` returned | Record read |
    |---|---|---|---|---|
    | Chromium | 15,415 | not listed (in flight) | 3,343 | 15,483 |
    | Firefox | 21,122 | 6,407 (before the mark) | 31,231 | 31,282 |
    | WebKit | 12,301 | 22,324 (the release) | 22,354 | 22,466 |

  - The server's hold, red then green, at `8ded26d` and `58a33f6`: `test_serve_and_verify` failed on the hold (the held
    request came back in 0.03 s; `hold_seconds` missing), then passed 15, with 1 skipped. ruff, format and
    `mypy --strict` are clean.
  - The in-flight plant held by the server, at `3039041` (15:31 to 15:33:00Z): failed in all three engines,
    `Received array: []` in each (`q6/red-inflight2.log`).
  - The in-flight plant re-planted at the load event and held thirty seconds, at `1f5c031` (16:02:20 to 16:03:28Z):
    failed in all three engines, `Received array: []` in each, on the rule's own expectation
    (`q6/red-inflight3.log`).
- **State at the resume (2026-12-19, about 15:23Z; the desktop app had restarted).**
  - **#167:** pushed head `9fdb763`, its six threads resolved. Local, not pushed: `e0b4fa7` and `2c7cb2f` (F-106),
    and F-107's red commits `43c5989`, `d955af2` and `9f71aaf`.
  - **F-107's red runs** had finished before the restart (S8-M-60).
  - **G's full browser suite** at `4e31f77` was cut short by the restart, and is run again later (S8-M-61).
  - **The follow-up** at `d60ec69` and **the record** at `9b0c653`, unchanged.
  - No server was left listening on ports 8900 to 8999 (measured).
- **S8-M-61. G's full browser suite at `4e31f77`, cut short (measured 2026-12-19).** It ran from 12:54:28Z until the
  desktop app restarted, at about 13:43Z (the log's last write). 138 passed: Chromium 52 of 52, Firefox 52 of 52, and
  WebKit 34. Two failed at the restart, each in 0 ms: Play's spec could not
  start `git rev-parse HEAD`, and the proof spec's worker process exited with code 3221225794 (0xC0000142, a process
  that could not start). WebKit's 16 other Play and proof tests did not run. G's suite is run again after it merges #167's final head (`g/browser-4e31f77.log`).
- **A false claim, caught before the push (2026-12-19, about 15:40Z).** A commit's message said `mypy --strict` was
  clean on the strengthened hold test while mypy had reported an error: `in` on the counter's `dict[str, object]`
  value. My command chained the checks through `| tail -1`, whose exit code hid mypy's. The commit was local; it was
  amended with the fix (`36545eb` became `10ecc19`), and each check was then read by its own exit code. The
  native-check script redirects rather than pipes, so its exit codes, and every result it gave, stand (read).
- **S8-M-62. The first run of F-107's fix: 58 of 60 (measured 2026-12-19, 15:35:49 to 15:51:28Z, 15.6 min).** The
  fixed spec (blob `12c6441`, never committed) against sites built at `3039041`, in three engines. Two failed:
  - **Chromium, the shared-worker plant, after 4.2 min:** the wait for open requests timed out on
    `engine/worker.mjs`, the shared worker's script. Playwright reported it on the page and never reported it
    finished (S8-M-63). The page had a gap already, and should not have been waited for.
  - **WebKit, the in-flight plant, after 24.0 s:** the wait held for the fetch, and WebKit's record then dated it
    after the check. The plant made its fetch in the check's own task, which is after the check in every engine
    (S8-M-63, F-107's note). The plant was at fault, not the rule.
  - Everything else passed, including Firefox's shared worker (12.5 s), and the in-flight plant in Chromium
    (20.5 s) and Firefox (23.2 s), each waiting out the ten-second hold (`q6/green-record.log`).
- **S8-M-63. What Playwright reports, and when each engine dates a held fetch (measured 2026-12-19, 15:54:03 to
  16:01:38Z, two probe files deleted after the run, never committed; `q6/probe/probe-bc.log`).** On the contest page:
  - **Requests reported on the page.** With no plant, 125 in each engine, every one under the main frame, the
    dedicated worker's 95 fetches included. So a request's frame cannot tell the page's own from its worker's.
  - **A shared worker's script.** Chromium reports it on the page and never reports it finished (still open 12 s
    after the check). Firefox does not report it. WebKit reports it, and it finishes. A second dedicated worker's
    requests and a frame's are reported and finish in all three.
  - **A held fetch's start in the record, against the check's mark:**

    | Engine | Made in the mark's own task | Made at the load event |
    |---|---|---|
    | Chromium | 5 ms before | 9,498 ms before |
    | Firefox | 5 ms before | 9,874 ms before |
    | WebKit | 60 ms after | 8,860 ms before |

    Made at load, the fetch was open when the check was seen in all three engines.
- **F-107. The browser spec read the page's record as complete, and it is not (reported Minor, "unverified";
  confirmed and widened).**
  - **The weakness.** The spec read the page's record of fetches as soon as the check was seen. A browser lists a
    fetch only once it has finished, so a fetch the page started before the check, still in flight, was not yet
    listed, and passed.
  - **The cause: the rule trusted a record whose completeness nothing checked.** The same cause lets a fetch pass
    whenever the page's record leaves it out. There are six more ways, each planted: the page clears its entries;
    the page fills its record first; a second worker; a shared worker; a service worker; a frame. The site's CSP
    allows each (`worker-src 'self'`; a srcdoc frame inherits `script-src 'self'`).
  - **The red (S8-M-60).** Each page's check passed, and the spec's list lacked the plant's own fetch or gap:
    - the entry the page cleared: missed in all three engines;
    - the fetch after the page filled its record: missed in all three. Chromium flagged only the worker's own
      entries, which were dropped too;
    - a second worker: missed in Firefox and WebKit. Chromium listed that worker's static imports (E-TP-48);
    - a frame, a shared worker and a service worker: missed in all three;
    - the fetch still in flight: missed in all three, both as first planted (`3039041`) and as re-planted at the
      load event, about nine seconds before the check (`1f5c031`, 16:02:20 to 16:03:28Z).
  - **A diagnosis that was wrong.** The in-flight plant was first held by Playwright's route (`43c5989`), and
    Firefox's old spec caught it. I said the spec had read the record late while the page was busy, and held the
    response ten seconds instead of one (`9f71aaf`). Firefox caught it again, so that was wrong. A probe measured
    the cause (15:24Z, deleted after): Firefox's and WebKit's `page.goto` returned only after the held fetch
    finished, because a fetch started before the load event delays it, and WebKit's record gave its start as its
    release by Playwright, after the check. So that plant tested the browsers' load events, not the record. The
    test server now holds a response when a plant asks (`?hold=S`, at most 30 seconds; `8ded26d` red,
    `58a33f6`), and the browser's own record says when it started.
  - **A plant whose premise was wrong.** The next plant (`3039041`) made its fetch five milliseconds before the
    check's mark, in the mark's own task. It was red in all three engines, and with the fix applied WebKit's record
    dated the fetch after the mark (S8-M-62): 60 ms after, measured by a probe (S8-M-63). Not a hole in the rule: the page sets the mark in
    `boot().then(...)`, once the worker has answered (`web/engine/client.mjs`, read), so a fetch made in that task is
    made after the check passed, in every engine. Chromium and Firefox flagged it only because the plant's 5 ms wait
    put its start before the mark. The plant now starts its fetch at the load event, seconds before the check, holds
    it thirty seconds, and asserts that it was open when the check was seen (`1f5c031`).
  - **A first fix that waited on what Playwright cannot see finish.** The fix first waited, on every page, for each
    request open at the check. On Chromium's shared-worker plant it timed out after four minutes (S8-M-62):
    Playwright reports a shared worker's script on the page and never reports it finished. Firefox does not report
    it, and WebKit reports it finished (S8-M-63). The same probe showed that a request's frame cannot tell the
    page's own from its worker's: Playwright files all 95 of the worker's fetches under the main frame. So the wait
    is now for a page with no gap, whose record can be complete. A page with a gap fails on the gap, and needs no
    wait.
  - **The fix, design level (`09ca436`).** What the record cannot list is a failure, and the record is made
    complete before it is read:
    - an init script, run before the page's code, notes a record that fills up or is cleared, and each worker
      started, of any kind; a frame is seen from outside, by Playwright;
    - each gap is reported beside the rule's own findings, so every page's walk fails on one;
    - on a page with no gap, each request still open when the check is seen is waited for (Playwright's own request
      events, from before the page loads).
  - **The green (S8-M-64):** 60 of 60 in three engines in 11.8 min (16:04:10 to 16:16:05Z): every page with no gap, and each plant caught. The in-flight plant's fetch was open at the check and waited for in each engine (31.7, 31.5 and 32.5 s).
  - **What stays open.**
    - The wait covers each request Playwright has heard of when the check is seen. A fetch made in the last
      moments before the check, still in flight, might not yet be reported then; this boundary is not measured.
      The plant's fetch starts seconds earlier.
    - A worker that a worker starts is not seen by the page's init script; the engine's worker starts none (read).
    - Playwright blocks service-worker registration in these tests (`serviceWorkers: 'block'`), so that plant shows
      the attempt caught, not a service worker's fetch.
    - The init script guards the page's own code as written: code that calls the prototype's method, or removes the
      listener, would pass. It guards against the site's mistakes, not a page built to evade its test (F-72).
- **S8-M-64. F-107's green, in three engines (measured 2026-12-19).** The fixed spec (blob `17a311b`, committed
  unchanged as `09ca436`) against sites built at `3039041`: `web/tests/before-the-check.spec.mjs` passed
  **60 of 60** in 11.8 min (16:04:10 to 16:16:05Z): the walk; the four pages, each with no gap; and all fifteen
  plants, each caught, the seven new ones by their own gap or fetch. The in-flight plant's fetch was open when the
  check was seen in each engine, and was waited for (31.7, 31.5 and 32.5 s) (`q6/green-record2.log`).
- **S8-M-65. #167's native checks at `09ca436` (measured 2026-12-19).** `tests/web`, `tests/contest` and the
  exactness guard: 166 passed and 2 skipped in 14:19 (16:16:41 to 16:33:24Z; 7:37 at `8d96dca`, the difference
  not explained). `mypy --strict` is clean on 17 code files and 16 test files, and ruff and format on 36 files.
  The four sealed checkers and `sealed_add_only` pass, and `doc_truth` is 20/20 (`q6/native-09ca436.log`).
- **A project rule I broke, caught by CI (2026-12-19, 16:34Z).** At `09ca436` the hooks job failed (run 50511791503):
  `jitter-enforcement` (ADR-016) found the test server's hold, a fixed-delay `time.sleep` without
  `# not-a-retry: <reason>`. The rule is right, and the marker was added (`b9b3e32`; the hook fails on the old file,
  exit 1, and passes on the new, exit 0). My native checks never ran the hooks job's step, which runs over the whole
  tree every hook that no other job mirrors. A local mirror of that step (`close/hooks_job.py`) now runs in them: at
  `b9b3e32` all four such hooks pass, and on `09ca436`'s `serve.py` the jitter hook fails as CI's did.
- **CodeRabbit's review of `b9b3e32` (2026-12-19, 16:48Z; review 6424963394).** One inline item (Minor, F-109) and
  one architecture item (Trivial, F-108).
- **F-108. A third-party file and its manifest entry, changed together, pass under the same commit id (reported
  Trivial for one symptom; widened and measured 2026-12-19).**
  - **The report.** The contest page's sweep of the noble modules picks the served manifest's `vendor` keys by a raw
    prefix, and the fetch guard allows each key's normalised URL. So a served key such as
    `vendor/noble-x/../../../y` makes the worker request a same-origin URL outside the third-party files. The CSP and
    the GET-only guard bound it. Read: true.
  - **Widened.** Nothing in the page checks the manifest's `vendor` section:
    - `verify` checks the repository files against the commit;
    - the worker takes every third-party path and its SRI hash from the served manifest;
    - the lock that pins them (`web/vendor.lock.json`) is not served (`NOT_SERVED`), so no page can read it.

    The worker's header says the browser "refuses altered bytes". It refuses bytes that differ from the served
    manifest, not from the commit.
  - **Measured 2026-12-19** (a scratchpad probe, Chromium 160, a site built at `3039041`). The NumPy wheel was
    repacked with an archive comment: a valid wheel, with other bytes. Its manifest entry's SHA-256, size and SRI
    hash were changed to match. The parity page said "Every file matched", ran NumPy 2.4.6, and showed commit
    `3039041`, as the clean site did.
    - A repository file changed with its manifest entry changes the commit id the page shows. A third-party file
      does not, and those files are the code that computes every number (F-77).
  - **Inside F-72?** A host that rewrites the page's code can fake everything, and `verify_served` checks third-party
    files from outside. But `provenance.mjs`'s own header says that a host rewriting a file and the manifest together
    makes the page compute a different commit id. For third-party files, a change to data alone suffices: no code
    changes.
  - **The fix, in its own pull request after G and the follow-up:**
    - the lock becomes a checked repository file of every page;
    - the worker takes every third-party path and SRI hash from the checked lock, and refuses a manifest whose
      `vendor` section differs;
    - the sweep requests the lock's noble paths.

    Then a changed third-party file needs a changed lock, which changes the commit id. A plant that changes the wheel
    and its manifest entry together must be refused in three engines.
- **F-109. The import guard skipped a script element by a table of the types a browser runs (reported Minor; the
  report measured false; the table removed, `f8f27f6`).**
  - **The report.** `script_kind` matched the whole type against the HTML standard's JavaScript types, so it read
    `text/javascript;charset=utf-8` as data and skipped it. The report said a browser compares the MIME essence and
    runs it.
  - **Measured 2026-12-19** (34 `type` and `language` values, in Chromium 160, Firefox 162 and WebKit 27.2). No
    engine runs a type with parameters. My own recollection that Chromium runs `type="javascript"` was also wrong:
    none does. The guard said "classic" for every value that runs in some engine. It disagreed only on two values
    that no engine runs, and refused both.
  - **What was real.** The guard was sound only through that table, which nothing held to the engines.
  - **The fix.** The guard reads a module script and the import map, its type compared as the standard compares it,
    and refuses every other script element, naming its type.
    - Red at `8cb0bdd`: five plants passed with nothing refused.
    - A new comparison test is red on the old classifier.
    - E-TP-50 records the rule.
    - **Corrected by the seventh review (below):** "its type compared as the standard compares it" was itself wrong.
      `f8f27f6` stripped ASCII whitespace from `module` and `importmap`, which the standard does not do, and which
      Chromium and WebKit do not do either.
- **CodeRabbit's review of `f8f27f6` (2026-12-19, 17:15Z; review 6425104144).** Three Minor threads on
  `tests/web/test_page_imports.py`, each confirmed, widened, and fixed red first (F-110, and F-109 corrected). A second
  review at 17:18Z (6425116984) had an empty body.
- **S8-M-66. How each engine reads `module` and `importmap` (measured 2026-12-19; `q7/module-types.out`).**
  Chromium 160 and WebKit 27.2 do not run `type=" module "`, `"\tmodule\n"` or `"module\f"`, and do not apply
  `" importmap "` or `"\nimportmap\t"`. Firefox 162 strips the whitespace, and runs or applies each. All three run
  `Module` and `MODULE` and apply `ImportMap`. None reads either word after a no-break space.
  - **The standard, checked the same day** (the built-in browser; "prepare the script element", in the page updated
    18 December 2026):
    - step 10 takes the type attribute's value as written;
    - step 11 sets "classic" when the type string, or the value with leading and trailing ASCII whitespace stripped,
      is a JavaScript MIME type essence match;
    - steps 12 and 13 compare the type string with "module" and "importmap" by an ASCII case-insensitive match,
      with no stripping.

    So Chromium and WebKit follow the standard, and Firefox does not. A subagent's first summary of the page said
    step 10 strips. Its verbatim re-read, and my own check, say it does not.
- **S8-M-67. The grammar, probed (2026-12-19; `q7/`).** tree-sitter 0.25.2 with tree-sitter-javascript 0.25.0:
  - reads both of the review's forms, an import after U+2028 or a no-break space, an import after a hashbang or a
    BOM, a regular expression that holds a quote, and an `import()` in a template;
  - flags a missing node as an error (`has_error`), so a module missing a parenthesis is refused;
  - reads `a <!--b` as module code. But at a line's start it reads `<!--` or `-->` as an HTML-like comment (a
    classic script's syntax), and it reads JSX. Inside either, it reads code as a comment or as text.
  - **V8 (Node 24.11.0), the same forms as modules:** any HTML-like comment is refused ("HTML comments are not
    allowed in modules"), on a continued line too. A continued line that looks like JSX runs as comparisons, which
    the grammar also reads as code. So no hidden call was found. The guard refuses an HTML-like comment and JSX
    anyway, rather than rely on that reasoning.
  - A comment inside `import(...)` is one more node in the arguments, so the guard skips comments, and reads the
    first argument as the path when it is a string, before any options.
- **Downloads (S7-D-04's grant), 2026-12-19.**
  - From PyPI, with `pip download --no-deps --only-binary=:all:`, into `q7/wheels/`:
    - `tree_sitter-0.25.2-cp311-cp311-win_amd64.whl`, 127304 bytes, sha256 `56ac6602c7d09c2c507c55e58dc7026b8988e0475bd0002f8a386cce5e8e8adc`;
    - `tree_sitter_javascript-0.25.0-cp310-abi3-win_amd64.whl`, 62975 bytes, sha256 `e5ed840f5bd4a3f0272e441d19429b26eedc257abe5574c8546da6b556865e3c`.

    Both are MIT, typed (`py.typed`), with no runtime dependencies (read from each wheel's METADATA). They were
    installed into the laptop's `.venv` from those files only (`--no-deps --no-index`). CI installs the same
    versions from PyPI, pinned with upper bounds, as `web.yml` pins the job's other test dependencies.
  - CI's kept results for the WebKit failure (run 50514828694, artifact `web-test-results-webkit`, 17977205 bytes),
    by `gh run download`, into a new folder, `q7/ci-webkit-f8f27f6/`. They were read with `python -I`.
- **F-110. The import guard read JavaScript with a pattern (reported Minor, two threads; widened; fixed
  `94ee254` red, `b89d886` green, `7ab15fc` red, `2e3ee42` green).**
  - **The reports.** `import /* c */ '../vendor/z.js';` and `import { a /* it's */ } from '../vendor/z.js';` are not
    read. In the worker, `const p = '...'; await import(p)` is invisible.
  - **Widened, measured.** The pattern also missed an import after U+2028 or a no-break space, read a module that does
    not parse, and missed a literal `import ('...')` or `import/* c */('...')`.
  - **The cause.** JavaScript's lexical grammar (comments, strings, templates, regular expressions, line terminators,
    spaces) decides what is code, and no single pattern follows it. Each earlier fix (F-101: a statement after `;`,
    `}` or a comment) added one more context to the pattern, and the review found the next.
  - **The fix, for the whole class.** The guard parses each module with tree-sitter's JavaScript grammar, and reads
    every `import`, `export ... from` and `import()` from the tree. It refuses:
    - a module the grammar cannot parse;
    - a module with an HTML-like comment or JSX;
    - a path spelled with an escape;
    - in the worker, an `import()` whose path is not a string literal.

    The site's own modules all parse, and its guard results are unchanged: no page imports anything foreign before
    the check, and the worker's unchecked list is the same three modules.
  - **Its limit.** It is still a reading: the grammar is not any engine's parser. Where it could read text otherwise
    than an engine, as code where an engine has a comment or the reverse, the guard refuses what it can name (an
    HTML-like comment, JSX). For the rest, what the browser fetched before the check is measured in each engine by
    `before-the-check.spec.mjs`.
- **F-111. WebKit's clean parity test stalled for 18 minutes on CI (measured 2026-12-19; open).** Run 50514828694 at
  `f8f27f6`, job 155866875083, `ubuntu-24.04`, WebKit 27.2 (`q7/webkit-f8f27f6.log`, `q7/ci-webkit-f8f27f6/`).
  - **What it showed.** The page passed every provenance check, then stayed at "Starting Python (Pyodide)" until the
    spec's 18-minute wait ran out.
  - **The trace.** All 197 requests were answered 200. The last was the NumPy wheel, 3.2 s after the page opened,
    received in 9.3 ms, and nothing was pending after it. The worker posts "Checking the kernel in memory" after
    `loadPackage` and the file writes, and it never did. So it stalled inside `pyodide.loadPackage`, after the
    wheel's download: while unpacking it, or loading and linking NumPy's WebAssembly libraries.
  - **Not this branch.** `f8f27f6` changed no web code. The contest's clean test before it, and the `ulp` plant after
    it, booted the same engine in WebKit and passed (44.7 s and 41.4 s).
  - **How often.** In 27 runs of `web.yml` (all to 2026-12-19), this is the only such stall. The other failure, run
    49306642787 on 2026-12-14, was the native job. Each WebKit job boots Pyodide and NumPy about ten times. No local
    WebKit run has stalled.
  - **Trigger, permission, cause.**
    - The trigger is a stall inside `loadPackage` in WebKit.
    - The permission is that no step of the boot is bounded or announced: the page waits in silence, as Play did
      before F-96's fix.
    - The cause is unknown. It would be settled by timing each phase of `loadPackage` in WebKit on Linux (unpack;
      each library's compile and instantiate) over many boots, and by reading Pyodide's and WebKit's trackers for
      such a hang.
  - **What is done.** The red is named in #167's description. The new head reruns CI. F-96's "wait out loud" is
    widened, in the follow-up, from Play to every page's boot.
- **S8-M-68. #167 at `2e3ee42` (2026-12-19).**
  - Native: `tests/web/test_page_imports.py` 29 passed. These pass, each by its own exit code: `mypy --strict` on
    `tests/web`, ruff, ruff format, `doc_truth`, `gate_surface --check`, `workflow_shape_truth`, the four sealed
    checkers, `sealed_add_only`, and the hooks mirror (jitter 1107 files, contract 6, KV-cache 3, colour 2).
  - Description v11 applied, then pushed (`f8f27f6..2e3ee42`).
  - The three threads were each answered (comments 4989119592, 4989119811, 4989120041) and resolved. The third
    corrects, in public, my earlier claim about the standard.
- **S8-M-69. The native checks at `2e3ee42` (2026-12-19, 17:46 to 17:55Z, exit 0).** pytest: 174 passed, 2 skipped.
  `mypy --strict` passed on 17 and on 16 source files. ruff, ruff format, the four sealed checkers, `sealed_add_only`
  and `doc_truth` (56 PASS, 0 FAIL, 12 SKIP; 20/20 doc claims) all passed. The hooks mirror passed: jitter 1107 files,
  contract 6, KV-cache 3, colour 2. CI at `2e3ee42`: 31 passed, 0 failed, 5 skipped, WebKit included (read through
  the app at 18:05Z).
- **F-112. The worker's inventory left unread any own module reached by `import()` (CodeRabbit's review of `2e3ee42`,
  2026-12-19 17:55Z, Minor; fixed).**
  - **What.** `worker_runs_unchecked` took the static closure from the worker. Then it read each own module's
    `import()` targets, but kept only the foreign ones. So an own module reached by `import()` was never opened: what
    it imported ran unnamed, and a computed `import()` inside it was never refused.
  - **Red, `8352abc`.** Two plants:
    - The worker imports `./extra.mjs` by `import()`. That module imports noble's `hmac.js`, reaches `./deeper.mjs` by
      `import()` (which re-exports the beacon verifier), and imports the worker back. The guard returned `set()`
      where two modules run.
    - A computed `import()` inside `./extra.mjs` was not refused.
  - **Fix, `8ee9c11` (class).** One reading. `static_closure(..., dynamic=True)` follows static imports, and
    `import()` with a literal path, from every own module it reaches by either kind. It refuses a computed `import()`
    in each and stops at a foreign module. Each own module is read once, so a cycle ends. The second reading,
    `dynamic_imports`, is removed.
  - **Results.** The guard's 31 tests pass. ruff, ruff format and `mypy --strict` exit 0. The thread was answered
    (comment 4991444962) and resolved.
  - **No live instance.** The worker's only `import()` is Pyodide's (`worker.mjs`, line 82).
  - **Cause 3's class.** A reading that follows some edges and not others; F-110 was its first instance.
  - **Where else.** The kernel guard does not have it. `imported_but_unscanned` requires the target of every edge,
    static or by name, to be scanned, and reports a target that literals do not settle (read,
    `tests/kernel/test_exactness_closure.py`, lines 627 to 660). The pages' check reads only static imports by design:
    only those run before the check, and `before-the-check.spec.mjs` measures the rest in three engines.
- **S8-M-70. The follow-up's red and green for F-111's permission (2026-12-19, `s8-sturdy`).**
  - **The plant.** `stall` (in `scripts/web/assemble.py`, `PLANTS`) makes the served worker await a promise that
    never settles, in place of `loadPyodide`. It is the step where WebKit stalled on CI, and no error is raised.
  - **The spec.** `web/tests/waiting.spec.mjs` opens every page of the site on the stall site at once. The pages are
    the site's own folders, so a new page is held to the spec without being listed.
  - **Red, `4acf01b`, Chromium.** All five pages showed "Starting Python (Pyodide)", and none set
    `data-waiting="long"` or said it was waiting within 45 s: 10 of 10 fields failed.
  - **Green, `6d273e5`.** The engine client times every wait. While a call is pending, 20 s with no word from the
    worker sets `data-waiting="long"` and reports, through `onWaiting`, the last step the worker named. The default
    report is the page's status line. Play reports a wait for a game's answer where the game is played, in F-96's
    words. Its own timer is gone.
  - **Results.** `waiting.spec.mjs`: 6 of 6 passed in three engines (1.3 min). `play.spec.mjs`: 33 of 33 passed in
    three engines (5.0 min), F-96's test included.
- **F-113. My first fix for F-111 would have told visitors to reload working pages (found 2026-12-20 by reading,
  before measuring; in the follow-up, unmerged).**
  - **What.** The client at `6d273e5` gives every call one patience, 20 s. But the long calls (parity, the budget,
    the contest's reveal, the map's rebuild) are each one Python call that posts nothing until it ends
    (`worker.mjs`, lines 124 to 160). A healthy run can be silent for longer than 20 s. The page would then say "If
    nothing changes, reload the page", and reloading throws away minutes of work.
  - **A second flaw, the same cause.** The waiting text names the last step the worker posted. During a long call,
    that is still the boot's "Checking the kernel in memory", not what the page is doing.
  - **The cause.** What a call does, and how long it may be silent, is known to the page and the worker, not to the
    client that times it. The probe (S8-M-71) measures it.
- **S8-D-11. Each call's patience (2026-12-20; my choice, fixed before the measurement).**
  - **The rule.** A call's patience is the longer of 20 s and 10 times its longest healthy silence. That silence is
    measured on this laptop, in the slowest of Chromium, Firefox and WebKit.
  - **Why 10 is reasoned, not measured.** The slowest device that matters, a phone, was not measured (S8-D-04).
    CI's WebKit and a phone are plausibly 2 to 8 times slower than the laptop.
  - **The step.** Each long call names its own step, so the waiting text names what the engine was doing.
  - **What it leaves for session 9.** Progress inside each long computation would make every silence short, and show
    a visitor how far the work has gone. It needs a progress callback through four Python modules and their tests,
    so it goes to session 9, which owns the phone.
- **S8-M-71. Each call's longest healthy silence, measured (2026-12-20, from 05:13Z; `s8-sturdy` at `6d273e5`, the
  client with one 20 s patience).**
  - **How.** An uncommitted probe spec, `web/tests/zz-probe-silence.spec.mjs`, kept in the scratchpad as
    `q5/zz-probe-silence.spec.mjs`. It wraps the page's `Worker.postMessage` and `onmessage` from before the page
    loads, and timestamps every message both ways. It charges each silence while a call is pending to the call last
    sent (every page's calls are sequential). It counts each time `data-waiting="long"` is set.
  - **The flows.** It runs each page's healthy flow on the clean site, in Chromium 160, Firefox 162 and WebKit 27.2,
    one engine at a time: Play's boot, a game started and two decisions; parity's seven checks; the budget; the
    contest's rehearsal and all 120 days; and the proof page's rebuild.
  - **The machine.** The laptop was on mains power, Balanced plan, Intel i5-12450HX. The operator's OneDrive and Disk
    Cleanup were running, and the native suite took 15:06 against 8:07 the evening before. So these silences may be
    longer than an idle laptop's, which only lengthens the patience the rule gives.
- **F-114. The page guard accepted an `import()` run before the engine's check, and E-TP-42 said it held pages to
  importing "after its engine's check" (CodeRabbit's review of `8ee9c11`, 2026-12-20 05:03Z, Minor; fixed).**
  - **What.** `foreign_before_the_check` read static imports only. An `import()` of a third-party module placed before
    the engine's boot passed it, and a computed `import()` in a page was never refused. The browser spec
    (`before-the-check.spec.mjs`) measures a literal case in three engines; the static guard did not, so the
    sentence in CLAUDE.md claimed more than the guard held.
  - **Red, `878ddfb` (measured).** Seven planted forms, each a page whose order does not show the check done: an
    `import()` before the boot; inside a function; after a boot not awaited; after a boot whose failure is caught and
    not rethrown; after the boot of something not bound to `startEngine`; an own module imported early that imports a
    third-party module statically; a helper module's top-level `import()`. The guard returned `set()` for each, and
    did not refuse a computed `import()`. 8 failed; the positive control passed (vacuously).
  - **Fix, `521fd2e` (class).** An `import()` counts as after the check only in the one form a module's own order
    proves: a top-level statement, outside any function or class, after a top-level `await engine.boot();` (alone,
    or in a `try` whose `catch` ends by throwing, with no `finally`), where `engine` is a top-level `const` bound to
    `startEngine(...)`. Every other `import()` is "early" and is followed through the site's own modules, as static
    imports are. A computed `import()` in a page is refused, so the contest page (and G's proof page) import the
    verifier by its literal path, the same URL and import-map key. E-TP-42 now says what the guard reads, and that
    its earlier sentence overclaimed.
  - **Tried to break it on the real page (measured, in memory).** The contest page with its two imports moved before
    the boot: both found. With its boot's failure swallowed: both found. As served: none.
  - **Results.** The guard's 40 tests pass; ruff, ruff format, `mypy --strict tests/web` and `doc_truth` exit 0.
    Pushed 2026-12-20 ~05:24Z; the thread was answered (comment 4991541361) and resolved. G merged it as `c2e4d12`
    (its 40 tests pass there, the proof page among them).
  - **Cause 3's class again.** A reading that follows some edges and not others, and a sentence that names more than
    the reading holds. Its third instance after F-110 and F-112.
- **S8-M-71, the results (measured 2026-12-20, 05:13 to 05:37Z and 05:38 to 05:40Z; `q5/silence-probe.jsonl`,
  `q5/silence-probe-results.jsonl`; method above).** Each call's longest silence while it was pending, in seconds:

  | Call | Chromium 160 | Firefox 162 | WebKit 27.2 | Slowest | S8-D-11's patience |
  |---|---|---|---|---|---|
  | boot (every page; always after "Starting Python (Pyodide)") | 6.528 | 8.536 | 6.686 | 8.536 | 90 s |
  | play (new 8.909, submit 0.690, results 0.971, each the slowest engine's) | 8.909 | 6.691 | 7.967 | 8.909 | 90 s |
  | parity (all seven checks, one call) | 261.254 | 328.253 | 188.261 | 328.253 | 55 min |
  | budget | 15.742 | 21.349 | 17.809 | 21.349 | 4 min |
  | contest:rehearsal | 0.233 | 0.392 | 0.239 | 0.392 | 20 s |
  | contest:check (all 120 days) | 80.315 | 102.710 | 94.147 | 102.710 | 18 min |
  | proofmap:head | 1.076 | 1.938 | 1.235 | 1.938 | 20 s |
  | proofmap:map | 24.256 | 32.895 | 20.277 | 32.895 | 6 min |

  - **The rule's arithmetic.** Ten times the slowest, at least 20 s, rounded up (never down) to 5 s below two minutes
    and to whole minutes above. So parity's 3282.5 s became 55 min.
  - **A second run, for Play's results.** The first run placed two of a game's four decisions, so it never reached
    `results`. A whole game was played in each engine afterwards, alone on the laptop (05:38 to 05:40Z).
  - **Conditions.** During the first run my own short work ran alongside: the page guard's tests (twice), ruff,
    `mypy --strict tests/web` (twice), `doc_truth`, two merges and a fetch. Each lasted seconds. Any slowing it
    caused only lengthens the patience the rule gives.
  - **F-113, measured.** In Firefox, the first run's alarm count was valid (F-115, next). There the 20 s client said
    "still waiting" once on each of four healthy pages: parity, the budget, the contest and the proof page. Only Play
    was quiet. In Chromium and WebKit the count was 0, but there the watch could not see (F-115), so 0 is not
    evidence there.
- **F-115. The watch I wrote for F-113's guard was blind in two engines (found 2026-12-20 by the probe; in the
  follow-up, unmerged; fixed before it was committed).**
  - **What.** The watch, and the probe's own count, started a `MutationObserver` on `document.documentElement` from a
    Playwright init script. Measured at 05:38Z by a third probe (`q5/zz-probe-init.spec.mjs`, uncommitted):
    - In Chromium and WebKit, `document.documentElement` was `null` at that point (`readyState` "loading").
      `observe(null)` threw a TypeError, so the watch never started, and a set `data-waiting` went unseen.
    - In Firefox the root already existed ("HTML"), and the same watch saw the change.
    - A watch on `document` itself saw it in all three.
  - **How it showed.** Through a 261 s silence in Chromium, the first probe counted no alarm, while Firefox's rows
    counted one on each long page.
  - **Fix (class).** The watch observes `document` and reads each record's target. `waiting.spec.mjs` becomes its
    positive control: on the stall site, the watch must see the alarm in every engine. So the guard is shown able to
    fail before any result rests on it.
  - **Cause 2's class.** Behaviour assumed, not measured: an engine's state at init time, taken as the same in all
    three. And a guard whose failure was never shown, which the positive control now makes impossible to miss.
- **F-116. The page guard took any `startEngine` as the engine's (CodeRabbit's reply to `521fd2e`, comment
  4991547416, 2026-12-20 05:30Z; fixed).**
  - **What.** F-114's fix accepted an `import()` after `await engine.boot();` where `engine` was a top-level `const`
    bound to a call of anything named `startEngine`. A module with a `startEngine` of its own, whose `boot` checks
    nothing, passed it.
  - **Red, `78febe4` (measured).** Two plants: CodeRabbit's module, and one that imports its `startEngine` from
    another own module. The guard returned `set()` for both. (The red's first commit had a line over 100 characters;
    amended before it was pushed.)
  - **Fix, `0d4865c`.** The module must import `startEngine`, by that name and without renaming, from
    `engine/client.mjs`. A module that also declares the name fails before any of its code runs, so each top-level
    use is then the client's.
  - **Tried on the real contest page (in memory).** As served: nothing found. With a `startEngine` of its own, or the
    client's renamed on import: both imports found.
  - **What the guard still does not read, said in its place.** It reads a page's form, not whether its code is
    honest. A module that replaced `engine.boot`, or the `Worker` the client builds, before the boot would pass it.
    Those are changes to our own pages, which review sees; `before-the-check.spec.mjs` measures in each engine what
    a page actually fetches before its check.
  - **Results.** 42 passed; ruff, format, `mypy --strict tests/web`, `doc_truth` exit 0. Pushed with the red at
    ~05:49Z; replied in the thread (comment 4991599881), which stays resolved.
  - **Cause 3, its fourth instance.** A reading that takes a name for the thing it binds.
- **F-117. The page guard took an engine a `try` declared itself for the real one (CodeRabbit's review 6428741358 of
  `8984f8b`, comment 4991726642, 2026-12-20 06:28Z; fixed).**
  - **What.** The guard accepted a `try` whose body held `await engine.boot();` anywhere, and compared only the
    name. A body that declared its own `engine` first, or hoisted a function of that name and gave it a `boot`,
    ended the `try` without the real engine booting; the import after it then ran before the check.
  - **Measured in Node 24** (the session scratchpad's `lock/shadow/a.mjs`): the hoisted form ran past the `try` with the real engine
    never booted.
  - **Red, `46f6c7d`.** Two plants beside the binding cases, CodeRabbit's and the hoisted form: the guard returned
    `set()` for both.
  - **Fix, `1f0a677`.** A `try` counts only when `await engine.boot();` is its only statement, so it declares
    nothing. The real pages' `try` blocks hold the boot alone. 44 passed; ruff, format, `mypy --strict tests/web`,
    `doc_truth` exit 0. E-TP-42 and the guard's docstrings say the form exactly. Pushed ~06:33Z; replied in the
    thread (comment 4991741551).
  - **The same review's architecture item** was F-108, confirmed and answered on the pull request
    (issuecomment-7881966500): fixed on its own branch, to open once #167 merges.
  - **Cause 3, its fifth instance.** The same grain as F-116: a name taken for what it binds, here across a block's
    scope. A review of `1f0a677` was requested at 06:35:42Z.
- **S8-M-72. F-113's red and green, and F-115's positive control (2026-12-20, `s8-sturdy`).**
  - **The guard.** Each page's healthy-run test watches `data-waiting` from before the page loads
    (`web/tests/waiting-watch.mjs`) and fails if it was ever set: parity's clean test, the budget's 3-s test, the
    contest's 120 days, the proof page's rebuild, and Play's day by keyboard.
  - **F-115's positive control, at the 20 s client (`6d273e5`'s sites).** `waiting.spec.mjs`, now also asserting
    that the watch saw the alarm on the stall site: 6 of 6 in three engines, 2.1 min (05:39:24 to 05:41:38Z).
  - **Red, `c116c95`, Chromium, 05:41:38 to 05:49:16Z.** contest: failed, "a healthy run never says it is still
    waiting (F-113)", expected 0, received 1, every other assertion passed; parity: the same. Budget, Play and
    proof passed: in Chromium their silences stayed under 20 s on that run (the proof page's rebuild took 24 s in
    the probe, on a busier laptop). G's native checks ran alongside.
  - **Green, `a1ac301`.** CALLS in `engine/client.mjs`, by S8-D-11 on S8-M-71; a call with no entry is refused; a
    silence runs from the worker's last word; each long call names its step. Checked first against a fake clock
    (the session scratchpad's `q5/client-check2.mjs`, uncommitted): a quiet boot reported at 90 s, not 89 s; a short call sent while
    parity runs does not shorten parity's 55 min; a word from the worker ends the report; with nothing pending,
    nothing is timed.
  - **The whole suite at `a1ac301`, three engines: 186 of 186 passed** (S8-M-74, below).

#### F-108, fixed in its own pull request (2026-12-20)

- **Branch `fix/vendor-from-the-lock`** (worktree `s8-lock`, local). Cut at #167's head `8984f8b`, to be moved onto
  main once #167 merges; main `2648c8d` is an ancestor of `8984f8b`, so the trees agree.
- **The cause, widened by asking where else it lives:** the page took three served manifest fields that no commit
  binds: `vendor` (every third-party path and SRI hash the worker fetched by), and `anchors.kernel` and
  `anchors.confirmatory_commit` (shown as the simulator's folder and the confirmatory run's commit). `anchors.sealed`
  was already pinned (P7). `groups` stays the host's: F-99 requires the files a page's trust rests on. `plant` is a
  test label and vouches for nothing.
- **S8-M-73, red** (Chromium 160, sites at `d488d66`, 06:11:39Z): the plants `vendor-both`, `vendor-manifest`,
  `lock-unloaded` and `anchors` each reached `done` where the tests expect `refused` (4 failed). A probe at
  about 06:15Z:
  - `plant-vendor-both`: done, verdict equal, commit `d488d66`, the clean commit, with the repacked wheel loaded;
  - `plant-anchors`: done, and the page labelled "The simulator's folder (synapse_kernel)" with `908dc9fe...`,
    which is `git rev-parse HEAD:synapse_web`, not the kernel's `d9018729...`.

  Natively at `d488d66`, `test_every_page_loads_the_lock` failed (contest, parity and store lacked it), and so did
  `test_the_page_pins_the_same_anchors_and_lock_as_the_build`.
- **The page's logic, checked in Node** before the browser run: its mapping of the real lock equals
  `assemble.lock_vendor_mapping`'s, 23 files. Each case was refused and named: an entry changed, an entry added,
  the section missing, a `__proto__` key, the lock unloaded, both anchors changed, and a `__proto__` anchor.
- **Green `d02579a`:** native `test_assemble` 15 passed, and with `test_groups` and the import guard 61; ruff,
  format, both `mypy --strict` runs and `doc_truth` (20/20) pass, each by its own exit code. In Chromium 160, on
  sites built at `d02579a` (06:23:31 to 06:25:41Z), 11 of 11 passed in 2.0 min: the four plants, each refused by
  name; parity's byte, vendor and reference plants; the contest's `noble` and `noble-hashes` plants; and Play's
  whole day by keyboard and with the CSP on.
- **`3f20324`:** the worker's refusal said a refused URL was "not in the manifest", the rule before F-108. It now
  names the rule it holds fetches to: neither a file of the page's group nor one the checked lock pins. The import
  guard and the builder's tests pass (57).
- **Measured since:** the native suite at `3f20324` (S8-M-75), and the whole browser suite at `9823d3c`, after #167 merged (S8-M-76), both below.

#### #167 merged; F-118 found and removed; G opened (2026-12-20)

- **S8-M-74. The follow-up's whole browser suite at `a1ac301` (measured 2026-12-20).** Sites built from
  `a1ac301`, 05:51:03 to 05:54:40Z. Then 186 of 186 passed in Chromium 160, Firefox 162 and WebKit 27.2, one
  worker, no retries, port 8971, 05:54:40 to 07:22:24Z (1.5 h). The slowest files: parity (7.3 to 9.7 min per
  engine), the contest (6.5 min in Firefox) and Play (6.3 min in Chromium).
- **S8-M-75. F-108's native checks at `3f20324` (measured 2026-12-20, 06:28:40 to 06:51:10Z).** `tests/web`,
  `tests/contest` and the guard: 189 passed, 2 skipped, in 20:24. `mypy --strict` found no issue in 17 code files
  and 16 test files. Ruff passed, and format found 36 files already formatted. The four sealed checkers,
  `sealed_add_only`, `doc_truth` (20/20) and the local mirror of CI's hooks job each exited 0. The mirror ran
  jitter over 1107 files, contract over 6, kv-cache over 3 and color-spec over 2.
- **F-118. The page guard passes a page whose own code writes over its engine's boot (CodeRabbit's review
  6428785754 of `1f0a677`, comment 4991764105, 2026-12-20 06:42Z; removed at run time).**
  - **What.** A page that writes its own `boot` over the engine's passes the guard. It may write it by
    assignment or by `Object.defineProperty`, before its `await engine.boot();`. The awaited boot is then not
    the check. The guard's docstring had named this as outside what it reads.
  - **Where else it lives (measured at `1f0a677`, in memory).** CodeRabbit's two plants pass the guard. So do two
    more of the same cause. One is a function declared after the boot and hoisted, which writes the boot and is
    called before it by a statement that names no engine. The other is a page that replaces `Worker` before
    `startEngine` runs.
  - **The proposed static rule, tried and refused by measurement.** CodeRabbit's sketch refused a boot after any
    earlier statement that names the engine. Applied in a working copy, it made the guard refuse the real
    contest page: `contest.mjs` declares `async function reveal(engine, lastDay, bootstrapJs)` before its boot.
    `test_no_page_runs_a_third_party_or_repository_module_before_the_check` failed, naming
    `repo/scripts/beacon/confirm_core.mjs` and `vendor/noble-hashes/sha2.js`. The copy was then restored.
  - **The answer** (comment 4992495500): a sound static rule needs scope resolution and call tracking, and would
    still miss the `Worker` form, so the cause is removed at run time. CodeRabbit agreed (comment 4992499350):
    its proposed scan "was wrong". The thread is resolved, and the fix is in the follow-up.
  - **Red, `edf506c`, on the follow-up's branch** (the clean site built from it, Chromium 160). Three plants in
    `web/tests/before-the-check.spec.mjs` rewrite the contest page's module in flight: one by assignment, one by
    `Object.defineProperty` and one by a hoisted function. All three failed at "the page fetched nothing from
    vendor/ or repo/". With no check at all, the page imported `vendor/noble-hashes/sha2.js` and its helpers, and
    in two plants also `legacy.js`, `utils.js` and the verifier `repo/scripts/beacon/confirm_core.mjs`.
  - **Fix, `3dd77f9`.** `startEngine` returns `Object.freeze(...)`. A write to the engine then throws where it is
    made, the page stops in its boot's `try`, and it imports nothing.
    - **Green:** 9 of 9 in Chromium 160, Firefox 162 and WebKit 27.2, in 15.6 s.
    - **Each engine's own message matched `/read.?only|redefine/i`.**
    - **Updated with it:** the guard's docstring and E-TP-42 name the form left to review and the browser
      spec: a page that patches the globals the client uses, such as `Worker`.
  - **The cause.** A form taken for what it proves: the guard reads the order of a page's statements, and that
    order proves the check only if the page leaves its engine alone. The engine now refuses to be changed. Cause
    3's class, at a new grain: what a page's own code can change at run time.
- **#167 merged as `170c423` at 10:27:16Z: 31 checks passed, 5 skipped** (read from GitHub's check runs for the
  head `1f0a677`). Merged by `--match-head-commit`.
- **G opened as #168 at 10:27:50Z, head `3219d06`.** That head merges `main` into `2da3fab`, and its tree equals
  `2da3fab`'s (measured: an empty `git diff`). Its CI is running.
- **S8-M-76. F-108's branch, synced with `main` as `9823d3c`.** The guard, `test_assemble` and `test_groups` gave 63
  passed. Ruff, format (36 files), `mypy --strict` on the tests and `doc_truth` (20/20) each exited 0. The whole
  browser suite runs from 10:28:18Z: sites built in 72 s, then five spec files in three engines on port 8991.
- **The follow-up, synced with `main` and G (measured).**
  - Merging `main` (`558b198`) left one failure. The follow-up held G's proof page from before `c2e4d12`, which
    imported the verifier through a computed path, and #167's final guard refuses that: "proof/proof.mjs has an
    import() whose path is computed".
  - G's merge `c2e4d12` had already changed it to a literal path, so merging G's head (`64228b9`) fixed it. Then
    the guard, `test_groups` and `test_assemble` gave 65 passed, and every web module parsed.
  - F-118's two commits follow.

#### G's first review: F-119 removed, F-120 found, F-100 raised again (2026-12-20)

- **CodeRabbit's first review of #168** (review 6429696536 of `3219d06`, 10:38:46Z) made three points: one inline,
  on `synapse_web/proofmap.py`, and two architecture findings in the review's body. Each was checked in code
  before any change.
- **F-119. The refusals G added had no test that plants them (inline comment 4992539890; removed).**
  - **What.** `head()` refused six things and `recompute()` two, and no test planted any of them: the one
    negative test replaced the analysis. The repository's own rule says a new check comes with a test that plants
    the violation it refuses, and that fails without it.
  - **Where else it lives (read).** The page's own three checks in `proof.mjs` had no plant either:
    - a signature that does not verify;
    - seeds that disagree;
    - a map recomputed from another signature.

    And the page called each one "The check could not run", where it is a refusal of what it was given.
  - **Fix.** `98d3182` (tests and plants, red in the browser) and `3b4ce41` (the page names the three as
    refusals).
    - Ten native tests plant each of the mirror's refusals: one change to one file of a copy of what it reads,
      after the copy unplanted passes. Each matches its own refusal's words, so another guard cannot pass it.
    - Three plants (`proof-signature`, `proof-seed`, `proof-substituted`), each with a native test of what it
      changes, and a browser test each in `web/tests/proof.spec.mjs`.
  - **The cause.** A check taken as working because it was written: cause 2, behaviour assumed and not measured,
    at the grain of a guard.
- **S8-M-77. Each guard removed in turn (measured 2026-12-20, 10:50:12 to 10:52:02Z).** A script removed each of
  the mirror's ten guard conditions in turn, ran that guard's test, and restored the file. Each half of the two
  two-part conditions was removed on its own. All 10 tests failed, and the file was restored byte for byte.
- **S8-M-78. Can one commit's assembly rules rebuild another's manifest? (measured 2026-12-20, about 10:56Z).**
  The rules of `main` (`170c423`, exported from git) and of G (`3219d06`) were each run against four commits:
  - **`main`'s rules:** #164's merge `6012d7b` and #166's merge `2648c8d` raise `AssembleError`
    ("synapse_web/contest.py is not in 2648c8d"). `main` and G each rebuild, G's with 3 groups and 190 files.
  - **G's rules:** every commit before G raises (`contest.py`, or `jsondiff.py` for `170c423`). G's rebuilds
    with 4 groups and 328 files.
- **F-120. `verify_served` judges a served commit by the clone's assembly rules, not the commit's own
  (CodeRabbit's architecture finding on #168; open).**
  - **What.** `verify_served` rebuilds the manifest a served commit implies with `page_groups` and
    `build_manifest` imported from the clone's working tree.
    - When the clone is newer than the site, the rebuild raises an uncaught `AssembleError` for a file the
      older commit lacks.
    - When the clone is older, the rebuild succeeds with the wrong groups. `verify_served` then reports
      `groups`, `files` and `trees` as "not what commit ... implies" on an honest site (read: the three are in
      `DETERMINED`).
  - **Since when.** Older than G: `main`'s own rules cannot judge a site built before #167 (S8-M-78).
    CodeRabbit said the merge base did not require G's modules. That is true, but it requires #167's.
  - **The cause.** A reference computed by another version of the rules that made the thing checked. The fix
    judges each served commit by its own assembler, read from git at that commit. It touches `verify_served`
    and the deploy procedure, which session 9 owns, so it gets its own pull request.
- **F-100, raised again (CodeRabbit's other architecture finding; no change).** In WebKit, the verifier the page
  imports is bound to the bytes the worker checked only by the host serving the same file twice. A host that
  would do otherwise could equally serve a different `proof.mjs`, which no engine pins (F-72). The page's limits
  section says it cannot vouch for itself, and names the outside checks. The canary stays the operator's
  decision.
- **S8-M-79. The follow-up's native checks at `3dd77f9`** (measured 2026-12-20, from 10:38:29Z, 23:03 for pytest).
  - 213 passed and 2 skipped.
  - mypy found no issue (19 code files, 17 test files), and the four sealed checkers, `sealed_add_only`,
    `doc_truth` and the hooks mirror each exited 0.
  - Ruff refused one line of the stall plant (F-111, `4acf01b8`) at 110 characters, over the limit of 100, and
    format would rewrap it. Formatted in `ce93ef7`; ruff then passed on all five folders.
  - The follow-up's native checks had not run since that commit.
- **S8-M-80. The proof page's three checks, each removed in turn** (measured 2026-12-20, 11:24:24 to 11:25:51Z, in
  Chromium, on port 8951). A temporary spec, never committed and deleted afterwards, routed `proof/proof.mjs`
  with one check line removed. It ran on each plant site built at `3b4ce41`.
  - Without the signature check, `proof-signature` is still refused, by the seed check after it: "JavaScript
    and the run derive different seeds".
  - Without the seed check, `proof-seed` gives a mismatch, and the bootstrap's results file is refused.
  - Without the substitution check, `proof-substituted` is verified. That check is the only one that sees a map
    recomputed from another signature.
- **S8-M-85. F-108's whole suite at `9823d3c`** (measured 2026-12-20, 10:28:18 to 11:24:03Z, on port 8991). It
  passed 162 of 162 in 54.4 minutes, with one worker and no retries. G's two 3-test Chromium runs overlapped it
  (11:02 to 11:06 and 11:07:52 to 11:09:56Z), and no test failed. F-108 was opened as #169.
- **F-120, removed on its own branch** (`fix/verify-by-its-own-commit`, worktree `s8-verify`, off `main` at
  `170c423`).
  - **The fix.** `verify_served.check()` judges a site with the verifier of the commit the site names. It
    exports that commit's `scripts/web` with `git archive`, and runs its `verify()` in a fresh `python -I` with
    git in the clone. `main()` calls `check()`, and `verify()` is unchanged.
  - **Red, `819fa8e`.** A test builds this commit's site from git and serves it. It then checks the site with
    this process's `page_groups` changed, as a newer clone's or an older one's would be.
    - With the newer rules, it raised `AssembleError`.
    - With the older rules (S8-M-81, measured on their own at 11:16Z), `files` and `groups` were reported as
      "not what commit ... implies".
  - **Green, `4f7f97d`.** 16 passed and 1 skipped.
- **S8-M-82. A site of #166's merge `2648c8d`** (measured 2026-12-20, 11:20:33 to 11:20:56Z). The site was built
  by `2648c8d`'s own assembler and served. The clone's verifier, run in process as before, raised
  "synapse_web/contest.py is not in 2648c8d". `check()` found the site exact.
- **S8-M-83. Trying to break the first fix before it left the laptop** (red `0a73e23`, measured 11:31:16 to
  11:32:21Z). The served commit now chose which code runs. Four weaknesses followed from that:
  - GitHub serves a fork's commit to anyone who fetches it by name, and the refusal said "fetch it". A hostile
    host could have had a fork's code run on a stranger's computer.
  - Any name git accepts was taken.
    - An option-shaped name reached `git archive --format=tar --remote=file:///elsewhere scripts/web`. Real
      git's `cat-file`, which runs first, would have refused that one.
    - So did a symbolic name, an abbreviation and a number.
  - The manifest was read twice: once to choose the verifier, and once by it. A deploy landing mid-check
    could pair one commit's rules with another commit's site, which is F-120 again.
  - The command printed no commit, and an old commit's site is exact for that commit.

  Seven new tests failed on it, each on its own property.
- **Removed in `ec33c03`.**
  - The manifest is read once, and handed to the commit's verifier as its `get` for `manifest.json`.
  - The commit must be a full object name.
  - It must be in HEAD's history before any of its files are read.
  - A verifier whose `verify()` takes no `get` (`2be93b7`) is refused by name.
  - The command prints the commit it judged.

  The tests: 23 passed and 1 skipped. CLAUDE.md gains E-TP-54.
- **S8-M-84. Real history** (measured 2026-12-20, 11:35:43 to 11:36:20Z). Each site was built by its own
  commit's assembler, served, and checked by the command.
  - `2648c8d` was exact.
  - G's unmerged `3b4ce41`, standing for a commit from elsewhere, was refused before any of its code was read.
  - `2be93b7` was refused by name.
- **A diagnosis that turned out wrong: my own first fix.** `4f7f97d` was right about the cause but wrong about
  trust. It treated any commit in the clone as code safe to run. Attacking it before it left the laptop
  found this.

#### G's second review, and F-120 opened as #170 (2026-12-20)

- **S8-M-87. F-120's native checks at `ec33c03`** (measured 2026-12-20, 11:36:47 to 11:55:38Z).
  - pytest: 197 passed and 2 skipped, over `tests/web`, `tests/contest` and the guard.
  - mypy found no issue (17 code files, 16 test files). Ruff check passed, and ruff format found 36 files
    already formatted.
  - The four sealed checkers, `sealed_add_only`, `doc_truth` and the hooks job's steps each exited 0.

  F-120 opened as #170 at about 11:57Z.
- **CodeRabbit's review of #168's `3b4ce41`.**
  - Its first attempt was cancelled on its side, 11:14:41 to 11:20:32Z: "GitHub repository audience changed or
    could not be verified". It had written its feedback, but published none of it.
  - Asked again at 11:40:58Z, it finished at 11:48:19Z with two findings, F-121 and F-122. On F-119's thread it
    agreed that the separate `head()` tests make a call from the analysis plant unnecessary.
  - Its two architecture findings were answered on the pull request: F-100 needs no change, and F-120's fix
    is #170.
- **F-121. The mirror-plant tests break on a checkout that writes CRLF (CodeRabbit, comment 4992793387;
  removed).**
  - **What.** `_planted_mirror` applied the plants to `synapse_web/proofmap.py`'s working-tree bytes. No
    `.gitattributes` rule pins that file (`git check-attr`: `text` and `eol` unspecified), and Git for Windows
    writes CRLF by default. This machine's system configuration sets `core.autocrlf=true`. The file was LF here
    only because it was born in this worktree; `assemble.py` beside it is `w/crlf`.
  - **S8-M-86.** Measured 11:59:06 to 11:59:38Z, with the file checked out by `git -c core.autocrlf=true
    checkout` (`i/lf w/crlf`).
    - Before: the signature and substitution plant tests failed with `AssembleError` ("occurs 0 times ... not
      once"). The seed plant passed, because its results file is `-text`.
    - After `746d790`, which reads the source as text: 3 of 3 passed.
    - The file was then restored to LF, and the worktree was clean.
  - **The class.** `test_assemble` applies every plant to git's blobs, the contest tests parse compact JSON,
    and the sealed files the tests copy are `-text`. So this was the one instance among the web tests (read).
    Cause 4: a condition of the machine running the test, outside the test's control.
- **F-122. A published signature that is not hexadecimal bytes ended as an error, not a refusal (CodeRabbit,
  comment 4992793390; removed).**
  - **What.** The page decoded the signature with `confirm_core`'s `hexToBytes` before verifying it.
    `hexToBytes` throws on anything that is not lowercase hex of even length, so the page stopped with "The
    check could not run". No false pass was possible: nothing after the decode ran.
  - **Red, `a949eef`.** A new plant, `proof-signature-hex`, names the signature one digit short, with a native
    test of what it changes and a browser test. In Chromium (12:02:05 to 12:02:45Z): `Expected: "refused"
    Received: "error"`.
  - **Green, `e284d1f`.** The decode sits inside a guard and refuses by name: "the published signature is not
    lowercase hex of even length". 1 passed in 15.5 s.
  - Cause 2, beside F-119: the page assumed what an input would be, and did not plant the other case.
- **#168 pushed at `e284d1f` at 12:06:27Z**, its description updated first while CodeRabbit was idle. Both new
  threads were answered and resolved. The proof spec runs in three engines locally from 12:07Z.


#### #168 merged; the reviews of #169 and #170; F-123 to F-125 (2026-12-20)

- **S8-M-88. G's proof spec at `e284d1f`, in three engines** (measured 2026-12-20, 12:06:53 to 12:21:02Z). 36
  passed in 14.1 minutes, 12 per engine, with sites built from `e284d1f`.
- **#168 merged at 12:33:38Z, as `0f3ad05`.**
  - CodeRabbit's review of `e284d1f` passed with no thread. It made one architecture finding, F-123.
  - CI showed 32 checks passing, none failing and 5 skipped. The head held main (`170c423`), and the merge
    was made with `--match-head-commit`.
- **F-125. An annotated tag's full name passed every guard of the outside check (CodeRabbit on #170, comment
  4992863832; removed).**
  - **What.** `^{commit}`, the ancestry check and a path in the tree each peel a tag to its commit. So the
    command ran the tag's commit's verifier, and printed the tag's name as the commit it judged. No foreign code
    could run, because the commit still had to be in HEAD's history. The harm was a wrong name in the one line
    a stranger compares.
  - **Red** (12:11:07Z). The test makes a real annotated tag in a clone made with `--shared`, so this clone
    gains nothing. The tag passed, and its commit's verifier ran.
  - **Green, `b651462`.** `check()` requires `git cat-file -t` to say `commit`. The tag is refused by its type,
    and git runs neither `merge-base` nor `archive`.
  - **Its cause, 2.** Git's behaviour was assumed, not measured: I took `^{commit}` for a type check, and it
    peels.
- **The same review: the not-JSON refusal had no test that plants it (comment 4992863831).** A test now serves
  `b"{"`.
  - **S8-M-89.** With the handler removed, the test failed with `JSONDecodeError`. The file was restored byte
    for byte.
  - This was a gap in the tests, not a weakness: the handler was there.
  - The test file passed 25 and skipped 1. Both threads were answered and resolved, and #170 was pushed at
    12:15:49Z.
- **F-124. A served group could name paths outside `repo/`, and the worker fetched them before any check
  (CodeRabbit on #169, comment 4992795587; removed).**
  - **What.** The worker allowlisted `repo/<path>` for every path of its served group, unchecked. Then
    `verify()` fetched every path (`fetchAll`) before checking any of them against the manifest (read,
    `provenance.mjs` lines 184 and 189). So a path like `../x` was fetched outside `repo/`.
  - **The class.** It is F-108's: a served field that no commit binds decided what the page did before
    anything was checked. The worker is `verify()`'s only caller. It is also the only code that builds a fetch
    URL from a served field: here, and after the check from the checked lock. The pages import fixed paths.
  - **Red, `f381807`.** A manifest plant, `groups-outside`, adds three paths to every group, one in each
    spelling a URL parser normalises: `..`, a backslash, and a percent-encoded `..`.
  - **S8-M-90** (Chromium, 12:20:55 to 12:21:20Z). The unfixed worker fetched all three:
    `/plant-groups-outside/planted-outside-1`, `-2` and `-3`.
  - **Green, `8eeb6dd`.** Each path is resolved exactly as the fetch would resolve it. Only a URL strictly
    inside `repo/` is allowed. Otherwise the manifest is refused, naming each such path, before the fetch guard
    is installed and before any fetch.
  - **Its cause, 8.** The check took its fetch list from the thing it checks.
  - **S8-M-93. The targeted run at `8eeb6dd`, in three engines** (measured 12:24:15 to 12:48:07Z). The run covered
    `before-the-check.spec.mjs` and the parity spec's plant tests, on sites rebuilt from `8eeb6dd`: 93 passed in
    23.7 minutes.
- **F-123. `assemble --commit C` built C's files by this checkout's rules (CodeRabbit's architecture finding on
  #168's `e284d1f`; removed).**
  - **S8-M-91.** G's assembler, asked for `170c423`, stopped with `AssembleError: synapse_web/jsondiff.py is
    not in 170c423...`, and wrote nothing.
  - **S8-M-92, the worse form** (measured 12:27:26 to 12:27:47Z). Main's assembler built F-108's commit
    `9823d3c` with exit 0, and the site named that commit. But its `contest`, `parity` and `store` groups left
    out `web/vendor.lock.json`, which `9823d3c`'s own assembler includes and its own page requires. That is the
    `lock-unloaded` plant, built silently as if genuine.
  - **Its cause, 9**, on the build side: a rule applied at a version other than the one that made the thing.
    With F-120 removed from the check and F-123 from the build, both commands that hold a site to its commit's
    rules now use that commit's own code.
  - **Red, `792b326`** (12:30:20Z). Three tests. Each makes the other commit in a clone that shares this one's
    objects.
    - The other commit's assembler marks its manifest. The mark was missing: this checkout's rules built the
      site.
    - A failing assembler of the other commit gave exit 0, not 3: it never ran.
    - HEAD's in-process build passed, as it should both before and after.
  - **Green, `66d6c8b`** (12:32Z). All three pass.
    - A commit other than the running code's own is built by its own assembler, exported from git and run in a
      fresh `python -I` on this clone.
    - HEAD's site is still built in this process.
    - The export is one function, `export_own_code`, which `verify_served` now uses too.
    - E-TP-54 now reads "never judge or build".
  - **Merged with main (#168) as `ecd669c`, cleanly.**
  - **S8-M-94. Native checks at `ecd669c`** (measured from 12:35:26Z).
    - pytest: 238 passed and 2 skipped in 1251.98 s, over `tests/web`, `tests/contest` and the guard.
    - mypy-1, mypy-2, ruff check and ruff format each exited 0.
    - The four sealed checkers, `sealed_add_only`, `doc_truth` and the hooks job's steps each exited 0.
- **Merge previews against `0f3ad05`.**
  - #170 is clean.
  - #169 conflicts in two places:
    - `page_groups`, resolved as G's proof group with the lock in every group;
    - the provenance header, F-86's sentence beside F-108's item 5.

    Git's automatic part was checked: `VERIFYING` is main's `contest` and `proof`; the plant lists are unions;
    the proof page takes its anchors from `verify()`, never from the manifest.
  - The follow-up conflicts in `assemble.py`.

### The close: check the checks (2026-12-20, 16:11Z, to the record's merge)

The close's gate is S8-D-12. Its working notes are in the session's working files; this section records what
it measured, found and decided. The close looked for two causes across the whole project: **cause 9**, a rule
applied at a version other than the one that made the thing checked, and **cause 8**, a reference taken from
the thing it checks. Its checklist was The Update Framework's attacks and Certificate Transparency's split
view.

#### The gate, and the first measurements (2026-12-20, 16:11 to 17:25Z)

- **The re-measure** (16:11 to 16:38Z, read only). `origin/main` was `0f3ad05` (#168). #170's remote head was
  `b651462`, #169's `9823d3c`, the record's `92354ff`; the follow-up was local only. Every worktree was clean,
  and the preservation snapshot was `15f381d03b8eebcc`. F-93's job took 4 min 19 s, 5 min 4 s and 6 min 7 s on
  three runs that day, from GitHub's job times: its 45 minutes is the job's time limit, not its length.
- **About 16:35Z, the gate was approved** (S8-D-12).
- **16:40Z: #170 updated.** Its title became "fix(web): a site is judged, and built, by its own commit's rules
  (F-120, F-123)", its description was grepped for private strings, and `ecd669c` was pushed. The note on F-123
  was posted on #168.
- **S8-M-95 (C9-a, measured 16:42:52Z).** In a scratch worktree at `0f3ad05`, never pushed:
  - on clean `main`, the four sealed checkers and the add-only gate each exit 0;
  - with `DEVIATIONS.md`'s earlier text rewritten (`d63764c`), the checkers exit 0 and the pull request's own
    gate exits 1;
  - with the gate's `SEALED` constant also moved (`76acdfa`), all five exit 0;
  - `main`'s copy of the gate (`git show origin/main:...`, run with `-I`) exits 1 on that tree.

  So the seal checks judged a pull request by the pull request's own copy of their rules: **F-126**, below.
- **S8-M-96 (measured about 17:00Z).** The repository is public, its owner is a user account, and
  `GET /repos/<owner>/<repository>/actions/policies` answers `{"total_count":0,"policies":[]}`.
- **Research (B0, one read-only subagent; each load-bearing claim then opened by me).**
  - **Checked:** GitHub blocks `pull_request_target` in public repositories from 2026-12-02, unless an Actions
    event policy allows it (GitHub's changelogs of 2026-11-02 and 2026-12-02). Neither says what a blocked run
    looks like.
  - **Checked** (2026-12-20): Cloudflare Pages redirects `/d/index.html` to `/d/`.
  - **Read** (2026-12-21): `actions/checkout`'s `repository` input defaults to `github.repository`, the base
    repository (its `action.yml`).
- **S8-M-97 (C9-b, measured about 17:20Z).** A walk of every import statement with `ast`, deferred imports
  included, from each blind-listed tool on `0f3ad05`:
  - `scripts/check_run/__main__.py` reaches 49 repository files, and `scripts/proof_map/__main__.py` 47. Each is
    in `SHA256SUMS-W`, `-C`, `-D1` or `-BLIND`. Outside the standard library they use only NumPy, `py_ecc` and
    PyYAML.
  - `.github/confirm/{plan,relays,shape}.py` reach only themselves.
  - Negative control: `scripts/web/verify_served.py` reports all five of its files unstamped.
  - So C9-b is refuted: these tools' rules cannot differ between versions unless a stamped file changes.
    Third-party versions are cause 6.
- **S8-M-98 (measured about 17:25Z).** What a blocked `pull_request_target` run looks like, from a public
  repository's history (webiny-js, `assignMilestone.yml`).
  - Before 2026-12-02 there were 53 runs: 52 succeeded and 1 was cancelled. From that date there were 47: 35
    `startup_failure` and 12 successes.
  - Run 50281311909 is a `startup_failure` with no job, and a check suite with no check run, on pull request
    6468's head. That pull request's checks do not list it, and its merge state is clean.
  - So a blocked run is silent on the pull request: there is no red check (the cause is inferred from the dates).

#### #170's later reviews, and its merge (2026-12-20, 16:51Z, to 2026-12-21, 10:13Z)

CodeRabbit reviewed #170 three more times. Each finding was verified in the code before it was fixed.

- **F-127. `tarfile`'s `extractall(filter=...)` exists only from Python 3.11.4, while the project allowed any
  3.11** (CodeRabbit, thread `PRRT_kwDOR7DHks7GtwQX`, Major).
  - `export_own_code` called it, and `verify_served` reaches it too.
  - **Red `4cfb73a`** (2 failed). **Green `166d8b3`**: a Python without the filter is refused by name, and
    `requires-python` is `>=3.11.4` (19 passed).
  - `scripts/verdict/fault_proof.py` line 205 makes the same call on `main`; the floor covers it.
  - Its cause is 2: the method's existence was assumed for the whole 3.11 line.
- **F-128. The refusal of a commit with no assembler had no plant** (thread `PRRT_kwDOR7DHks7GtwQa`, Minor).
  - `611b0f9` plants it. With the refusal removed, the test fails ("DID NOT RAISE").
  - A gap in the tests: the refusal was there.
- **F-130. Web CI's outside check of each plant site accepted any exit 1** (CodeRabbit's security-architecture
  review, Minor).
  - `verify_served` exits 1 for any difference, and also when the commit's own verifier does not finish.
  - Found here, and worse: `verify()` reports "the served site is a test build with the plant ..." for every
    plant site. So the served label alone made exit 1, and the step never showed that the planted file was
    refused.
  - **Red `0bbea8d`** (10 failed, 1 passed: the reader's negative control).
  - **Green `e12eca3`** (36 passed, 1 skipped). `verify_served --expect-refusal TEXT` passes only if the
    commit's own verifier returned a difference that starts with TEXT. TEXT may be neither empty nor the plant
    label. `web.yml` names the two refusals it expects.
  - Its cause is 8: the step took the evidence for a refusal from a label of the thing it checked.
- **S8-M-102 (measured about 05:40Z, 2026-12-21).** Sites built from `e12eca3` with every plant, served on two
  free ports:
  - the clean site gives exit 0, exact;
  - the byte plant gives exit 0, finding "repo/synapse_kernel/release/objective.py is not the file at ...";
  - the vendor-manifest plant gives exit 0, finding "manifest field 'vendor' is not what the lock at ...";
  - the byte site checked with the vendor text gives exit 1, so the expectation is specific.
- **F-131. The assembler ran another commit's own assembler with no ancestry check** (same review, Minor
  security).
  - `verify_served` already required the commit to be in HEAD's history; `assemble.py` did not, and its test
    built a commit outside it.
  - **Red `8e52d6f`**: a merely fetched commit's assembler ran. **Green `39057e3`**: the same rule as
    `verify_served`'s, refused by name before any of that commit's code runs (`test_assemble.py`, 21 passed).
  - Its cause is 3: one entry point was guarded, not every path that runs another commit's code.
- **F-133. The check's own refusal came back as the verifier's difference** (thread `PRRT_kwDOR7DHks7G1q-c`,
  Minor).
  - The wrapper refused a verifier with no `get`. That text came back in the list of differences, so
    `--expect-refusal` could match it although nothing had judged the site. An ancestor's verifier, `2be93b7`'s,
    has no `get`.
  - **Red `7fc8017`** (1 failed; the positive control, a planted verifier that judged, passed).
  - **Green `cfc10ef`.** The wrapper prints `{"judged", "problems"}`; `check()` requires exactly those keys; only
    a list that a verifier judged becomes differences.
  - Its cause is 8: the expected refusal was matched against text the check wrote itself.
- **F-135. F-133's guards on the verifier's reply had no plants** (thread `PRRT_kwDOR7DHks7G2Ljz`, Minor).
  - `e777c58` plants six malformed replies: not an object, a key missing, a key added, `judged` not a boolean,
    `problems` not a list, a problem not text. Each is refused plainly, never as a difference.
  - **S8-M-103.** With each guard removed in turn, its plant failed: the object check (not an object), the key
    check (a key added, a key missing), the boolean check, the list check, the text check. The file was then
    restored, and `git diff` was clean.
  - A gap in the tests: the guards were there. E-TP-54 gains a sentence.
- **Native checks**, each step by its own exit code. Every step exited 0 each time:
  - at `166d8b3`: 241 passed, 2 skipped;
  - at `39057e3`: 254 passed, 2 skipped (800 s);
  - at `cfc10ef`: 256 passed, 2 skipped (591 s).

  At `e777c58`: the test file passed 44 with 1 skipped; ruff, both `mypy --strict` runs, `doc_truth` and
  `readme_gen` exited 0.
- **#170 merged at 10:13:51Z on 2026-12-21, as `04f92bd`**, by `--match-head-commit e777c58`.
  - CI on `e777c58`: SYNAPSE CI, Truth Gates, Web, Seals, Pre-commit hooks and Integration all passed; 24 checks
    passed and 4 were skipped.
  - Every thread was answered and resolved.

#### CodeRabbit's configuration, and the end of its trial (2026-12-21, 04:34 to 09:35Z)

- **04:34Z.** Before the close went on, the operator asked for CodeRabbit's configuration "to the highest
  frontier".
- **S8-M-99 (measured).** On #170's head `ecd669c`, the five custom pre-merge checks in `.coderabbit/` ran as
  check runs of their own: 3 succeeded and 2 were skipped by path. So those documents took effect, although
  CodeRabbit's connector listed no custom check.
- **S8-M-100 (measured).** #163 to #170 drew 64 inline CodeRabbit comments, 61 of them in five code folders.
  None was a style linter's.
- **F-129. A pull request could weaken its own review** (read through CodeRabbit's connector).
  - The repository's configuration source was "auto", so a same-repository pull request was reviewed under its
    own `.coderabbit` files. Its cause is 9, at the reviewer.
  - The remedy was a setting, not a file: a named source branch (`main`), or the default branch with
    configuration changes from pull requests turned off. That is the operator's decision.
- **#171** (`chore/review-guidance`) held the new guidance.
  - Red `8d6ca86` (3 failed, 27 passed); green `12bd9b9` (30 passed).
  - S8-M-101: CodeRabbit's preview resolved the new policy completely.
  - CodeRabbit's review of `12bd9b9`, under its own new rules, ran seven custom checks and left 11 Minor comments.
    All 11 were true.
  - Red `6bf3be2` (5 failed, 42 passed); green `6dd7a05` (48 passed); five corrected guidance sentences in
    `2595b58`, each checked in the code. All 11 threads were answered and resolved.
- **About 07:00Z, the operator ended the trial:** "The CodeRabbit trial has ended ... No CodeRabbit here after"
  (S8-D-13).
  - #171 was closed unmerged at 09:35:10Z, and its branch is kept.
  - F-129 is moot while CodeRabbit is off. If it returns, its configuration must come from `main`.
- **Who found the close's weaknesses.**
  - CodeRabbit found six: F-127, F-128, F-130, F-131, F-133 and F-135. Two of them, F-128 and F-135, are gaps in
    the tests.
  - The close's own census and attack passes found five: F-126, F-129, F-132, F-134 and F-136. F-136 came from
    attacking F-126's fix from the attacker's side before it was pushed.

#### The census of cause 9

The search covered every line on `main` (`0f3ad05`) that runs git:
- `show`, `archive`, `cat-file`, `ls-tree`, `diff`, `rev-parse`, `merge-base`, `rev-list`, `log`, `checkout`,
  `worktree`, `read-tree`, `ls-files` and `grep`;
- `_git(` and `"git",`;
- in Python, shell, YAML, JavaScript and TypeScript files.

It found 187 lines in 51 files, plus every `actions/checkout` step's `ref:`. Each site is classified by whose
rules it applies.

| Site | Whose rules it applies | Verdict |
|---|---|---|
| `scripts/web/assemble.py --commit C` | C's own assembler, exported from git, only for a commit in HEAD's history | Was F-123 and F-131; fixed in #170 |
| `scripts/web/verify_served.py` | The served commit's own verifier, only from HEAD's history | Was F-120; fixed in #170 |
| `seals.yml` with `scripts/audit/sealed_add_only.py` | The pull request's own copy | **F-126**: `main`'s rules (#173) |
| `frontend.yml`'s visual gate | A branch named at checkout time, resolved in this repository | **F-132** (#172) |
| CodeRabbit's configuration | A same-repository pull request's own files | **F-129**: moot while CodeRabbit is off |
| `scripts/verdict/fault_proof.py`, `docs/truth/instruments/fault_injection.sh` | C's own code, from `git archive C`; HEAD's cases, applied as anchored edits that fail by name | Correct |
| `scripts/attempt_ops/blind_sums.py`, `scripts/truth/make_freeze_c.py`, `make_freeze_w.py`, `scripts/attempt_ops/*.sh` | HEAD's, reading git as data | Retired writers; every line they wrote is recomputable from git alone |
| `scripts/audit/benchmark_truth.py` | HEAD's rule; an older prediction read as data | Correct: comparing history with HEAD's claim is its purpose |
| `scripts/confirm/`, `scripts/check_run/`, `scripts/proof_map/`, `.github/confirm/` | Frozen or blind-listed | C9-b refuted (S8-M-97) |
| `mutation.yml` | The pull request's own | By design: a pull request's CI gates its own change |
| Other checkouts (`uplift.yml`, `uplift-cost-probe.yml`, `regenerate-truth-docs.yml`, `frontend-lockfile-regen.yml`, `cd-gcp.yml`, `ci.yml`, `integration.yml`, `publish-audit-anchor.yml`) | An immutable commit id, or HEAD | Correct |
| `web/tests/*.spec.mjs` | HEAD's, on HEAD | Correct |

**The enumeration guard (B3) was not built.** A direct enumeration found 71 lines in 28 files outside sealed files
and tests. But it misses helper calls (`verify_served` reaches git through `assemble._git`), and it counts
docstrings. A name-only fixed point over-matches, finding 204 "helpers". An honest guard needs helper detection
that resolves imports, so it goes to session 9 with this table as the record.

#### The census of cause 8, and split view

| # | What a served value or a check could decide | Verdict |
|---|---|---|
| C8-a | `manifest.groups`: the host chooses which genuine committed files a page loads | **Refuted, by reading.** Leaving a file out fails loudly, by name, on every page. No committed file shadows the standard library or is imported implicitly: the only root-level module is `conftest.py`, and there is no `sitecustomize`, `usercustomize`, `.pth` or `org/`. The folders a page lists are loaded whole. A guard for this premise, a planted `json.py` as its control, goes to session 9 |
| C8-b | The outside check read each page where no visitor does, and followed redirects silently | **F-134**, fixed red first |
| C8-c | Split view: `verify_served` names itself (`User-Agent: synapse-verify/1`), and its address and timing differ from a visitor's | **A limit no code removes.** Stated in its docstring (`98a4160`). Session 9's front page carries the same sentence to visitors |
| C8-d | Rollback, or an indefinite freeze: a page shows the commit it verified, but not that commit's date | **To session 9:** show the verified commit object's committer date. A change to the pages now would need another whole browser run |
| C8-e | Endless data: every fetch reads a whole body | **A denial of service, never a false pass.** `web.yml`'s jobs stop at 30, 60 and 15 minutes. Recorded |
| C8-f | `_headers`: the tests match a rule against the file served, Cloudflare against the address | **Latent:** the file holds only `/*`, on which both agree. A guard added (`1d752d5`) |
| C8-g | The plant label | **Refuted.** Shown with `textContent` only (`parity.mjs` line 63), and nothing branches on it |
| C8-h | The worker's own start (`provenance.mjs`, `hash.mjs`, two `noble-hashes` modules, Pyodide's loader) is not checked in the page | **The documented limit, F-72:** a hostile host can rewrite the worker anyway. Only `verify_served` checks those files, and a careless host's corrupt file would show as a failure, not by name |
| Review | F-130: a CI step took a status that the plant label alone produced as the plant's refusal | Fixed in #170 |
| Review | F-133: the check's own refusal was read as the verifier's | Fixed in #170 |
| Attack pass | F-136: the commit being checked decided what its checkout showed the checkers | Fixed in #173 |

- **F-134 (C8-b). The outside check read pages where no visitor does, and followed redirects silently.**
  - **What.** `verify_served` read each page at its file's path (`parity/index.html`). But every link in the
    committed pages names a folder (`./parity/`, `../`), and Cloudflare Pages redirects `/d/index.html` to `/d/`.
    The test server serves both addresses from one file, so nothing could see a host that answers the folder
    with other bytes. The check also followed redirects without a word, to any host. And an address answering an
    error stopped it with urllib's error, which names no address.
  - **Red `7786be9`**, three failures, each as designed:
    - a host that answers `parity/` with a page of its own: "exact";
    - a host whose every address redirects to the commit's own site elsewhere: "exact";
    - a file answering HTTP 404: the check stopped with an `HTTPError`.

    `tests/web/test_page_links.py` holds the premise (every page link names a folder, read from git's blobs),
    refuses four plants, and passes.
  - **Green `906f4d7`.** Each page is read at its folder. The opener follows no redirect: a redirect is named
    with its target, and any other error status with its address, and the check goes on to the other files. A
    refused manifest stops the check, naming the refusal. The docstring states the limit: a host can answer
    another spelling of an address differently, so the pages link only to the addresses read. 9 passed in the
    targeted run, and 111 passed with 1 skipped over four files. E-TP-56.
  - **C8-f's guard, `1d752d5`.** `tests/web/test_headers_rules.py` holds every `_headers` rule to a plain path,
    or one ending in `*`, with no placeholder or host. It also holds every page's file and folder address to the
    same headers. Six planted rules are each refused for their own reason; `/parity/*` passes. 8 passed.
  - **Merged with `main` (#170) as `4751a0b`**, and C8-c's sentence added in `98a4160`.
  - Its cause is 8, at the boundary: the check read a description of the site (its file paths), not the site as
    visitors reach it.

#### F-126 and F-136: the seal checks (#173)

- **F-126. A pull request was judged by its own copy of the seal rules** (S8-M-95).
  - **Why.** `seals.yml` runs on `pull_request`, so GitHub ran the pull request's own copy of the add-only gate and
    of the four checkers. The protected path, `SEALED`, lives in the unsealed gate file.
  - **Red `98eeb3c`** (22 failed, 18 passed, as designed).
  - **Green `d963d94`** (43 passed over the three test files):
    - `sealed_add_only.py --head <commit>` judges a commit as git objects, without checking it out, and refuses by
      name, with exit 2, anything that is not a commit.
    - A new workflow, `seals-base.yml`, runs on `pull_request_target`, so `main`'s copy of the workflow, the gate
      and the rules judges the pull request's commit, fetched as data. Only then is that commit checked out, to
      run the four checkers with `-I`. The gate has just shown those checkers to be `main`'s bytes. The token
      reads only; there is no secret and no persisted credential; event values reach the shell through `env`
      only.
    - `seals.yml` gains a step that runs `main`'s copy of the gate on the same commit. It needs no owner setting,
      and it stops a pull request that changes the gate alone.
    - `gate_surface` reads a `pull_request_target` workflow as conditional, naming the event policy.
    - `blocking-steps.yaml` declares both seal jobs `all_steps: true`. E-TP-55.
  - **The native checks at `d963d94`:** every step exited 0, and `tests/verify` gave 703 passed, 8 deselected and
    2 xpassed (37 minutes).
  - **#173 opened at 09:34:48Z.**
  - **The owner's step (S8-M-96, S8-M-98).** `seals-base.yml` does not run until the owner allows the
    `pull_request_target` event for it, in the repository's Actions policies. A blocked run is silent, so the
    job must not become a required check until it has been seen running. Without that setting, `seals.yml`'s new
    step still runs `main`'s gate.
  - Its cause is 9.
- **F-136. The commit being checked decided what its checkout showed the checkers** (found about 09:50Z, by an
  attack pass on F-126's fix before it was pushed).
  - **What.** Git writes a checkout through the checked commit's own `.gitattributes`. So a commit can store a
    frozen file as other bytes and mark it `working-tree-encoding=UTF-16LE`. Git then writes the sealed bytes to
    every checkout, while git itself, and every archive of the commit, holds other content.
  - **S8-M-104** (measured, the planted commit `0c240a63b4db`, never pushed). It stores `synapse_kernel/drive.py`,
    a file of freeze W, as its sealed bytes read as UTF-16LE and stored as UTF-8.
    - F-126's gate exits 0 on it: nothing in the sealed folder changed.
    - On an ordinary checkout the file shows its sealed bytes, and all four checkers exit 0.
    - On a checkout with no attributes the file shows the stored blob. Freeze W exits 1, and freeze C exits 1
      with 2 failures; the seal and deviation 1 exit 0.
    - The clean base, checked out with no attributes, passes all four.
  - **Red `a3bc6e7`** (4 failed, 12 passed, each as designed).
  - **Green `7469e10`.** Both seal workflows make the checkout the checkers read with no attributes and no
    line-ending conversion: `git -c core.autocrlf=false --attr-source=<the empty tree> worktree add`. The empty
    tree is written by `git hash-object -t tree -w /dev/null`. The planted commit is refused by freeze W, naming
    the file, and by freeze C, in both workflows. A clean commit passes every checker. 47 passed over the three
    seal test files; the gates exited 0, and `bash -n` exited 0 for the new steps. E-TP-58.
  - **Why an honest commit is unaffected.** Every `.gitattributes` on `main` sets only `text`, `-text` or
    `eol=lf` (measured: 3, 8 and 3 uses). On Linux each of those writes a committed blob's bytes unchanged, so the
    attribute-free checkout of an honest commit holds the same bytes as the ordinary one (inferred from git's
    rules; measured on the clean base above).
  - Its cause is 8: the checkers read the commit through rules the commit itself supplied.
- **S8-M-105. #173's CI failed on a clone it assumed was whole** (CI on `d963d94`, job 156674294221).
  - Two seal tests failed at `git checkout --detach` (exit 128): `test_seals_yml_refuses_a_pull_request_that_moves_its_own_gate` and
    `test_seals_yml_passes_a_pull_request_that_changes_nothing_sealed`.
  - The cause: CI checks the repository out shallow (one commit), and a clone made with `--shared` or `--local`
    from a shallow repository gets no alternates. So a commit made only in the test's own origin never reached
    the clone ("fatal: unable to read tree").
  - Reproduced in a depth-1 clone: 5 failed, 11 passed at `7469e10`. With the commit fetched by its id from the
    test's origin, 16 passed. E-TP-59.

#### F-132: the visual gate tested a branch by name (#172)

- **What.** `frontend.yml`'s visual gate checked out `ref: ${{ github.head_ref }}`, a branch name.
  - The name resolves when the step runs, and in this repository, because `actions/checkout` defaults to the base
    repository. So a push made after the event was tested, and reported on the event's commit.
  - A fork's pull request was tested on whatever this repository held under the fork's branch name.
- **Red `ad5c1be`.** `tests/verify/test_checkout_refs.py` reads every workflow's checkout steps as YAML.
  - A checkout must use a reviewed form of ref, each named with the commit it names. A branch name is refused,
    and so is the pull request's head in a workflow with the base repository's rights.
  - The committed workflows give exactly one refusal, the visual gate's. Twelve planted checkouts are each refused
    for the reason planted, and each reviewed form passes.
- **Green `23801a6`** (16 passed). The gate checks out `github.event.pull_request.head.sha || github.sha`.
  - Generated baselines are pushed only to a branch of this repository, by its full name (`refs/heads/...`),
    never forced, so a branch that moved since the event refuses the push.
  - A fork's run says it cannot commit them back. The branch name and the head repository reach the shell through
    `env` only. E-TP-57.
- **Live.** On #172's own run, the visual gate fetched and checked out `23801a6` by its id.
- **Four `frontend.yml` jobs failed for causes that predate #172.**
  - Playwright does not support Chromium on `ubuntu-26.04` (E-TP-33's territory, the operator's #132).
  - `pnpm audit` found high-severity advisories. The same jobs fail on the operator's pull request runs, for
    example 48770791813, and failed on `main`'s last two push runs of `frontend.yml` (2026-11-01).
- **#172 stays open (S8-D-15).**
- Its cause is 9.

#### Nothing private is committed

- **S8-M-106 (measured 2026-12-21).** The gate expected two lines in session 5's record and three strings in
  this one. `main` held more.
  - There were 50 home paths with the operator's name in three unsealed design documents:
    `.kiro/specs/decision-quality-proof/SESSION_PROTOCOL.md` (1), `tasks.md` (1) and
    `docs/decision-quality-proof-blueprint.md` (48, on four lines).
  - A second GitHub account's name appeared in four files: CLAUDE.md's E-S12-10, `HANDOFF.md`, `docs/truth/LOG.md`
    and `tasks.md`.
  - None of these files is in a sums list, and no script reads them except the spec ledger census, which parses
    `tasks.md`.
  - Outside the repository's address, the owner's handle appears only in the confirmatory run's signed evidence:
    567 uses in 684 files under `docs/truth/confirm/`, which never change.
- **The guard, `tests/verify/test_nothing_private_committed.py`.**
  - **What it refuses.** Any tracked text file holding a home path with a name in it, in five forms: Windows',
    Git Bash's (`/c/Users/<name>/`), WSL's, macOS's and Linux's. It also refuses the owner's handle anywhere but
    the repository's address.
  - **What it exempts.** The machine accounts that the deploy and CI files name are exempt, and so is the run
    evidence from the handle rule.
  - **How it avoids publishing a name.** It reads the owner's handle from `origin`, so it publishes no name. A
    failure prints only `path:line`, because a CI log is public.
  - First version: red `e93684e`; green `7d93045`, which replaced the five strings the gate named. It listed the
    three design documents by their counts, until the operator decided.
  - **No exception (S8-D-14).**
    - Red `8091057` (3 failed, 23 passed): the tree's 50 home paths, and the two new forms.
    - Green `1a11bf1` (26 passed). The names are replaced by `<user>` and by neutral words, or by `<account>`
      where the name was part of a resource's name. Every changed line differs from the old one only by that name
      (9 line pairs, measured).
    - `doc_truth`, `readme_gen`, `ledger_gen`, `gate_surface`, `workflow_shape_truth`, `required_checks_truth` and
      the spec ledger census exited 0; `verify_claims` gave 57 PASS and 0 FAIL; the four sealed checkers and
      `sealed_add_only` exited 0.
- **S8-M-107. The guard's first green failed in a fresh worktree.**
  - A fresh worktree of `7d93045` gave 1 failed, 22 passed. The guard's own file held 7 planted home paths that
    its list did not name.
  - The run recorded at that commit as 23 passed is not reproduced, and its cause is unknown.
  - The planted examples are now joined at run time, so the guard reads its own file with no exception.
- **Git's history still holds every replaced string.** Rewriting published history was not considered: it would
  change every commit id this record and the seals cite.

#### The last landings, F-137 and F-139 (2026-12-21 and 2026-12-22)

- **#169 merged at 05:30:37Z on 2026-12-22, as `25688ce`.** At `1186298` its browser run here passed 102 of 102 in
  three engines, and its native run gave 264 passed and 2 skipped. `main`'s own web run for the merge failed in WebKit
  only, on the stall of S8-M-115.
- **#173 merged at 06:02:58Z, as `74c66e2`: 19 checks passed, 4 skipped.** It holds F-126, F-136 and S8-M-105's fix.
- **#174 merged at 06:09:50Z, as `efe8b89`: 24 checks passed, 4 skipped.** It holds F-134.
- **F-137. A workflow's trigger can leave out files that its jobs run** (found by B6, the gate F-93 asked for).
  - **S8-M-108 (measured on `04f92bd`).** Following each workflow's commands to every file they import or name:
    `kernel.yml` missed 141 files, `policy.yml` 12, `verdict.yml` 9, `web.yml` 3 and `beacon.yml` 2. `proof.yml`
    misses 2 and is blind-listed, so those are pinned as a known limit, not repaired.
  - **Red `5ad0c15`** (5 failed, 20 passed: exactly those five workflows). **Green `803b705`** (25 passed).
    `tests/verify/test_workflow_triggers.py` holds every path-filtered workflow to the rule. E-TP-60.
  - Its cause is 3. F-93 was its first instance and closes with it, in #176.
- **S8-M-109. The stack's checks, run here at `2d9ef76`** (05:36 to 05:53Z). `mypy`, the four sealed checkers,
  `sealed_add_only`, the hooks and the test files the stack changes all exited 0 (349 passed, 2 skipped).
  `GATE_SURFACE.md` was stale, and `a28fdc7` regenerates it.
- **F-139. F-118's own browser test counted the worker's imports as the page's** (CI on `a28fdc7`, job 157399401619:
  2 failed, 72 passed, in Chromium).
  - Chromium lists a module worker's static imports in the page's record (E-TP-48). This test read that record
    directly, not through the helper its neighbours use. So it failed whenever those imports finished before it read.
  - The page was right: it had stopped, and had fetched nothing.
  - **S8-M-110.** With the read held back three seconds, the old test fails 3 of 3 in Chromium. The corrected one
    (`93dc338`) passes 9 of 9 in three engines, read at once or late, and fails 9 of 9 when the engine's freeze is
    removed.
  - Its cause is 3: a rule known to one test was not used by the next.

- **S8-M-115. WebKit's stall came back, twice in one run, at the same step** (F-111's cause, still open). Run
  50981587675 on `main` at `25688ce`, job 157390729652: 66 passed, and two of Play's tests waited 3 minutes for a page
  that never became ready.
  - **The traces.** In both, all 87 requests were answered 200. The last was the NumPy wheel, about 2 s after the
    page opened, and the page still said "Starting Python (Pyodide)" at the end. F-111's stall stopped at the same
    step: inside `pyodide.loadPackage`, after the wheel's download.
  - **How often.** Three stalls, in 2 of the 46 WebKit jobs that have finished. Each job starts Python many times. It is
    Playwright's WebKit on Linux: Safari is unmeasured.
  - **For a visitor.** A reload recovers it. Since #175 the page says that it is still waiting, and what to do.
  - **A remedy to try, not built:** the page restarts its engine by itself while it is still starting. No game exists
    yet, and Play's promise of no request begins only when it is ready.

#### F-138: the sealed world treats as unforeseeable what its own data shows can be foreseen

**Exploratory.** It tests no claim, reads no confirmatory seed and changes nothing sealed. The confirmatory result
stands: no superiority was shown.

- **What.**
  - In the release world each day's demand level is "an independent draw no policy can see before the day" (F-44).
    Not knowing it is most of what calm conditions cost (F-45).
  - That spread was fitted as whatever is left after each series' weekday mean. The fit read sales and stock-outs only
    (`scripts/world/fit_release_world.py::load`, six columns). The same file also holds each day's discount, holiday
    and activity flags, and weather. The fit never read them.
  - So the one-time test asked whether SYNAPSE's agents, run as simple fixed policies, could beat a tuned rule in a
    world where the largest thing to win was out of reach by construction. Session 6 came close to saying so, and expected the null (F-43 to F-46). It took the
    independence as a fact of demand. It is an assumption of the fit.
- **S8-M-111. How much can be foreseen in the real data.** `docs/truth/instruments/foresight.py <train.parquet> 0.2 7`:
  9,051 series in 179 stores of FreshRetailNet-50K. It learns on days 28 to 61 and scores days 62 to 89, in-stock days
  only. The number is the share of day-to-day variance a forecast removes, against one that is given each series' own
  90-day mean. Ranges are 95%, resampling stores.

  | The forecast knows | 1 day ahead | 2 days ahead |
  |---|---|---|
  | Past sales, all stores | 24.6% (22.2 to 27.2) | 17.2% (15.4 to 19.1) |
  | + discounts and holidays | **46.6%** (44.3 to 48.6) | **40.6%** (38.3 to 42.6) |
  | + weather as it turned out | 46.9% (44.7 to 48.9) | 39.4% (37.2 to 41.3) |
  | Own store's sales only, + discounts and holidays (`own`) | 43.0% (40.4 to 45.4) | 38.1% (35.4 to 40.5) |

- **S8-M-112. In a shop the model has never seen,** from that shop's own records, discounts and holidays.
  `foresight_new_shop.py`, same arguments: 59 shops, 3,156 series.

  | The model was learned | 1 day ahead | 2 days ahead |
  |---|---|---|
  | on other shops | **41.8%** (37.9 to 45.5), better in 98% of shops | **36.6%** (31.7 to 40.7), 93% |
  | on this shop alone | 25.7% (22.4 to 28.8), 88% | 18.4% (14.6 to 22.7), 76% |
  | on this shop alone, by a small regression | 27.4% (23.7 to 30.3), 90% | 19.6% (15.4 to 22.8), 85% |

- **S8-M-113. What it is worth on the sealed world, in simulation.** `foresight_value.py . 32 1012`; the frozen kernel
  is only read, and the seeds are development seeds. Money per store-day, on a store selling about 3,823 a day;
  standard errors in brackets. N is the normal shelf life and L the short one.

  | | N | L |
  |---|---|---|
  | The tuned rule's own cost | 188.6 (4.93% of sales) | 395.1 (10.34%) |
  | + a forecast that explains 40% | -17.6 (1.2) | -28.1 (1.5) |
  | + a forecast that explains 47% | -23.6 (1.4) | -37.2 (1.5) |
  | Told every day's level | -56.3 (1.9) | -85.8 (2.3) |
  | Instead: one safety factor for the whole store, weekday and hourly profile kept | +145.5 (2.4) | +183.9 (2.5) |
  | Instead: one safety factor, average daily sales only | +171.3 (3.0) | +242.9 (3.1) |

  The sealed margin for a material win is 14.527 in both. On average a forecast of the strength measured above clears
  it. And the tuned rule, which this project built as the opponent, beats a simpler way of ordering by ten times that
  margin or more.
- **Where this is weak.**
  - The data is one Chinese chain over 90 days, with one split in time. The "unseen" shops belong to the same chain,
    in the same weeks.
  - Stock-out days are left out, and series are chosen by their 90-day mean. Discounts are taken as known two days
    ahead.
  - The money is simulated, with the sealed world's assumed prices. The forecast is injected at a set strength, not
    computed from the world. The two simpler rules are this session's own stand-in for practice, at their best factor
    on the seeds they are scored on, which favours them.
- **Status: suspected, open.** What would settle it: a forecast fixed in advance, and scored once on data that neither
  this project nor the forecast has seen, with the ordering simulated on those real days.

#### S8-M-114: where the work went

Measured with git from the one-time test (`5592eef`, 2026-12-11) to the stack's tip.

- **Pull requests:** 46 merged since 2026-11-18. Of the 21 merged between the test and #169, one (#166, Play) gives a
  visitor something to use.
- **About 18,800 lines added:**

  | Part | Lines |
  |---|---|
  | Browser tests | 6,447 |
  | Gates, workflows and build tooling | 4,620 |
  | Browser engine, checks, and the proof and contest pages | 4,365 |
  | Other | 1,930 |
  | What a visitor uses | 1,130 (6%) |
  | Records | 302 |

#### The final account (for a reader who saw none of the work)

**What session 8 was for.** To put the frozen simulator, and the evidence of its one-time test, in a visitor's own
browser, beside a game (Play) that sends nothing anywhere.

**Acceptance** (the prompt's Section 7):

| Item | Result | Evidence |
|---|---|---|
| Parity: a browser gives the laptop's exact numbers | Met in Chromium, Firefox and WebKit, on Windows and Linux | S8-M-14, S8-M-42; #163 |
| Provenance: each page checks the files it runs, and refuses a changed one | Met. The pages state what this cannot prove (F-72, F-76, F-100) | S8-M-14, S8-M-37; #163, #167 to #170, #174 |
| Budget: a simulated day in 3 s | Met: at most 0.23 s on the laptop and 0.275 s on the CI runner. The phone is unknown (S8-D-04) | S8-M-17, S8-M-42 |
| Play: a playable day, and no request once it is ready | Met | S8-M-20, S8-M-41; #166, #175 |
| Contest: its result can be checked in a browser | Met, as a rehearsal | S8-M-37; #164, #167 |
| Guard: the exactness rules cover all the code the pages run | Met | #162, #163, #168 |
| The close | Met when this record merges | this section |

**Scorecard P32 to P38.** Six rows end level: each met its target, and none is claimed as beyond (P32, P33, and P35 to
P38). P34, speed, is beyond its start on the laptop (0.19 to 0.22 s a day against 0.26 s, the same replicate), and
behind on the phone, which nobody measured.

**Causes, one row each.** Every finding from F-70 to F-139 is in exactly one row. Its own entry above holds the evidence
and, for a fix, the test that failed before it and passed after it.

| Cause | Findings | Now |
|---|---|---|
| 1. Checked against the code, not the sealed text | F-70, F-79, F-80, F-99 | Removed: one test for each output a sealed text names |
| 2. Behaviour assumed, not measured | F-73, F-74, F-75, F-76, F-77, F-84, F-85, F-88, F-102, F-109, F-113, F-115, F-119, F-122, F-125, F-127, F-128, F-135 | These instances removed or stated as limits. No guard can remove the habit |
| 3. Scope by a list, not by what runs | F-71, F-89, F-91, F-93, F-97, F-101, F-103, F-104, F-105, F-106, F-107, F-110, F-112, F-114, F-116, F-117, F-118, F-131, F-137, F-139 | Removed: import closures and the browser's own record replace the lists |
| 4. Test conditions outside the test's control | F-78, F-87, F-121 | Removed |
| 5. An exchange designed as if it could not fail | F-90, F-92, F-94, F-96, F-98, F-111 | Removed. Why WebKit sometimes stalls while it loads NumPy is unknown (S8-M-115) |
| 6. Drift outside the repository | F-82, F-83 | Open: CI does not install from a lock file |
| 7. A sealed list's designed exceptions, unknown to its reader | F-86 | Removed |
| 8. A reference taken from the thing it checks | F-108, F-124, F-130, F-133, F-134, F-136 | Removed |
| 9. A rule applied at another version | F-120, F-123, F-126, F-129, F-132 | Removed, except F-132, which waits in #172 (S8-D-15) |
| Suspected: the fit's leftover variance taken as a fact of demand | F-138 | Open: the next session's starting point |
| Found, not fixed: no page says that a reload recovers it | F-95 | The next session |
| Not weaknesses: limits the pages state, or designs confirmed | F-72, F-81, F-100 | Recorded |

**Who found the close's fourteen.** CodeRabbit found six (F-127, F-128, F-130, F-131, F-133, F-135). The close's own
work found seven (F-126, F-129, F-132, F-134, F-136, F-137, F-138), and CI found one (F-139).

**Diagnoses that were confident and wrong,** kept because each cost time:
- F-49's cause, which was really F-73;
- F-90, judged complete twice before F-92 and F-94;
- F-96's first design;
- F-98's premise, and F-102's "cannot be told apart";
- F-103's copy of the server's rules, which F-104 replaced by asking the server;
- F-120's first fix, which had F-125's fault;
- F-93's "45 minutes a run", which is a time limit: the runs took 4 to 6 minutes;
- this account's first count of merged pull requests, 171, which counted every merge commit: it is 46.

**Not achieved, or unknown.**
- The phone's speed (S8-D-04), Safari itself, and a real host's behaviour.
- A person who has never seen SYNAPSE reading any page.
- Why the browser is 1.9 times faster than the laptop's own Python.
- Whether anything here helps a real shop. No visitor and no shop has used it.

**Worse than before.** `CLAUDE.md`, which every session reads whole, grew from 84 KB to 112 KB in this session. A pull
request that touches a page now waits for the browser suite in three engines, about 9 to 15 minutes each.

**Open, and where it goes.** The next session's prompt carries F-95, F-96's edge (a reload loses the game), F-100's
suggestion (a WebKit canary), S8-M-115's stall, cause 6 and F-138. #172 waits for `frontend.yml` to run again.

**For the owner to decide.**
- Allow `pull_request_target` for `seals-base.yml`.
- The open pull requests #89, #114, #122, #123, #126 and #132. #114 changes the same three files as #132, which is newer.
- When the site goes public, and which phone, readers and shops can try it.

**What the prompt did not ask.**
- It asked whether each check could be trusted. It never asked whether the sealed test could have shown a win at
  all, or who would use SYNAPSE on an ordinary morning.
- F-138 is a first answer to the first question. The second has no evidence yet, and the next session starts there.

This record cannot hold its own merge, or the Software Heritage save that follows it. Both are in the next session's
prompt, and `git log --first-parent main` shows the first.

## The gate (approved 2026-12-12, S8-D-00)

The plan as approved through plan mode, verbatim except that its headings are demoted by one level. Its first
line's "about 07:30Z" was an estimate, written before the approval. The approval came at 06:51Z (S8-M-09).


Written 2026-12-12, 06:17 to about 07:30Z, in plan mode. Labels: **measured** (a command run today, given),
**read**, **checked** (an outside page opened today), **snippet**, **reported**, **recalled**, **inferred**,
**hypothesis**, **unknown**. IDs continue the records: S8-M-nn measurements, S8-D-nn decisions, F-70 onwards.

### Context, in plain words

On 2026-12-11 the sealed comparison ran once, on seeds nobody could know in advance. Its finding: SYNAPSE was
never materially worse than a strong ordering rule, but it was not shown better. So the release's value is no
longer a win. It is that **anyone can check everything and play the store**. This session makes that real in a
browser. The frozen simulator runs on the visitor's own machine and gives exactly the laptop's numbers. The page
proves it runs the published code. A playable store sends nothing anywhere. The public contest's check works
in the browser. Done means every item of the prompt's Section 7 is met, or recorded as unmet with its reason,
by about 2026-12-22.

### Where things stand (re-measured 2026-12-12)

| Fact | Value | Label and source |
|---|---|---|
| `origin/main` | `2bae2aa` (#161), equal to GitHub's head | measured: `git ls-remote origin refs/heads/main` |
| This folder | `f78914c`, **283 commits behind**, so its CLAUDE.md is stale. Rules were read from `origin/main` (E-TP-01..33); building happens in fresh worktrees off `origin/main` | measured: `git rev-list --count f78914c..2bae2aa` |
| Verdict | **PASS (exit 0) in 33.2 s**; orchestrator 338 passed, sentinel+core 336, E5 miniature unchanged, pins unchanged (jose test left out) | measured: `python -m scripts.verdict` on a `git archive 2bae2aa` export |
| Bench | **all seven digests equal** S7-M-44: `92c52f4ef9a0dd09`; I1 `b222aeca8d9fddd5` `8408c832097e4fa1` `edc844739e5d5789`; I2 `7aa87417303e8111` `b496815faa973cf8` `da366049425c3802`. Day: I1 2.63 ms, I2 2.87 ms; 300 items, 13-day replicate | measured: `python -m scripts.kernel.bench` |
| Preservation | `15f381d03b8eebcc`, unchanged | measured: S7-M-03's recipe |
| #132 | OPEN (last updated 2026-12-03) | measured: `gh pr view 132` |
| Kernel folder's git tree id | `d90187290701bb5b06cf4f920d7604dea938c3f0` at `3c2756c` (the confirmatory run's commit), `cc5eef7` and `2bae2aa`. Software Heritage serves it as a directory | measured: `git rev-parse <c>:synapse_kernel`; checked: SWH API `directory/d901872...` HTTP 200, 13 entries |
| Laptop | Lenovo 83GS, Intel i5-12450HX (8 cores / 12 threads), 16 GB, Windows 11 Home; Node 24.11.0, pnpm 10.20.0; Playwright browsers: Chromium only; no WSL Ubuntu (only `docker-desktop`, stopped) | measured: CIM queries, `wsl --list` |
| Pyodide 314.0.8 | stable (2026-11-13), Python 3.14.2, Emscripten 5.0.3; core tarball 6,759,200 B, sha256 `ff3e5f9d...`; NumPy wheel 2.4.6, sha256 `a292c1f5...`; no `hashlib`/`openssl`/`ssl` package | checked: GitHub release API, jsDelivr `pyodide-lock.json` |
| drand relays | all four answer round 34052212 with `Access-Control-Allow-Origin: *`, so a browser may fetch them | checked: `curl -D -`, 06:46Z |
| Playwright | latest v1.66.0 (2026-12-10); the frontend locks 1.60 | checked: GitHub API |

### Decisions for you (approving this plan accepts each recommendation; to change one, name it)

| # | Question, in plain words | Recommendation | Would prove it wrong |
|---|---|---|---|
| 1 | Which NumPy does the browser run? | **Pyodide's own NumPy 2.4.6 now**, through new browser entry points that record the version and pass the frozen stream check. Exact parity is measured, not assumed. Building 2.4.4 for the browser is a **stretch** | A mismatch traced to NumPy 2.4.6's own code, or the bootstrap stream check failing in a browser |
| 2 | How does the browser prove it runs the committed code (F-49)? | **The page checks every file before computing**, by git blob id and SHA-256, and against the sealed sums. Then the frozen `assert_frozen` runs **unchanged**, after the one attribute Python 3.14 fills late is filled first. If a planted change then escapes, a separate new check sits beside it instead. **No deviation** | The workaround needs a frozen byte changed; a planted in-memory change escapes under 3.14; or you read freeze W's guarantee as covering every run anywhere (then I draft a deviation for your yes) |
| 3 | Where do Play and the parity page live? | **A new static folder `web/`** (not `site/`, which is also the name of a Python standard-library module). It has no build step, so the files served are the files in git, and its own CI. Its Python tools go in `scripts/web/`. Session 9 grows it into the public site. Colours come from the chromatic tokens. Not `frontend/`: its CI gates are already red on `main`, so every PR there would need your OK | Session 9 needs a framework that cannot absorb a no-build folder, or the static host cannot send the needed headers |
| 4 | May Play ever send anything anywhere? | **Nothing leaves the device**, as your D-15 (2026-11-17) already says for the floor. The advice draw is shown to the player and kept in their browser. Optionally, a "save my game" button writes a file to the player's own disk (no network). Any sharing (opt-in traces) stays a later decision, with consent and a privacy notice (India's DPDP Act, the GDPR) | None (a value choice). B5's comparison is then exploratory only |
| 5 | Which Pyodide? | **Pin 314.0.8 and self-host it.** Each core file and the NumPy wheel are pinned by SHA-256 in a lock. SRI is used where browsers allow it. The worker refuses any file not in the lock | A 314.0.8 defect that breaks parity or CSP. 315 is a pre-release, so not before launch |
| 6 | Browser tests in CI: merge #132, or not? | **A workflow of this session's own, pinned to `ubuntu-24.04`** with the reason in a comment. It does not wait on #132, which stays yours. An informational probe learns whether Playwright 1.66 installs on `ubuntu-latest` (26.04) | GitHub retiring 24.04 before launch |
| 7 | Does the contest page fetch the beacon round live? | **This session: no.** The rehearsal embeds round 34052212 and fetches nothing. **For launch (session 12):** ship the round's JSON with the page, plus a button that fetches it from a relay the visitor picks, with a line saying the relay sees their address. Never automatic. Opening that request is your yes in session 12 | Relays dropping CORS. Today all four allow it |
| 8 | Recompute the proof page in the browser too (stretch G)? | **In, after A to F.** Most of its machinery is built for A's dry-run check. It runs the frozen merge path through a new entry point, because the blind-listed `recompute.py` refuses NumPy 2.4.6 | The figures depend on platform fonts. Then G covers the numbers, not the figures, and says so |
| 9 | **(New)** The contest's 120-day program does not exist (F-70). Build it now? | **Yes, in a new package `synapse_contest/`** outside every frozen tree. It is proven to compute exactly what the frozen engine computes. Its unsealed choices are recorded now and fixed at session 12's commit | You prefer it in sessions 11 to 12. Then E rehearses only the cryptographic steps over a labelled stand-in |
| 10 | **(New)** The store has 300 products. How does a person play? | **About six featured products** (two per supplier), ordered at each delivery cut-off. The other 294 follow the rule. You, the rule and SYNAPSE are compared on those six, on the same demand. One day by default (four ordering moments), a week optional | A test showing one product's outcome depends on another's orders (the engine treats products independently; a test proves it) |

**Later, a short ask (pause 4):** to time a simulated day on your phone, choose how the page reaches it.
(a) A local network address, which needs a temporary Windows firewall rule that you add and remove (two
commands I give you). (b) A preview deploy, which is public. (c) Skip, and the phone is recorded "unknown".

#### The evidence behind each recommendation

1. **NumPy.**
   - **Why parity holds:** the kernel's exactness discipline carries it, not the version number: integer
     Threefry draws, exact samplers, no libm reached in decisions, and exact Phi (read: `rng.py`, `sampling.py`,
     `analysis.py`).
   - **What is measured:** under Pyodide (Node) the golden cases, three of the bench digests, the 52 golden
     decisions, the bootstrap stream and Phi's golden digest equal native (S5-M-21, S5-M-37, S6-M-33, S6-D-14,
     read). The frozen analysis checks the stream itself, not the version (`assert_stream_pinned`, read).
   - **What refuses 2.4.6:** only the frozen runner and `recompute.py`, by version string (read: `run.py:249`,
     `recompute.py:170`).
   - **Why 2.4.4 in a browser is uncertain:** NumPy 2.4.4's own Pyodide build is cp312 only, via cibuildwheel
     v3.3.0 on ubuntu-22.04 (checked: its `emscripten.yml` at `v2.4.4`). pyodide-build is Linux-only, and its
     cross-build environment carries Emscripten (snippet). Pyodide's own NumPy recipe may carry patches
     (unknown). A wasm build of 2.4.4 is still another build, not the native one.
   - **The stretch:** two independent Linux builds, sha256 compared, and the parity suite under both wheels.
2. **F-49.**
   - **The false alarm:** `assert_frozen` compares the in-memory class dictionaries with their state at import.
     Python 3.14 fills `ReleasePolicy.__protocol_attrs__` lazily, so the check fails on a clean kernel (S6-M-33,
     read; `integrity.py`, read). That is the same class of false alarm as E-TP-11.
   - **Pre-filling it** before `integrity` is imported changes no frozen byte, and makes the frozen check itself
     run in the browser. A planted in-memory change must still be caught under Pyodide.
   - **The file check (B)** binds the bytes. The sealed sums are anchored in Bitcoin. Neither depends on 3.14.
   - **A deviation** would be owed only to run the frozen runner under 3.14, which nothing here needs.
3. **Location.**
   - **The cost of `frontend/`:** its gates fail on `main` (the prompt's measurement of 2026-12-11), so each PR
     touching it needs your merge-over-red OK.
   - **Why no build step:** a bundler would make the served bytes differ from git, against "don't trust us".
   - **Keeping the kernel's id intact:** new Python lives outside `synapse_kernel/`, so the kernel folder's id
     stays `d901872...`, the confirmatory run's own.
4. **Privacy.** PLAN 4.6, B6 and D-15 (read) put no write path in the floor. Opt-in traces are the target tier
   only.
5. **Pyodide.** 314.0.8 is the stable release. 315.0.0a3 is a pre-release (reported in the prompt). The lock and
   release digests are checked (table above).
6. **CI.** `ubuntu-latest` is 26.04, where Playwright 1.60 cannot install Chromium (the prompt; #132's text).
   Firefox and WebKit are not installed on this laptop yet (measured).
7. **Relay.** Protocol section 5 makes "fetch R_L from any relay" the visitor's step. A live fetch reveals the
   visitor's address to a third party, so it is opt-in by a press, on the contest page only.
8. **G.** PROOF.md's "Check it yourself" sanctions recomputing the map from the committed parts (prompt). Re-running
   replicates on R_C-derived seeds would be an attempt (pause 3), and G does not.
9. **Contest program.**
   - **What exists:** `git grep -i contest` finds only the contest incumbent's selection (measured).
   - **What it must do:** PREREG-1 section 8 asks for cell N's world with Poisson shocks of all three types
     (rate 1 per 14 days each), over 120 days. The frozen engine runs one shock and a fixed 13-day horizon, and
     reports totals only, never days (read: `engine.py`, `scenario.py`, `world.py`). So a day-by-day engine is
     needed.
   - **Who fixes its choices:** PREREG-1 section 9 leaves the implementation unsealed, and session 12 commits it.
10. **Play.**
    - **The store:** 3 suppliers with cut-offs at 22:00, 17:00, 02:00 and 11:00 (measured from the world
      file).
    - **Per-product independence:** expiry, receipts and sales are per product (read: `engine.py`). Only a
      policy couples products.
    - **Why both arms show:** SYNAPSE equals the rule in S2 and S3, identically, so Play is "you against both".

### What the prompt did not ask (found while investigating)

1. **F-70 (measured).** No code implements the contest. E's rehearsal and launch both need it (decision 9).
2. **F-71 (measured).** The composition's import closure contains a libm call: `math.log` in
   `synapse_kernel/policies/sentinel.py:118,123`, through `challengers/sentinel_release.py`'s `inverse_normal`.
   - **Never reached today:** it runs only for p below 0.02425 or above 0.97575. The challenger's two inputs are
     0.888... (`0x1.c71c71c71c71cp-1`) and 0.38, both central, so no libm runs (measured). The resulting z
     values are `0x1.387be2c5d219cp+0` and `-0x1.38cff4a42ac37p-2`.
   - **Why it matters:** a guard that scans only `challengers/` would not see it. The guard must follow the
     import closure, and the browser must pin both z values' bits.
3. **The limit of in-page checks (inferred).** A host that controls the page can fake its checks. So the page
   shows outside anchors a stranger can verify elsewhere:
   - the commit id;
   - the kernel directory's SWHID, `swh:1:dir:d90187290701bb5b06cf4f920d7604dea938c3f0`, the confirmatory
     run's own;
   - each kernel file against the sealed `SHA256SUMS-W` and `-C` (stamped in Bitcoin);
   - a native command, `python -m scripts.web.verify_served <url>`, downloads every served file and compares it
     with git;
   - the beacon verifier `scripts/beacon/confirm_core.mjs`, used unchanged, which is itself listed in the stamped
     `SHA256SUMS-BLIND`, so the page can check it against that anchor too.
4. **Wider parity than one golden seed.** A sample fixed now: j = 0 of every cell of both worlds of the dry run
   (D3 seeds), with the incumbent and SYNAPSE arms. Each is re-run in the browser, and its orders digest and costs
   are compared with the committed parts.
5. **S6-D-14 (read)** already reproduced exact Phi's golden digest under Pyodide. What has never run there is the
   full analysis on the parts (S6-M-33 preceded it), as the prompt says.
6. **Play's scale** (300 products) forces the featured-product design (decision 10).

### The stages (each a branch off `origin/main`, a worktree path checked free, one focused PR)

**P0, at approval (plain: set up a resumable record before any work).**
- **Re-measure:** `date -u`, `origin/main`, preservation, identity (`git config --show-origin user.name`
  names the global file).
- **The record:** worktree `.claude/worktrees/s8-record`, branch `docs/truth-session-8`, writing
  `docs/truth/log/session-08.md`: How to resume, State, S8-D-00 (this gate, with your answers), S8-M-01 to 10
  (above). This comes first, before any subagent or long wait.

**P1. The guard (F) (plain: a test that fails if any code the browser runs uses arithmetic that can differ
between machines).** PR `test/exactness-closure`.
- **New `tests/kernel/test_exactness_closure.py`:**
  - **The closure:** it computes the import closure of the browser and contest entry points mechanically, in a
    subprocess, from `sys.modules`.
  - **What it refuses:** libm transcendentals, `numpy.random`, `Generator`, `default_rng`, `statistics` and
    `random` anywhere in the closure. The only exceptions are frozen sites allowlisted by `path:line`, exact line
    text and reason: `policies/sentinel.py:118,123`, `proof/analysis.py:270`, and the legacy modules if they are
    imported.
  - **`sum()`:** forbidden outright in new modules (`synapse_web/`, `synapse_contest/`). Frozen `sum()` sites are
    allowlisted by `path:line`.
  - **Coverage:** it also scans `synapse_kernel/challengers` and `synapse_kernel/proof` directly.
- **Plants:** a planted module with `math.exp`, a float `sum()` and `np.random` must fail. So must a drifted
  allowlist line.
- **Wiring:** into `kernel.yml`'s light job.
- **CLAUDE.md E-TP-34:** a `git grep` pathspec `dir/**/*.py` skips the files directly in `dir`; use `-- dir`.
- `tests/kernel/release/test_exactness.py` is not frozen and stays as it is. The new file sits beside it.

**P2. The engine, parity and provenance (A, B) (plain: the simulator running inside Chrome, Firefox and
Safari's engine, proving it gives the laptop's exact numbers and that it is running the published files).**
PR `feat/browser-kernel`, maybe split in two.
- **`web/vendor.lock.json` and `scripts/web/fetch_vendor.py`:** download Pyodide 314.0.8's core files, the
  NumPy wheel and noble's ESM files, verify each sha256, and record source, version, size and sha256 (S7-D-04).
  Binaries are fetched, not committed.
- **`synapse_web/parity.py`,** one entry point run natively and in the browser. It computes:
  - the seven bench digests, by calling `scripts.kernel.bench.measure` unchanged;
  - the 52 golden decisions (`9af66520...`, the frozen test's procedure);
  - the bootstrap stream (`analysis.assert_stream_pinned`, `1b3cf648...`);
  - Phi's golden digest (`test_phi.py`'s);
  - the two z values (F-71);
  - the dry run's analysis, for both worlds, from its 100 committed parts. It calls the frozen
    `analysis.analyse` and compares with the committed results' `analysis` field. The frozen runner is not
    imported: its process pool may not import in Pyodide, a hypothesis tested on day 1;
  - the dry-run replicate sample (finding 4).
- **The native reference:** `web/tests/fixtures/parity-native.json` is written by the same entry point on
  CPython 3.11 + NumPy 2.4.4. It must equal the pinned values on the laptop and on Linux CI.
- **`scripts/web/build_manifest.py`,** run from git at build time:
  - each loaded file's path, blob id, sha256 and size;
  - every tree on the path to the root (all entries);
  - the commit object's bytes;
  - the sealed sums files themselves.
- **`web/engine/worker.mjs`,** the Web Worker:
  - boots self-hosted Pyodide;
  - wraps `fetch` to refuse any URL not in the lock or the manifest;
  - verifies each kernel file (blob id and sha256 via `@noble/hashes`, so it also works where WebCrypto is
    absent);
  - recomputes the trees and the commit id, and checks the sealed sums;
  - writes the files into Pyodide's file system;
  - runs the F-49 path (decision 2);
  - computes. It refuses with the file's name on any mismatch.
- **`web/parity/`:** shows every check, the displayed commit id, the kernel SWHID, and each mismatch's first
  differing value.
- **`web/_headers`:** CSP and the other headers. The local test server (`scripts/web/serve.py`) applies this
  same file, so the tests assert the deploy's own headers. It also counts every request.
- **The CSP aim:**
  - `default-src 'none'`;
  - `script-src 'self' 'wasm-unsafe-eval'`, with no `'unsafe-eval'` unless measured as needed (then recorded);
  - `worker-src 'self'`, `connect-src 'self'`;
  - `base-uri 'none'`, `form-action 'none'`, `frame-ancestors 'none'`.
- **Tests in Chromium, Firefox and WebKit** (`web/playwright.config.mjs`, Playwright pinned, browsers downloaded
  and recorded), on the laptop and in `.github/workflows/web.yml` (ubuntu-24.04):
  - parity JSON equals the native fixture byte for byte;
  - **plant 1:** a kernel file changed by one ulp in a cost, with its manifest entry updated. Parity must fail,
    and the displayed commit id must differ;
  - **plant 2:** the reference changed by one ulp. A mismatch must be reported at that field;
  - **plant 3:** one served byte changed. The page must refuse;
  - **plant 4:** a planted in-memory change of a frozen binding. The F-49 check must catch it under 3.14.

**P3. The budget (C) (plain: timing the simulator on a named, ordinary laptop: first load, and each simulated
day, for both the rule and SYNAPSE).**
- **The mid laptop, named before measuring:** this Lenovo 83GS (i5-12450HX, 16 GB, Windows 11), on mains,
  Balanced plan, Playwright's three engines, versions recorded. A Chromium run at 4x CPU throttling is a labelled
  stand-in for slower laptops.
- **Cold:** from a fresh context with an empty cache. Pyodide start, NumPy load and kernel load+verify are each
  reported apart, then the first simulated day.
- **Warm:** a further day in the same worker, as in `bench.py`'s definition (one replicate's time over its 13
  days).
- **For both arms:** first-load bytes and seconds, and peak memory (the wasm heap's final size).
- **`web/budget/`** and a recording test assert under 3 s. The number to beat: 0.26 s a day (S6-M-33, Node).
- **The phone:** by your later choice (pause 4), or "unknown".

**P4. The contest program (decision 9) (plain: write the 120-day contest exactly as sealed, and prove its
arithmetic is the frozen simulator's).** PR `feat/contest-runner`.
- **`synapse_contest/`:**
  - **The world:** PREREG-1 section 8's world, with Poisson shock counts per type drawn by the exact
    `poisson_inverse` and onsets as uniform order statistics (no libm). Parameters are drawn as in S1 to S3, from
    new purpose numbers, so no frozen stream moves.
  - **The engine:** day by day, the frozen hourly physics with a multi-shock arrival rule.
  - **The rest:** canonical day JSON, the seed of protocol section 3, and the chain
    `d_k = SHA-256(d_{k-1} || day_k_json)` from `d_{-1} = SHA-256(C)`.
- **The proof:** on the release world's 13-day scenarios, cells N, L, S1, S2 and S3, at least 20 exploratory
  seeds, both arms, every `Outcome` field equals the frozen `release.engine.run`'s.
- **Unsealed choices, recorded now and fixed at session 12's commit:** overlap rules, the warm-up, the day JSON
  schema.

**P5. The contest check, rehearsed (E) (plain: the browser verifies a past beacon round, derives the seed, runs
the days and matches the published fingerprints).**
- **`web/contest/`** embeds round 34052212 (`tests/beacon/fixtures/`) and a labelled test commit. **Never
  R_C.**
- **What it does:**
  - verifies the round with `confirm_core.mjs`, which runs unchanged, its noble imports resolved by an import map
    to vendored files;
  - derives the seed;
  - runs days 0..k in the worker;
  - compares each `d_k` with native's fixture;
  - shows a planted digest change as a mismatch;
  - estimates 120 days' cost (about 31 s at 0.26 s a day, inferred, to be measured).
- **The copy** says plainly what the floor form protects, and that once R_L is out anyone, the authors included,
  can compute all 120 days at once: the hourly reveal is pacing, not secrecy. Only the target form hides the
  future from the authors.

**P6. Play (D) (plain: a store you run yourself, with SYNAPSE's advice shown to half of players by a coin flip
before play, and nothing sent anywhere).** PR `feat/play`.
- **`web/play/`:**
  - **The game:** featured products, one day or a week. Demand is drawn from a local seed, the same for you, the
    rule and SYNAPSE.
  - **The advice:** `crypto.getRandomValues` decides it **before** the first decision. The draw is shown and
    recorded, and no control can change it.
  - **The engine:** `synapse_web/play.py` replays from hour 0 to each decision, with the frozen engine untouched.
  - **SYNAPSE's advice** is computed on your own store's state, by a shadow copy fed your observations.
  - **The results:** fill, waste and money side by side for you, the rule and SYNAPSE.
  - **The words:** "one game is mostly luck; the 200-replicate comparison is in the proof", and SYNAPSE equals
    the rule in most cells.
  - **Pre-registered** (`web/play/REPORTS.md`, before release): what the player is shown, and the C6
    exploratory plan for a future opt-in.
- **The privacy detector:**
  - **What it counts:** the test server counts every request after "Play ready", the worker's included. A second
    local origin catches cross-origin plants. Playwright's request events are a third channel. Playwright's own
    docs do not promise worker events per engine (checked), so the server is the primary counter.
  - **Plants:** fetches planted from the page (`page.evaluate`) and from the worker (`worker.evaluate`), **with
    the CSP off**, must be counted in all three engines. **With the CSP on** they must be blocked and the counter
    stays 0. No plant code ships.
  - **The CSP** is asserted separately on the page's and the worker script's responses (CSP3: a worker's policy
    is its own, checked).
- **Rules:** English-only, `lang="en"`, native controls; a keyboard-only Playwright run completes a game; an axe
  check (MPL-2.0, allowed); chromatic tokens.

**P7. One independent, sceptical review.** One fresh-context, read-only subagent, with a cap of 30 calls,
checks A to F's evidence against Section 7. I check each finding in code before acting.

**P8. The close.**
- the record, with the scorecard P32 to P38, the final account and the return to Section 0;
- new E-TP entries;
- session 9's prompt, saved git-ignored;
- the memory updated;
- the record merged to `main`.

**Stretch, only after A to F:**
- G, the map's numbers recomputed in the browser from the attempt's committed parts, through the frozen merge
  path;
- the NumPy 2.4.4 wasm build, twice, compared.

**Calendar (target 2026-12-22):** P0 and P1 on Dec 12 to 13; P2 on Dec 13 to 16; P3 on Dec 16; P4 and P5 on Dec 17
to 19; P6 on Dec 18 to 20; P7 and P8 on Dec 21 to 22. If budget or parity fail by Dec 22, PLAN 9.3's tripwire
holds: phone mode, precomputed days, every mismatch published.

### Critical files

- **New:** `web/` (engine, parity, budget, contest, play, tests, `_headers`, `vendor.lock.json`),
  `scripts/web/` (fetch_vendor, build_manifest, serve, verify_served), `synapse_web/`, `synapse_contest/`,
  `tests/kernel/test_exactness_closure.py`, `.github/workflows/web.yml`,
  `docs/truth/log/session-08.md`. Plus one line in `kernel.yml`, and CLAUDE.md's E-TP entries.
- **Reused unchanged:**
  - `scripts/kernel/bench.py::measure`;
  - `synapse_kernel.release.{engine.run, scenario.build_scenario, harness.scenarios, objective}`;
  - `synapse_kernel.challengers.registry.build`;
  - `synapse_kernel.proof.analysis.{analyse, assert_stream_pinned, bootstrap_seed}`;
  - `scripts/beacon/confirm_core.mjs`;
  - `synapse_kernel.release.integrity`;
  - the beacon fixtures.
- **Never touched:** every sealed file, freeze W and freeze C's files and closed trees, the blind-listed files
  (`scripts/proof_map/**` included), and the confirmatory run's archive and record.

### Verification, end to end

- **Before every PR:**
  - the four sealed checkers with `-I` and `scripts.audit.sealed_add_only`;
  - `python -m scripts.verdict`, the bench's seven digests, and `python -m scripts.proof_map --check`;
  - the touched suites;
  - ruff and mypy on new Python;
  - `gate_surface` and `doc_truth` before committing a workflow (E-TP-23).
- **Browser:** `npx playwright test` in `web/` for chromium, firefox and webkit, on the laptop and in
  `web.yml`. Every new check is shown failing on its plant before it is trusted.
- **Merging:** each PR merges green on a head synced with `main`, CodeRabbit's pre-merge checks included. A red
  that also fails on `main`'s head is named with evidence, and asked about.
- **Acceptance map (prompt Section 7):**
  - 1 parity: P2;
  - 2 provenance: P2;
  - 3 budget: P3;
  - 4 Play: P6;
  - 5 contest: P4 and P5;
  - 6 guard: P1;
  - 7 close: P7 and P8.

### Premortem: it is 2026-12-22 and browser parity failed. Why? (most likely first)

1. **A float reduction outside the measured paths.** One, such as the analysis's jackknife or BCa, may run
   differently under NumPy 2.4.6 or wasm32 than under 2.4.4 on x86-64. The dry-run analysis check is the first
   to exercise it. I trace the first differing value, and the 2.4.4 wasm build would tell version from platform.
2. **Pyodide under a strict CSP.** It may need `'unsafe-eval'`, or WebKit may reject `'wasm-unsafe-eval'`.
   Measured on day 1 of P2, then recorded and decided.
3. **Firefox or WebKit installs, or CI timeouts.** Measured on day 1, with tests split and timeouts sized to
   measured times.
4. **Python 3.14 against 3.11 in pure Python:** float `sum()` (Neumaier, checked), and attributes filled late
   (F-49, E-TP-11). Covered by the closure guard and the plants.
5. **NaN payloads in a digest.** Wasm leaves NaN bits open (checked). Digests hash integers, `float.hex` and
   JSON, and the guard refuses digesting float arrays' raw bytes.
6. **Time.** Order A, B, F and C first, then E and D. The tripwire cuts in its fixed order.

### The panel at the gate (each may block only with evidence or a failing case)

| Role | Verdict | Condition |
|---|---|---|
| Domain Expert | passes | Play states the null and "you against both"; the contest follows PREREG-1 section 8 exactly |
| Architect | passes | one kernel, unchanged; new code outside frozen trees; no bundler |
| Adversary | passes, if | plants for byte, ulp, manifest, in-memory and network all fail closed; outside anchors are shown |
| Verifier | passes, if | every check is shown failing first; parity is compared byte for byte, never by tolerance |
| Operator at 3 a.m. | passes | nothing runs at a fixed hour; no server |
| Release Engineer | passes | CI is pinned to 24.04 with its reason; downloads are pinned by sha256 |
| Maintainer | passes | E-TP-34, plus each new trap as an entry |
| Performance Engineer | not yet | the browser is measured in P3, not estimated |
| Privacy reviewer | passes, if | zero requests after ready in three engines, and the CSP asserted on the page and the worker |
| Craftsman | passes | small surfaces; no framework |
| Player with ten minutes | not yet | a day in about 3 minutes, keyboard-only, measured in P6 |
| Stranger who verifies | passes, if | commit id, SWHID, sealed sums and `verify_served` all checkable without trusting the page |
| Sceptic | passes, if | the page says what it cannot prove (a hostile host) and what the floor form does not hide |

### Research (prompt Section 3): done today, and what P0 to P2 finish

**Checked today (2026-12-12), each from its primary page:**
- Pyodide 314.0.8's deploy docs (the core files, the 200+ MB full distribution, self-hosting), its lockfile and
  its release digests;
- NumPy v2.4.4's own Pyodide workflow (cp312 only);
- WebAssembly's `Nondeterminism.md` (NaN bits and relaxed SIMD only);
- NEP 19 (stream compatibility for `bytes`, `integers` and `random` only; a C `long`'s width varies by platform);
- Python 3.12's What's New (`sum()` now uses Neumaier summation for floats);
- CSP3 (WD of 2026-12-08: a worker's own policy container; wasm compilation needs `'wasm-unsafe-eval'` or
  `'unsafe-eval'`);
- Playwright's network docs (no per-engine promise for worker request events; service workers are Chromium-only);
- the arXiv abstracts:
  - 2209.01874 (adherence-aware advice);
  - 2607.00420 (553 workers randomised to no, free or constrained override; constrained beat free);
  - 2602.12631 (OR-augmented LLMs beat either alone).

**Snippet only so far:** pyodide-build's out-of-tree flow. **Recalled:** Schweitzer and Cachon 2000, Bostian,
Holt and Smith 2008, Dietvorst, Simmons and Massey 2015. **Not yet identified:** the 2020 DSS study.

**To finish in P0 to P2, each written into the record with its label and date:**
- the parity reference points, measured the same way: Box2D 3.1's cross-platform determinism (session 3's
  calibration), JAX and Random123's counter-based streams, and reproducible-builds independent rebuilds;
- Pyodide in production: worker patterns (Pyodide docs, JupyterLite, PyScript), cold start and caching, SRI's
  reach (fetch, scripts, import maps), and what a service worker needs for "offline after first load" (designed,
  not built: session 9);
- whether Pyodide's NumPy wheel uses wasm SIMD, and Emscripten's musl libm against glibc and UCRT outside the
  exact paths;
- Play's science, from primary texts;
- how commit-and-reveal beacon designs are presented elsewhere;
- session 9's prompt craft (the Notion library).

### The scorecard rows this session fills (end of session; starts recorded at P0)

| Row | What it measures | Starts at |
|---|---|---|
| P32 | parity across engines | Node only (S5-M-21, S6-M-33) |
| P33 | provenance of the browser's code | none |
| P34 | budget: cold, warm, phone | Node's 0.26 s a day |
| P35 | privacy in Play | no Play |
| P36 | fairness of Play's randomisation | no Play |
| P37 | the contest check (C4) | no contest program |
| P38 | the guard's coverage | `release/` only, directory-scoped |

Each row records its end, its evidence and a verdict. "Beyond" is claimed only when measured the same way as the
reference.

### Rules held throughout

- **The attempt boundary:** R_C's signature is never read. The one exception is G's sanctioned recompute, from
  the committed parts.
- **Nothing frozen, sealed or blind-listed changes.**
- **Every `gh` call and push** uses the repository owner's token (`gh auth token --user <owner>`), per command, never
  printed.
- **Never committed:** the session prompts, `.kiro/settings/`, `.gl_scratch/`.
- **Subagents:** at most two, with call caps.
- **Waits:** one background timer for any wait; never polling PR CI.
- **Downloads:** each recorded with its source, version, size and sha256.
- **Pauses:** I stop only at the prompt's pauses 2 to 7: any frozen or blind-listed change, any R_C read, any
  network path in Play, accounts or money, outside messages, and others' PRs (#132, #114, #89, #122, #123, #126).
