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
| B, fixes | A failed part had no defined path; executions were neither confined to nor recorded on GitHub's runners; the attempt trusted the checkout's own freeze C; a rehearsal would overwrite frozen files; failures came only after the signature was read; the confirmatory path had never run | ADR-064's rules (below). Each refusal is in `run.py` and tested. Confinement to GitHub's runners is the workflow's: `run.py` records each part's and merge's run and job, which GitHub's public run history can confirm while GitHub keeps it (at most 90 days). The rehearsal ran on GitHub's runners and found that `drand.cloudflare.com` refuses urllib's default User-Agent; the runner now sends a generic one |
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
candidate was not pushed (truth log, session 6, F-56 and F-57). Its repair was itself reviewed, and
replaced (below).

| Finding | What could go wrong | Resolved by |
|---|---|---|
| Blocker 1 | `scripts` has no `__init__`, so a root-level `scripts.py` (or `.pyw`, `.pyc` or an extension) is found before it. Pointing its `__path__` at the real folder keeps every frozen module loading, and dropping its `__file__` hides it from the runner's module audit | First, a list of refused root-level names in the checker. After the third review, the launcher: an attempt never searches the root (below). The checker still refuses a root-level module named after the run's own packages |
| Blocker 2 | A checked-hash `.pyc` carrying the frozen source's hash and other code loads in place of the source. CPython checks only the hash, whose key is public | First, a bytecode comparison in the checker. After the third review, the launcher: an attempt compiles every module of the repository from its checked source and reads no bytecode cache (below). A `.pyc` outside `__pycache__` in a closed tree counts as an unlisted file |
| Fix 1 | This document said the runner enforces CPython 3.11; it only records it | Reworded. The interpreter is now an item: the checker ticks the dry run's (3.11.18 on every part and both merges). The runner records it and does not refuse another; the workflow fixes it |
| Fix 2 | "Each enforced in `run.py`" overstated confinement to GitHub's runners | Reworded (the B row above) |
| Fix 3 | "The workflow cannot change a number" overstated it | Reworded: it cannot change one undetectably (below) |
| Notes | Freeze W's and deviation 1's files were checked only after the round was read. The audit's exemption for the Python environment failed open for an environment that holds the repository. The argv clearing and that exemption were untested. The add-only gate failed open when git failed and accepted any change to a proof. "Exact" Phi overstated it. One finding had no plant. Further notes: "already used" reads `main`'s tip; shallow checkouts; stray files in closed trees | The checker re-hashes every file of the chained sums and runs the earlier checkers, so the runner checks them before the round. It refuses an environment that holds the repository. Tests now show the clearing and the exemption failing without their code. The gate fails closed, and lets a proof change only if it commits to the same digest. The rest is reworded here or carried to the confirmatory workflow |

Each repair was shown failing on a plant. The candidate built from these repairs was stamped on
2026-11-30 and was not pushed either.

**A third fresh-context reviewer** checked those repairs, read-only, and showed both its blockers
working. They came through the opening the first two blockers had: a process started at the
repository's root imports from the root. That includes modules the run only *tries* to import and
modules a library loads by name. Three reviews had each found routes the previous list lacked, so
the opening itself is closed now, by construction rather than by a list (truth log, session 6,
F-58 and F-59).

