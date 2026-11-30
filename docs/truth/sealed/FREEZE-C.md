# FREEZE C - SYNAPSE's composition, its trust map, the power and the analysis, fixed before the confirmatory round

**Frozen by truth session 6 (prepared 2026-11-24 to 30), under PREREG-1 section 5.** This freeze
was made before the confirmatory round R_C = 34714612 of drand quicknet, emitted at
2026-12-11T00:00:00Z.

**No confirmatory seed was fetched, derived or used before this freeze was pushed.** Only
`scripts/confirm/run.py` derives one, and only when all of these hold:

- a pushed attempt record names it;
- this freeze holds;
- the round has been emitted.

**How to check it.** Anywhere, with the standard library and without git, run
`python -I docs/truth/sealed/check_freeze_c.py`. The `-I` (isolated mode) matters: it keeps the
checker's own folder and the working directory off Python's import path, so no file placed there can
stand in for a module the checker imports. The check runs in three places:

- **CI.** On every pull request and every push to `main` (`.github/workflows/seals.yml`). The same
  job checks PREREG-1's seal, freeze W and deviation 1, all isolated, and applies the add-only rule
  for `docs/truth/sealed/`.
- **The runner.** On every machine, for every part and every merge of an attempt, before it asks
  for the round.
- **Your copy.** Run the command above.

**What the sums cover.** `SHA256SUMS-C` lists every frozen file with the sha256 of its bytes as git
stores them. The list includes `SHA256SUMS`, `SHA256SUMS-W` and `SHA256SUMS-D1`, so freeze C is
chained to PREREG-1's seal, to freeze W and to deviation 1. The checker re-hashes every file those
sums list, by each one's own rule, then runs each earlier seal's checker, isolated. A run that
checks freeze C before asking for the round therefore also checks the frozen world and the
incumbent's tables.

**How the items are checked.** `freeze-c.json` states each item below as data, and the checker
ticks it against the frozen files. Its `base_commit` is the commit on which the files were hashed.

**The time witnesses** are two:

- the server-side merge time of this freeze's pull request;
- an OpenTimestamps proof of `SHA256SUMS-C`, in `SHA256SUMS-C.ots`. It sits beside the sums and is
  upgraded once Bitcoin confirms it. The checker verifies that the proof commits to these very sums.

## The attacks before the push

Two reviewers attacked the first candidate with fresh context, read-only:

- reviewer A attacked the freeze's guarantees;
- reviewer B attacked the confirmatory run.

