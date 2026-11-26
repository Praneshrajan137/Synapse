# FREEZE C - SYNAPSE's composition, its trust map, the power and the analysis, fixed before the confirmatory round

**Frozen by truth session 6 (prepared 2026-11-24 to 26), under PREREG-1 section 5.** This freeze
was made before the confirmatory round R_C = 34714612 of drand quicknet, emitted at
2026-12-11T00:00:00Z.

**No confirmatory seed was fetched, derived or used before this freeze was pushed.** Only
`scripts/confirm/run.py` derives one, and only when all of these hold:

- a pushed attempt record names it;
- this freeze holds;
- the round has been emitted.

**How to check it.** Anywhere, with the standard library and without git, run
`python docs/truth/sealed/check_freeze_c.py`. It runs in three places:

- **CI.** On every pull request and every push to `main` (`.github/workflows/seals.yml`). The same
  job checks PREREG-1's seal, freeze W and deviation 1, and applies the add-only rule for
  `docs/truth/sealed/`.
- **The runner.** On every machine, for every part and every merge, before it asks for the round.
- **Your copy.** Run the command above.

**What the sums cover.** `SHA256SUMS-C` lists every frozen file with the sha256 of its bytes as git
stores them. The list includes `SHA256SUMS`, `SHA256SUMS-W` and `SHA256SUMS-D1`, so freeze C is
chained to PREREG-1's seal, to freeze W and to deviation 1.

**How the items are checked.** `freeze-c.json` states each item below as data, and the checker
ticks it against the frozen files. Its `base_commit` is the commit on which the files were hashed.

**The time witnesses** are two:

- the server-side merge time of this freeze's pull request;
- an OpenTimestamps proof of `SHA256SUMS-C`, in `SHA256SUMS-C.ots`. It sits beside the sums and is
  upgraded once Bitcoin confirms it.

A fresh-context attack on this candidate is under way; its findings and their repairs will be stated here before the freeze is pushed.

## What is frozen, item by item (PREREG-1 section 5)

| Item | Where | What it holds |
|---|---|---|
| The composition | `synapse_kernel/challengers/` (every file; a closed tree), ADR-063 | See "How the composition decides" below the table |
| Its named components | `freeze-c.json`, `worlds.*.named_components` | The lane rule (Freshness Guardian), and each trusted decider. On both worlds that is the surge response with today's plan (Disruption Shield). The guard and the arbiter are governance (D-2, D-4) and are not ablated |
| Its trust map | `docs/truth/composition/params-{W,W-d1}.json`, `trust-{W,W-d1}.json` | `{P/surge: surge_today}` on both worlds; every other entry stays with the lane incumbent |
| Fitted on exploratory seeds only | the six kappa records (tuning, k 0-31); `docs/truth/challengers/surge-threshold.json` (tuning and D1); the trust records (D1, k 64-191; D2, k 192-319) | No fit touched validation (k 32-63), D3, D4 or the scoping seeds. The checker reads every range from the records |
| Evaluation counts | the kappa records, the trust records | 2,040 to 4,672 replicate-evaluations per kappa table, each final table re-run in reported mode and equal to the bit. Every look at D2, with its per-replicate deltas and the digests of its 32 run files per world |
| `s_c` and `n_c` | `docs/truth/composition/power.json` | On the 32 validation seeds, with the composition as frozen. It ran at `4f58222`, whose challenger code and parameters `git diff` finds equal to this freeze's. **`n_c` = 200 in every cell on both worlds** |
| The analysis code | `synapse_kernel/proof/analysis.py`, and the runner's merge and per-item breakdown | See "What the analysis computes" below the table |
| The numpy version | `freeze-c.json`, `numpy` | 2.4.4. Another version is accepted only if the bootstrap stream's golden digest (`1b3cf648...`) is equal; it was equal on 2.4.6 on Linux |
| The runner and its attempt rule | `scripts/confirm/` (a closed tree), `scripts/challengers/child.py` and `isolate.py`, `synapse_beacon/` | One attempt per pushed record (ADR-064). See "What the runner refuses" below |
| The dry run | `docs/truth/composition/dry-run-{W,W-d1}.json` | Every statistic of the confirmatory run, the per-item breakdown included, on D3 (k 448-647) standing in for the round |
| The tests that define a defect | `tests/kernel/challengers/`, `tests/kernel/proof/`, `tests/confirm/` | PREREG-1 section 5 allows a corrected run only after "a failure of a test committed before freeze C, or a crash" |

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
- the clipped share;
- the per-item breakdown (computed in the runner).