| Finding | What could go wrong | Resolved by |
|---|---|---|
| Blocker 1 | CPython 3.11's `copy` and `pickle` try `from org.python.core import PyStringMap`. So a root-level `org/python/core.py`, or `org.py`, ran inside `import scripts.confirm.run`, and no list measured from the modules that load names a module that is only tried | The launcher keeps the root off the import path, so nothing there is ever imported |
| Blocker 2 | A root-level `.dist-info` whose `[pydantic]` entry point names any importable module ran inside the beacon self-test, through py_ecc and pydantic's plugin loader | The launcher: the root's distributions are not on the path, and pydantic's plugins are switched off |
| Fix 1 | The runner checks this freeze after its own imports, so a stand-in that ran first could remove itself before the check | The launcher keeps stand-ins out before anything runs. The confirmatory workflow also runs the checker as a step of its own, before the runner starts |
| Fix 2 | Bytecode written with debug ranges off differed from a fresh compile, so the checker refused a correct tree | The bytecode comparison is gone: an attempt never reads a cache |
| Fix 3 | "The run's bytecode is the bytecode compared" was false for a run that reads caches from a cache prefix | Gone with the comparison |
| Notes | Code equality skips some fields. Caches written by tools or by other interpreters failed the checker. A root name differing only in case failed it on Windows. `scripts` shares its name with an installed namespace. The add-only gate accepts any proof that keeps its digest. Micro versions differ. Some wording | The comparison and the standard library's name list are gone, and with them their false failures. Names are matched with their case. The rest is worded below, or stated as a limit |

Both blockers and the launcher's every element are shown by `tests/confirm/test_launch.py`:
- every route the three reviews found is planted at once;
- started at the root, each plant runs;
- started through the launcher, none runs, and every arm's orders are the same;
- the test fails if the launcher reads bytecode caches, or finds modules by the normal search.

**A fourth fresh-context reviewer** checked the launcher. It found no route into a process through
the launcher's import system. Its blocker is about what the runner can know, and it was proven by
intervention (truth log, session 6, F-60). The launcher's and the runner's code did not change;
their docstrings did, so the dry run was run again through the launcher, and it gives the same
numbers.

| Finding | What could go wrong | Resolved by |
|---|---|---|
| Blocker | Another entry script, one that isolates itself and installs the launcher's finder before running its own code, passes the runner's check and records `launched_frozen` and the frozen digest, as the launcher does. Nothing inside a process can tell which script started it | The command is fixed in this freeze. Every job's command is checked in the run's log before a number is published (rules, below). The claims now say what the runner checks and what it cannot |
| Fix 1 | `imports` was called the code a run imported. It is the digest of the modules the sums allow, and it does not cover the entry script | Reworded here, in the launcher and in the runner |
| Fix 2 | "No published number comes from a run started at the root" was false: the fits', measurements' and thresholds' records were computed that way | Narrowed to the dry run and the attempt, with the records' provenance stated |
| Notes | git runs hooks configured in the checkout. A virtual environment inside the checkout is on the import path on Windows | Stated as limits, below |

## What is frozen, item by item (PREREG-1 section 5)

| Item | Where | What it holds |
|---|---|---|
| The composition | `synapse_kernel/challengers/` (every file; a closed tree), ADR-063 | See "How the composition decides" below the table |
| Its named components | `freeze-c.json`, `worlds.*.named_components` | The lane rule (Freshness Guardian), and each trusted decider. On both worlds that is the surge response with today's plan (Disruption Shield). The guard and the arbiter are governance (D-2, D-4) and are not ablated |
| Its trust map | `docs/truth/composition/params-{W,W-d1}.json`, `trust-{W,W-d1}.json` | `{P/surge: surge_today}` on both worlds; every other entry stays with the lane incumbent |
| Fitted on exploratory seeds only | the six kappa records (tuning, k 0-31); `docs/truth/challengers/surge-threshold.json` (tuning and D1); the trust records (D1, k 64-191; D2, k 192-319) | No fit touched validation (k 32-63), D3, D4 or the scoping seeds. The checker reads every record's seed range and checks it against its role (see the list after the table) |
| Evaluation counts | the kappa records, the trust records | 2,040 to 4,672 replicate-evaluations per kappa table. Each final table was re-run in reported mode and equals the record to the bit, and the counts are consistent with the search's record. Every look at D2 is published, with its per-replicate deltas and the digests of its run files: 32 on W, 28 on W-d1 |
| `s_c` and `n_c` | `docs/truth/composition/power.json` | On the 32 validation seeds, run with the code frozen here. **`n_c` = 200 in every cell on both worlds** |
| The analysis code | `synapse_kernel/proof/analysis.py`, and the runner's merge and its description | See "What the analysis computes" below the table. Phi and its inverse are computed in decimal arithmetic far beyond double precision and rounded once, so the analysis gives the same bits on every platform tested: Windows and Linux, and Phi under Pyodide |
| The numpy version | `freeze-c.json`, `numpy`; `scripts/confirm/run.py`, `NUMPY` | 2.4.4. The runner and the merge refuse any other version, and the bootstrap stream's golden digest (`1b3cf648...`) is also checked |
| Also: the interpreter | `freeze-c.json`, `python` | CPython 3.11. The dry run's 100 parts and both merges ran 3.11.18. The runner records the version and does not refuse another, so the confirmatory workflow, which session 7 writes, must install 3.11 |
| The runner, its launcher and its attempt rule | `scripts/confirm/` (a closed tree, `launch.py` included), `scripts/challengers/child.py` and `isolate.py`, `synapse_beacon/` | One attempt per pushed record and one workflow run (ADR-064), started through `python -I scripts/confirm/launch.py`. See "What the runner refuses" and "How an attempt starts" below |
| The dry run | `docs/truth/composition/dry-run-{W,W-d1}.json` | Every statistic of the confirmatory run, on D3 (k 448-647) standing in for the round. Its 100 parts ran through the launcher in GitHub run 46564305741 and were merged on a runner in the same run. Each part and merge records its run, which GitHub's public history shows until GitHub deletes it (see the known limits), and the digest of the modules the frozen sums allow. The records keep each part's digest and every replicate's totals |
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

