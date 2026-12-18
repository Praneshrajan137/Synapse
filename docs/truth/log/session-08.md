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

0. **Where the work is.** This file is on branch `docs/truth-session-8` (worktree
   `.claude/worktrees/s8-record`). The approved gate is at the bottom ("The gate"), and the operator's answers
   are S8-D-00. Each stage has its own branch and worktree, named in "Stages" when it is cut.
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
  - `git config --show-origin user.name` names `C:/Users/Pranesh/.gitconfig` (global).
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
    recorded digest. Into `C:\Users\Pranesh\tools\pyodide\314.0.8\`. Its files used (bytes, sha256):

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
- **Every `gh` call and push** uses `GH_TOKEN="$(gh auth token --user Praneshrajan137)"`, per command, never
  printed.
- **Never committed:** the session prompts, `.kiro/settings/`, `.gl_scratch/`.
- **Subagents:** at most two, with call caps.
- **Waits:** one background timer for any wait; never polling PR CI.
- **Downloads:** each recorded with its source, version, size and sha256.
- **Pauses:** I stop only at the prompt's pauses 2 to 7: any frozen or blind-listed change, any R_C read, any
  network path in Play, accounts or money, outside messages, and others' PRs (#132, #114, #89, #122, #123, #126).