**What the runner refuses.** It runs only if all of these hold:

- the attempt's record is on `origin/main` byte for byte;
- no results file names that record;
- the record names R_C and the digest of these sums;
- this freeze holds;
- R_C has been emitted.

Its merge refuses a part that is not the attempt's whole.

## The numbers fixed here

**Surge thresholds.** Each is the smallest power of two at which the pooled surge detector raises
no alarm. It was fed the lane incumbent's own operation in N, S2 and S3 on the tuning and D1
seeds.

| World | Threshold | Largest evidence seen |
|---|---|---|
| W | 4,096 | 3,208 |
| W-d1 | 8,192 | 4,806 |

**The trust map's looks on D2.** Each look applies D-4(a) against the lane incumbent with a zero
margin. A cell's mean delta is given with its 95% interval, in money per store-day. Each entry
has one candidate: the decider with the lowest pooled D1 mean J at kappa 1.

| World | Entry | Candidate | D2 | Result |
|---|---|---|---|---|
| W | L/calm | same-day sensing | Not opened: its pooled D1 mean, 399.28, is not below the lane incumbent's 398.38 | incumbent |
| W | P/calm | same-day sensing | N -0.10 [-0.26, +0.07]; S1 -0.62 [-0.78, -0.45]; S2 -0.08 [-0.24, +0.08]; S3 -0.11 [-0.29, +0.07] | fails: the upper end is above zero in N, S2 and S3 |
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
delta with its 95% interval.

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
| Ablation: the lane rule | measured effect: L +552 [+545, +559] | measured effect: L +447 [+441, +453] |
| Ablation: the surge response | no measured effect: S1 +2.09 [+1.78, +2.47], inside ±16.0 | no measured effect: S1 +2.48 [+2.06, +2.98] |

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

- **The orchestration of the confirmatory run:** the workflow that spreads its parts over GitHub's
  runners, which session 7 writes. It cannot change a number, for three reasons:
  - every part and every merge runs this freeze's checker before asking for the round;
  - the merge refuses parts that are not the attempt's whole;
  - the run is deterministic.
- **The second implementation that verifies R_C's signature.** PREREG-1 section 5 reports it beside
  the run. It is not a trigger and is not part of the runner.
- **The contest (PREREG-1 section 8) and its protocol:** sessions 8 to 10.

## Rules from here

- **Deviations.** A later change to a frozen file or choice is a deviation. So is a file added
  under a closed tree: `synapse_kernel/challengers/`, `synapse_kernel/proof/`,
  `scripts/challengers/` and `scripts/confirm/`. A deviation is recorded, dated, with its reason
  and effect, in `DEVIATIONS.md` (PREREG-1 sections 5 and 11). New files are allowed elsewhere,
  new tests included.
- **Attempts.** An attempt is any execution that reads R_C's signature. Its record is written by
  `scripts/confirm/attempt.py` and pushed to `main` before the attempt runs.
  - The runner refuses a record that a results file has used.
  - A crashed execution leaves no results file, so a second execution of its record is refused by
    procedure, not by code. Every execution runs on GitHub's runners, whose run history is public.
    The run is deterministic, so repeating it cannot select a result.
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
- **The power record names its composition commit, not a code digest.** Its equality with this
  freeze is checked by git when the freeze is made (`scripts/truth/make_freeze_c.py`), not by the
  checker.
- **The trust looks' raw run files are not committed.** Their digests are. The per-replicate deltas
  that the trust rule reads are in the trust records.
- **The checks inside a process cannot see tampering below Python,** such as a patched interpreter
  or a patched numpy. That is why:
  - the challenger runs in a process of its own;
  - every outcome is replayed by a challenger-free engine;
  - every decision is re-derived by a fresh composition.