- an attempt whose process does not import as `python -I scripts/confirm/launch.py` arranges;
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
a part that did not record importing as the launcher arranges, and children of an arm that were launched with different
inputs.

**How an attempt starts: the launcher.** `python -I scripts/confirm/launch.py <arguments>`. The
reviews found that a process started at the repository's root runs whatever the root offers under
a name it imports, or merely tries to import, or that a library loads by name. No list of refused
names bounds that. So an attempt does not search the root at all:

- **Isolated.** With `-I`, Python puts neither the working directory nor the launcher's folder on
  `sys.path`, and it ignores every `PYTHON*` variable. The launcher refuses to start otherwise, or
  if the root is on the path anyway.
- **Frozen sources only.** A finder placed first on `sys.meta_path` serves `scripts`,
  `synapse_kernel` and `synapse_beacon`, and every module under them, only from files that freeze C,
  freeze W or deviation 1 lists. Each file is checked against its digest and compiled from those
  bytes; no bytecode cache is read or written. Any other name under those three cannot be imported.
- **No plugins.** `PYDANTIC_DISABLE_PLUGINS` is set.
- **Every process.** Spawned workers and challenger processes re-run the launcher and inherit `-I`.

**What the runner checks, and what it cannot.** `run.py` refuses an attempt whose process does not
import as the launcher arranges: isolated, with the root off the import path, and the runner served
by the launcher's frozen loader. That refuses a run started at the root, or by an edited launcher.
Each part and merge records:
- `launched_frozen`, whether it imports that way;
- `imports`, the digest of every module the launcher's sums allow. This is not a log of what was
  imported.

The checker recomputes that digest from these sums, and every part and merge of the dry run
recorded it. So the dry run could import, from the repository, only the modules frozen here.

Nothing inside a process can tell which script started it. The fourth review showed this, and it
was proven by intervention. Another entry script can isolate itself, install the launcher's
finder, and run its own code before the runner. It then passes the runner's check and records
`launched_frozen` and the frozen digest just as the launcher does.

**The command is therefore part of this freeze.** Every part and merge of an attempt is started
with exactly `python -I -u scripts/confirm/launch.py`, followed by the runner's own arguments. The
entry point is decided where that command is written: in the confirmatory workflow, which is
public in the repository before the round, and in each job's log, which GitHub keeps for at most
90 days. Before a number is published, every job's command in the run's log is checked against
this one, and the logs are archived beside the results (rules, below).