They reported two blockers, thirteen fixes and ten notes. Each finding was checked against the code
before it was repaired, and every one was resolved before this freeze. The truth log records the
evidence (session 6, F-48 and the attack's entries).

| Finding | What could go wrong | Resolved by |
|---|---|---|
| A, blocker 1 | The checkers ran without `-I`, so a file added beside them (which the add-only rule allowed) could stand in for `hashlib` and fool every checker | Every checker runs isolated, in CI, in the runner and in these instructions. The add-only rule refuses an importable addition under `docs/truth/sealed/`. The parameters' kappa tables are ticked against their records |
| A, blocker 2 | An added `scripts/__init__.py`, or a root-level file named after a standard module, would run inside the confirmatory run without changing a frozen byte | The checker refuses each way for unfrozen code to stand in for the run's code that the attacks found (listed below). The runner refuses any loaded module that comes from an unfrozen file under the repository |
| A, fixes | Bytecode loaded without its source; the add-only gate's gaps (a rewritten history, `DEVIATIONS.md` edited rather than appended to); "already used" checked only locally; numpy not enforced; numbers here that the records did not support; the scoping seeds unaccounted for; ticks that checked the JSON against itself | Each is now checked by code, and each check is shown failing on a planted fault (`tests/confirm/test_freeze_c.py`, `tests/verify/test_sealed_add_only.py`, `tests/confirm/test_confirm.py`). The exception is the numbers in this document. No code checks them; they were checked against the records by reading, at the repair and again in the second review |
| B, fixes | A failed part had no defined path; executions were neither confined to nor recorded on GitHub's runners; the attempt trusted the checkout's own freeze C; a rehearsal would overwrite frozen files; failures came only after the signature was read; the confirmatory path had never run | ADR-064's rules (below). Each refusal is in `run.py` and tested. Confinement to GitHub's runners is the workflow's: `run.py` records each part's and merge's run and job, which GitHub's public run history can confirm. The rehearsal ran on GitHub's runners and found that `drand.cloudflare.com` refuses urllib's default User-Agent; the runner now sends a generic one |
| Notes | Power's provenance; the surge threshold's provenance; the test context; completion of a run; partial merges; numpy per part; the difference in differences; launch parity in the run | See "The numbers fixed here" and "Rules from here" |

Three more causes surfaced while the repairs were proven. Each was shown failing before its fix and
passing after (truth log F-52 to F-54):

- **CI's numpy 2.4.6 masked every argument test.** The numpy refusal sat ahead of the argument
  rules; the two now live apart.
- **`drand.cloudflare.com` refuses urllib's default User-Agent.** The runner sends a generic client
  name, and all three relays now verify a known round on the runners.
- **The analysis's normal distribution was not the same function on every platform.** Phi and its
  inverse are now computed in decimal arithmetic and rounded once, and merges of the same parts on
  Windows and on a Linux runner give a byte-identical analysis (decision S6-D-14).

A second fresh-context reviewer then checked the repairs, read-only, on the candidate stamped
2026-11-27. It reported two blockers, three fixes and twelve notes. Both blockers were shown working
before they were repaired. They bypassed the claim that nothing unfrozen can stand in for the run's
code, and the checker is frozen, so after the push each would have needed a deviation. That
candidate was not pushed; this one replaced it, with new sums and a new stamp (truth log, session 6,
F-56 and F-57).

| Finding | What could go wrong | Resolved by |
|---|---|---|
| Blocker 1 | `scripts` has no `__init__`, so a root-level `scripts.py` (or `.pyw`, `.pyc` or an extension) is found before it. Pointing its `__path__` at the real folder keeps every frozen module loading, and dropping its `__file__` hides it from the runner's module audit | The checker refuses a root-level module named after the run's own packages. It does the same for every third-party package the run imports, now measured rather than listed by hand; the hand list lacked `annotated_types` and `typing_inspection` |
| Blocker 2 | A checked-hash `.pyc` carrying the frozen source's hash and other code loads in place of the source. CPython checks only the hash, whose key is public | The checker refuses all hash-based bytecode under the run's packages. It compares any timestamp bytecode that CPython would load with a fresh compile of its source and refuses a difference, since git stores no times, so a guessed one could match. A `.pyc` outside `__pycache__` in a closed tree counts as an unlisted file |
| Fix 1 | This document said the runner enforces CPython 3.11; it only records it | Reworded. The interpreter is now an item: the checker ticks the dry run's (3.11.18 on every part and both merges). The runner records it and does not refuse another; the workflow fixes it |
| Fix 2 | "Each enforced in `run.py`" overstated confinement to GitHub's runners | Reworded (the B row above) |
| Fix 3 | "The workflow cannot change a number" overstated it | Reworded: it cannot change one undetectably (below) |
| Notes | Freeze W's and deviation 1's files were checked only after the round was read. The audit's exemption for the Python environment failed open for an environment that holds the repository. The argv clearing and that exemption were untested. The add-only gate failed open when git failed and accepted any change to a proof. "Exact" Phi overstated it. One finding had no plant. Further notes: "already used" reads `main`'s tip; shallow checkouts; stray files in closed trees | The checker re-hashes every file of the chained sums and runs the earlier checkers, so the runner checks them before the round. It refuses an environment that holds the repository. Tests now show the clearing and the exemption failing without their code. The gate fails closed, and lets a proof change only if it commits to the same digest. The rest is reworded here or carried to the confirmatory workflow |

Every new check is shown failing on a plant, and the plants that stand in for code are shown to run
under CPython first. Every new plant test fails against the stamped candidate's checker, and the
test of genuine bytecode passes against both.

## What is frozen, item by item (PREREG-1 section 5)

| Item | Where | What it holds |
|---|---|---|
| The composition | `synapse_kernel/challengers/` (every file; a closed tree), ADR-063 | See "How the composition decides" below the table |
| Its named components | `freeze-c.json`, `worlds.*.named_components` | The lane rule (Freshness Guardian), and each trusted decider. On both worlds that is the surge response with today's plan (Disruption Shield). The guard and the arbiter are governance (D-2, D-4) and are not ablated |
| Its trust map | `docs/truth/composition/params-{W,W-d1}.json`, `trust-{W,W-d1}.json` | `{P/surge: surge_today}` on both worlds; every other entry stays with the lane incumbent |
| Fitted on exploratory seeds only | the six kappa records (tuning, k 0-31); `docs/truth/challengers/surge-threshold.json` (tuning and D1); the trust records (D1, k 64-191; D2, k 192-319) | No fit touched validation (k 32-63), D3, D4 or the scoping seeds. The checker reads every record's seed range and checks it against its role (see the list after the table) |
| Evaluation counts | the kappa records, the trust records | 2,040 to 4,672 replicate-evaluations per kappa table. Each final table was re-run in reported mode and equals the record to the bit, and the counts are consistent with the search's record. Every look at D2 is published, with its per-replicate deltas and the digests of its run files: 32 on W, 28 on W-d1 |
| `s_c` and `n_c` | `docs/truth/composition/power.json` | On the 32 validation seeds, run with the code frozen here. **`n_c` = 200 in every cell on both worlds** |
| The analysis code | `synapse_kernel/proof/analysis.py`, and the runner's merge and its description | See "What the analysis computes" below the table. Phi and its inverse are computed in decimal arithmetic far beyond double precision and rounded once, so the analysis gives the same bits on every platform |
| The numpy version | `freeze-c.json`, `numpy`; `scripts/confirm/run.py`, `NUMPY` | 2.4.4. The runner and the merge refuse any other version, and the bootstrap stream's golden digest (`1b3cf648...`) is also checked |
| Also: the interpreter | `freeze-c.json`, `python` | CPython 3.11. The dry run's 100 parts and both merges ran 3.11.18. The runner records the version and does not refuse another; the confirmatory workflow installs 3.11 |
| The runner and its attempt rule | `scripts/confirm/` (a closed tree), `scripts/challengers/child.py` and `isolate.py`, `synapse_beacon/` | One attempt per pushed record and one workflow run (ADR-064). See "What the runner refuses" below |
| The dry run | `docs/truth/composition/dry-run-{W,W-d1}.json` | Every statistic of the confirmatory run, on D3 (k 448-647) standing in for the round. Its 100 parts ran in GitHub run 45956771216 and were merged on a runner in run 45963703517. Each part and merge records its run, so GitHub's public run history is the check |
| The tests that define a defect | `tests/kernel/challengers/`, `tests/kernel/proof/`, `tests/confirm/`, `tests/kernel/__init__.py` | PREREG-1 section 5 allows a corrected run only after "a failure of a test committed before freeze C, or a crash". `freeze-c.json` names them, and records the invocation and the digests of the shared test context (`conftest.py`, `pyproject.toml`, which are not frozen) |

**Seed ranges, by role.** The checker reads each range from its record and checks it against its
role:

- every fit lies in tuning, D1 or D2;
- the component measurements lie in D1;
- the gate's instruments, which fit nothing, lie in the scoping seeds;
- `s_c` uses the validation seeds;
- the dry run uses D3.

**How the composition decides.** It is incumbent-first.

1. **Lane.** Per decision, the lane rule gives the lane incumbent and its order `q_I`: I2-P in
   lane P, I2-L in lane L. Lane L begins once some observed life at receipt is shorter than the
   item's declared life (S6-D-10).
2. **Regime.** Per item, the regime is the first that holds, in this order:
   - supply-disrupted: an open order of its supplier is older than the declared lead time;
   - surge: its alarm stands;
   - calm.
3. **Decider.** The trust map sends (lane, regime) to one decider.
4. **Guard.** The D-4(b) guard clips that decider's order to its interval around `q_I`.
5. **Record.** Every decision is recorded: lane, regime, decider, `q_I`, the order, and whether it
   was clipped.

It reads only these:

- its observation;
- cell N's declared world;
- the six frozen incumbent tables;
- its parameter file.

**What the analysis computes.** `analysis.py` was merged in #111, before any SYNAPSE number
existed on the release world. It computes:

- BCa intervals with 10,000 resamples, ties counted as one half, and the pole and the share-0
  and share-1 cases fixed;
- C1's intersection-union test;
- Holm's procedure over C2's three cells and C3;
- the D-4(a) mark against both comparators;
- the ablations;
- the 27-point band;
- the clipped share.

Phi and its inverse are computed in decimal arithmetic with 100 significant digits, their series
stopped once a term falls below 10^-90, and rounded once to a double. Against 60- and 80-digit mpmath, both are correct
to the bit at every point tested, and a golden digest of their bits is pinned in
`tests/kernel/proof/test_phi.py`. Correct rounding is shown at those points, not proved everywhere. The gate had fixed Phi from
`statistics.NormalDist`, whose bits follow the platform and the Python version; S6-D-14 records the
change, and no verdict moved.

The runner adds, as description: the per-item breakdown; each shock cell's difference in differences
against N; and every replicate's totals.

**What the runner refuses.** Before anything reads the round, it refuses any of the following:

- arguments that would fail later;
- a numpy other than 2.4.4;
- a beacon verifier that cannot verify a known past round;
- a loaded module that comes from an unfrozen file under the repository.

Then it runs only if all of these hold:

- the attempt's record is on `origin/main` byte for byte;
- no results file names that record, in the checkout or on `origin/main`;
- the record names R_C and the digest of these sums;
- these sums are `origin/main`'s, and the checkout's commit is on `origin/main`;
- this freeze holds, and so do the seals it is chained to;
- R_C has been emitted.

Its merge refuses any part that is not the attempt's whole. That includes a part with another numpy,
and children of an arm that were launched with different inputs.

**What nothing unfrozen may do.** The checker refuses these ways for unfrozen code to stand in for
the run's code without changing a frozen byte. They are the ways two attacks found, not a proof
that no other exists:

- a `scripts/__init__`;
- a package or an extension module beside a frozen module;
- hash-based bytecode under the run's packages (`synapse_kernel`, `scripts`, `synapse_beacon`);
- timestamp bytecode that CPython would load in place of a frozen source and whose code is not that
  source's own, compared under the checker's interpreter;
- a root-level module (source, bytecode or extension, or a package) that a run started at the root
  would import in place of one it needs. That covers the standard library, the third-party packages
  the run imports (measured 2026-11-30) and the run's own three packages;
- a link or an unlisted file in a closed tree, a `.pyc` included;
- a Python environment that holds the repository, which would hide it from the runner's module
  audit.

## The numbers fixed here

**Surge thresholds.** Each is the smallest power of two at which the pooled surge detector raises
no alarm. It was fed the lane incumbent's own operation in N, S2 and S3 on the tuning and D1
seeds. The code frozen here reproduces each threshold-defining maximum to the bit (cell N, k 16,
hour 218, on both worlds). The lane rule's later change cannot reach those cells, where no observed
life is shorter than the declared one.

| World | Threshold | Largest evidence seen |
|---|---|---|
| W | 4,096 | 3,207.50 |
| W-d1 | 8,192 | 4,806.06 |

**The trust map's looks on D2.** Each look applies D-4(a) against the lane incumbent with a zero
margin. A cell's mean delta is given with its 95% interval, in money per store-day. Each entry
has one candidate: the decider with the lowest pooled D1 mean J at kappa 1.

| World | Entry | Candidate | D2 | Result |
|---|---|---|---|---|
| W | L/calm | same-day sensing | Not opened: its pooled D1 mean, 399.28, is not below the lane incumbent's 398.38 | incumbent |
| W | P/calm | same-day sensing | N -0.10 [-0.26, +0.07]; S1 -0.61 [-0.78, -0.44]; S2 -0.08 [-0.23, +0.08]; S3 -0.11 [-0.29, +0.07] | fails: the upper end is above zero in N, S2 and S3 |
| W | P/surge | surge response, today's plan | S1 -1.94 [-2.54, -1.50]; N, S2 and S3 exactly 0 | **trusted** |
| W | P/supply | supply response | Not opened: 238.38 against 238.33 | incumbent |
| W | the whole map | | S1 -1.94; every other cell exactly 0 | passes |
| W-d1 | L/calm, P/calm, P/supply | sensing, sensing, supply | Not opened: 487.96 against 486.61; 361.57 against 360.81; 360.91 against 360.81 | incumbent |
| W-d1 | P/surge | surge response, today's plan | S1 -2.15 [-2.89, -1.62]; every other cell exactly 0 | **trusted** |
| W-d1 | the whole map | | as P/surge | passes |

**Power.** These are the 32 validation seeds. The mean delta is SYNAPSE minus the cell's
incumbent, with `s_c` in parentheses.

| Cell | W | W-d1 | `n_c` |
|---|---|---|---|
| N | +2.195 (2.338) | +2.603 (2.153) | 200 |
| L | 0 (0) | -0.000002 (0.00001) | 200 |
| S1 | -1.204 (2.183) | -0.820 (3.146) | 200 |
| S2, S3 | 0 (0) | 0 (0) | 200 |

**The dry run.** D3 stands in for the round, with 200 replicates per cell. Each value is a mean
delta with its 95% interval, except the ablations', which are 90% intervals, as PREREG-1 section 7
defines them. Three runs on GitHub's runners agree on every replicate: every cell's SYNAPSE orders
digest is identical across them. The final run's parts, merged on a Linux runner and on Windows by
the code frozen here, give a byte-identical analysis.

| | W | W-d1 |
|---|---|---|
| N | +2.27 [+1.87, +2.67] | +2.16 [+1.76, +2.57] |
| L | -0.001 [-0.004, +0.001] | -0.003 [-0.007, +0.000] |
| S1 | -2.09 [-2.55, -1.73]; 4.6% of the surge response's decisions clipped | -2.48 [-3.08, -1.98]; 6.3% clipped |
| S2, S3 | exactly 0 | exactly 0 |
| C1 (no cell materially worse) | holds | holds |
| C2 in S1 (one-sided bound against `M_S1`) | fails: 1.64 against 16.02 | fails: 1.84 against 16.06 |
| C2 in S2 and S3 | fails | fails |
| C3 | fails | fails |
| D-4(a) against the cell's incumbent | fails in N and in L; holds in S1, S2 and S3 | the same |
| D-4(a) against the lane incumbent | holds in every cell | holds in every cell |
| Ablation: the lane rule (90%) | measured effect: L +552 [+545, +559] | measured effect: L +447 [+441, +453] |
| Ablation: the surge response (90%) | no measured effect: S1 +2.09 [+1.78, +2.47], inside ±16.0 | no measured effect: S1 +2.48 [+2.06, +2.98] |
| Difference in differences against N (description) | S1 -4.36; S2 and S3 -2.27 | S1 -4.64; S2 and S3 -2.16 |

## Read plainly, before the round

These are the expected outcomes, stated beforehand; they are not results. If D3 is any guide, the
confirmatory run will find the following:

- **C1 holds.** SYNAPSE is no worse than the incumbent anywhere.
- **The superiority claims fail.** C2 fails in all three shock cells, and C3 fails.
- **The lane rule is the one component with a measured effect.** It is what keeps SYNAPSE from
  ordering lane P's quantities for short-lived stock.
- **The surge response's gain is real but small.** It is about 2 a store-day in S1, against a
  margin of 16.

These were expected before any challenger ran on the release world (session 6 gate, F-42 to F-46).
They are published as found. The world and the claims were not changed to make room.

## What this freeze does not fix

- **The workflow that runs the confirmatory attempt on GitHub's runners**, which session 7 writes
  from the dry run's. It is not frozen. A workflow could plant a file after the checker runs, or
  install another interpreter. Either could change a number, but not undetectably:
  - every part and every merge runs this freeze's checker, and the runner's own refusals, before
    asking for the round;
  - the merge refuses parts that are not the attempt's whole;
  - the round is public and the run deterministic. The results publish every replicate's totals,
    every part's digest and where each part ran, so anyone can recompute them with the code frozen
    here.
- **The second implementation that verifies R_C's signature.** PREREG-1 section 5 reports it beside
  the run. It is not a trigger and is not part of the runner.
- **The contest (PREREG-1 section 8) and its protocol:** sessions 8 to 10.

## Rules from here

- **Deviations.** A later change to a frozen file or choice is a deviation. So is a file added
  under a closed tree: `synapse_kernel/challengers/`, `synapse_kernel/proof/`,
  `scripts/challengers/` and `scripts/confirm/`. A deviation is recorded, dated, with its reason
  and effect, in `DEVIATIONS.md` (PREREG-1 sections 5 and 11). New files are allowed elsewhere,
  new tests included, but nothing that could stand in for the run's code.
- **An attempt is one pushed record and one workflow run.** Its record, written by
  `scripts/confirm/attempt.py`, is merged into `main` before the run starts. Its parts and its merge
  are jobs of that run, and each records the run and job it belongs to.
  - A part whose job fails before writing its output may be re-run within that workflow run. The
    run is deterministic, so a re-run gives the same bytes.
  - A run is complete when every part is written. A failed merge leaves no results file and is
    repeated on the same parts.
  - A new workflow run, or a re-run after the results exist, needs a new record.
  - The runner refuses a record whose results exist, here or on `origin/main`.
- **R_C is fixed.** It is replaced only if no public drand relay serves it by
  2026-12-12T00:00:00Z. A failure to fetch or verify on our side never replaces it.
- **The first complete run is primary.** A run corrected for a defect uses the same seeds and is
  reported beside it as a deviation.

## Known limits, stated at the freeze

- **D-4(a) against the cell's incumbent fails in N, by construction.** SYNAPSE holds I2-P in lane
  P, a reading recorded at the gate (ADR-063). I2-P trails N's incumbent I2-N by about 2.2 a
  store-day.
- **It also fails in L, by a hair:** the upper end is +0.001. SYNAPSE's first decisions come before
  any receipt shows the shelf life, so they are lane P's.
- **The gates run from the pull request's own tree.** A pull request that also rewrote a gate could
  pass it. The backstop is the OpenTimestamps proof, which anchors these sums in Bitcoin so anyone
  can check them, and the public history of `main`. A ruleset that runs the seals from `main`
  would close this; it is the operator's setting to change.
- **The power record names its composition commit, not a code digest.** Its equality with this
  freeze's whole frozen arm is checked by git when the freeze is made
  (`scripts/truth/make_freeze_c.py`), not by the checker.
- **The trust looks' raw run files are not committed.** Their digests are. The per-replicate deltas
  that the trust rule reads are in the trust records.
- **The run's environment is pinned, not universal.** The runner and the merge refuse any numpy
  but 2.4.4, which is refused rather than trusted. They record the interpreter, CPython 3.11 in the
  dry run, but do not refuse another. The analysis is the same bits on Windows and Linux, and Phi
  under Pyodide too.
- **"Already used" reads `origin/main`'s tip.** A results file later deleted from `main` would not
  stop the runner. `main`'s history and the attempt records would still show it.
- **The bytecode comparison runs under the checker's own interpreter.** Bytecode for another
  Python version is not compared. The runner runs the checker with its own interpreter, so the
  run's bytecode is the bytecode compared.
- **The checks cover the repository, not the Python environment.** They cannot see tampering below
  the repository's code, such as a patched interpreter, a patched numpy, or a package or `.pth`
  file planted in the environment. That is why:
  - the challenger runs in a process of its own;
  - every outcome is replayed by a challenger-free engine;
  - every decision is re-derived by a fresh composition.
- **Under Python 3.14 (Pyodide), freeze W's run-time check refuses a clean kernel** (truth log
  F-49). The confirmatory run uses Python 3.11 and is unaffected. The browser is session 8's.