**The checker's own rules, for a run started at the root.** Tests and local runs use `python -m`,
which searches the root. For those runs, the checker refuses:
- a `scripts/__init__`;
- a root-level module named `scripts`, `synapse_kernel` or `synapse_beacon`;
- a package or extension module beside a frozen module;
- a link, or an unlisted file in a closed tree, a `.pyc` included;
- a Python environment that holds the repository, which would hide the repository from the runner's
  module audit.

Names are matched with their case, as CPython matches them. These rules guarantee nothing beyond
themselves. No dry-run or attempt number comes from a run started at the root. The fits,
measurements and thresholds were computed at the root (`python -m scripts.challengers.*`), before
those routes were known. Their records are frozen by digest, and each can be recomputed with the
code frozen here.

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
defines them. Five runs on GitHub's runners agree on every replicate. The first three were started
at the root. The fourth and the fifth were started through the launcher (runs 46480488941 and
46564305741); the fifth came after the launcher's and the runner's docstrings were corrected, and
it is the one kept here. Every cell's SYNAPSE orders digest is identical across all five. The
fifth's records equal the third's in every computed field: the analysis, the per-item breakdown,
the rows, the orders digests and the differences in differences. The fourth's parts, merged on a
Linux runner and on Windows through the launcher, gave a byte-identical analysis, and the fifth's
analysis equals the fourth's.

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
  from the dry run's. It is not frozen, though the command it must run is (above). A workflow
  could plant a file after the checker runs, install another interpreter, add git hooks to the
  checkout, or start the runner through another entry script. Any of these could change a number,
  but not undetectably:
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
- **An attempt's command is fixed.** Every part and merge is started with exactly
  `python -I -u scripts/confirm/launch.py`, followed by the runner's arguments. Before any number
  of an attempt is published:
  - each job's command is read from the run's log and checked against this one;
  - the run's workflow file is read at the run's commit;
  - the run's logs and records are archived beside its results, since GitHub deletes them after
    at most 90 days.

  A run started any other way is not an attempt of this freeze. Its record is still spent, and it
  is reported beside the first complete run as a deviation.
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
- **Only an attempt is protected by the launcher.** A run started at the root (`python -m`), as
  tests and local runs are, imports from the root. The checker's rules for such runs are listed
  above. No dry-run or attempt number comes from one. The fits, measurements and thresholds were
  computed that way, before the routes were known, and can be recomputed with the code frozen here.
- **GitHub forgets.** Since 2026-10-01, GitHub deletes a public repository's workflow runs,
  checks, logs and artifacts after at most 90 days. The dry run's runs cited here will be gone
  from GitHub by about 2027-03-01; its records keep each part's digest, every replicate's totals
  and each part's environment. An attempt's logs and records are archived beside its results.
- **Which script started a process cannot be checked from inside it.** An entry script that
  isolates itself and installs the launcher's finder passes the runner's check (fourth review). The
  command is fixed in this freeze and checked in the run's log instead.
- **The runner calls git**, to read `origin/main` for the attempt rule. git runs any hooks or
  commands configured in the checkout's own `.git`, which no sums file covers. A fresh checkout on
  GitHub's runners has none, and the workflow that could add them is public.
- **The add-only gate checks a changed proof's digest, not the proof.** An upgraded
  OpenTimestamps proof must commit to the same sums. Whether it is a valid proof is checked by
  verifying it against Bitcoin, which session 7 does when it upgrades this one. git keeps every
  earlier proof.
- **The checks cover the repository, not the Python environment.** They cannot see tampering below
  the repository's code, such as a patched interpreter, a patched numpy, or a package or `.pth`
  file planted in the environment. A virtual environment inside the checkout is the environment's
  too, and its folder is on the import path on Windows. The launcher does not change that: it
  decides what the repository supplies, not what the environment does. That is why:
  - the challenger runs in a process of its own;
  - every outcome is replayed by a challenger-free engine;
  - every decision is re-derived by a fresh composition.
- **Under Python 3.14 (Pyodide), freeze W's run-time check refuses a clean kernel** (truth log
  F-49). The confirmatory run uses Python 3.11 and is unaffected. The browser is session 8's.
