# Did SYNAPSE beat a strong ordering rule?

<!-- The proof page's content (truth session 7). Generated from docs/truth/proof/PROOF.template.md by
`python -m scripts.proof_map`; the template and its words were committed before the confirmatory round.
Do not edit the generated file. -->

**What this is.** SYNAPSE is a system of software agents for running a grocery store's supply chain.
This test asks one narrow question: in a simulated store fitted to a public demand dataset
(FreshRetailNet-50K), do SYNAPSE's orders beat a strong classical ordering rule? That rule, the
incumbent below, is in each situation the better of two base-stock rules (one of them waste-aware),
tuned for every item and part of the day, with that situation's data, as a good planner would.
SYNAPSE is not told which situation it is in: it places the order of the rule tuned for the
situations it cannot tell apart, unless one of its agents has earned trust for the case at hand, and
a guard keeps any agent's order between half and twice the incumbent's. Its agents ran as simple,
exactly specified policies that see only what the incumbent sees; their trained models were not
tested. Five situations ("cells") are compared, each over 200 simulated weeks: no shock (N), shelf
lives halved (L), a demand surge (S1), a supplier's delay (S2) and a supplier's outage (S3).

These numbers come from the confirmatory run on drand round 34714612, whose seeds nobody could know before 2026-12-11T00:00:00Z: the first complete run on those seeds, which PREREG-1, the pre-registration sealed on 2026-11-19, set in advance as the test of its claims.

**What was claimed.** Before any result existed, three claims were sealed: SYNAPSE is never materially worse than a strong ordering rule (C1); it is materially better where shocks arrive unannounced (C2); and it wastes less at equal fill where shelf lives are short (C3).

**What was found.** No. SYNAPSE was never materially worse than the rule (C1 holds), but it was not shown better by the margin anywhere: not in the three shock cells (C2), and not in waste at equal fill (C3).

**What was expected.** That C2 would not be shown was expected (ADR-063, F-43). On development seeds, SYNAPSE's surge response, the one challenger it trusts, gained about 2 a store-day in S1, where C2's test needed a mean gain of about 16.4; even an instrument told of a surge the moment it begins gains only about 23. In S2 and S3 no challenger is trusted for a supplier's delay or outage, and on development seeds SYNAPSE placed exactly the incumbent's orders there. That C3 would not be shown was expected (F-44): even perfect knowledge of each day's demand level, added to the incumbent's own rule for short shelf lives, cuts the cost of waste in L by about 6 a store-day, against a margin of 14.5. These expectations were recorded after the claims were sealed and before the round, all on development seeds: in ADR-063, in `docs/truth/composition/power.json`, and as findings F-43 and F-44 in `docs/truth/log/session-06.md`.

**How to check it.** Anyone can check it: the seeds came from drand round 34714612, a public random number nobody could know in advance, whose number PREREG-1 fixed before it was emitted; the code and the analysis were frozen and anchored in Bitcoin before that round, and this page's wording for every possible outcome was committed before it, so the run's numbers only chose which words appear; and one Python command recomputes every number here from the run's raw parts.

![The cost difference in every cell, with its 95% interval and margins](figures/forest-W.svg)

| Claim | On W (primary) | On W-d1 (deviation 1's recalibrated world) |
|---|---|---|
| C1, never materially worse | holds in every cell; closest in N (no shock): cost's upper bound +2.82 against a margin of 14.53 | holds in every cell; closest in N (no shock): cost's upper bound +2.63 against a margin of 14.53 |
| C2 in S1, a demand surge | a gain below the margin: 1.43 [1.14, 1.80], margin 16.02 | a gain below the margin: 1.93 [1.52, 2.46], margin 16.06 |
| C2 in S2, a supplier's delay | no challenger acted, so exactly the incumbent's orders: cost difference 0.00 [0.00, 0.00] | no challenger acted, so exactly the incumbent's orders: cost difference 0.00 [0.00, 0.00] |
| C2 in S3, a supplier's outage | no challenger acted, so exactly the incumbent's orders: cost difference 0.00 [0.00, 0.00] | no challenger acted, so exactly the incumbent's orders: cost difference 0.00 [0.00, 0.00] |
| C3, less waste at equal fill (L) | not shown: waste cost 0.00, upper bound 0.00; needed below -14.53 | not shown: waste cost -0.004, upper bound -0.000; needed below -14.53 |

Costs are in the world's money units per store per day, SYNAPSE minus the incumbent, with 95%
intervals: negative means SYNAPSE cost less. A gain is the incumbent's cost minus SYNAPSE's. Each
cell's margin, about one point of fill rate in money, was fixed for each world before the round.
C3's bounds in the table, like C2's in the map, are one-sided, at the level of the step of Holm's
procedure that decided each: 1 - 0.025/h with h hypotheses left, 99.375% while all four remain.

A claim not shown is one whose test did not clear the margin fixed in advance; the interval beside it
says how far the result lay from that margin. Tests whose methods are fixed before any result exists
often end without a positive finding: in one count in psychology, the first hypothesis was supported
in 44% of 71 registered reports, against 96% of 152 ordinary papers (Scheel, Schijen and Lakens,
2021, *Advances in Methods and Practices in Psychological Science* 4(2)).

## What each part of SYNAPSE did

Two parts are named. The lane rule (Freshness Guardian) switches SYNAPSE to the incumbent's rule for
short shelf lives once the store sees them; the surge response (Disruption Shield) plans today's hours
during a detected demand surge. Each is judged by removing it and comparing SYNAPSE with itself, not
with the incumbent, on 90% intervals, as PREREG-1 fixed.

- The lane rule (Freshness Guardian) has a measured effect: removing it raises SYNAPSE's own cost by 556.46 a store-day in L (shelf lives halved) [90%: +549.82, +562.99], an interval wholly outside the margin of 14.53.
- The surge response (Disruption Shield) has an effect too small to count by PREREG-1's rule ("no measured effect"): in every cell, the 90% interval of what removing it changes lies within the margin either side of zero; in S1 (a demand surge) it is +1.43 [90%: +1.18, +1.74].
- On W-d1, the world recalibrated under deviation 1, every claim and every named component has the same verdict as on W.

## Check it yourself

1. **The random seeds.** PREREG-1, sealed on 2026-11-19, named drand quicknet round 34714612 before
   it existed: quicknet emits a round every 3 seconds from its genesis at 2023-08-23T15:09:27Z, so that
   round came out at 2026-12-11T00:00:00Z, and its number could not be picked afterwards.
   They came from drand quicknet round 34714612, emitted at 2026-12-11T00:00:00Z, whose signature begins a65678403be0de03; it is recorded with the results, so checking it needs no relay.
   Replicate j's seed comes from `SHA-256("synapse/prereg-1/confirm/" || signature || j)`, with j
   written as 8 bytes, big-endian: the digest's first 8 bytes, read as a big-endian number, shifted
   right by one bit (PREREG-1 section 5), so any one can be checked by hand. Two
   independent programs verify the round's signature and re-derive every replicate's seed:
   `node scripts/beacon/verify_confirm.mjs --results <the two results files>` (JavaScript,
   `@noble/curves`, after `npm ci --ignore-scripts` in `scripts/beacon`), and
   `go run . -results <file> -results <file>` in `scripts/beacon/go` (drand's own crypto libraries).
2. **What was fixed before the round, anchored in Bitcoin.** Each sums file below has an
   OpenTimestamps proof beside it in `docs/truth/sealed/`:
   - the claims and the analysis plan, PREREG-1 (`SHA256SUMS`, Bitcoin block 976528);
   - the world and its incumbent, freeze W (`SHA256SUMS-W`, block 977338);
   - the second world, deviation 1 (`SHA256SUMS-D1`, block 977462);
   - SYNAPSE's composition, the analysis code and the runner, freeze C (`SHA256SUMS-C`, block 978278).

   This page's wording for every possible outcome, the code that chooses among them and the attempt
   record were committed before the round too: `docs/truth/proof/SHA256SUMS-BLIND` lists them, and
   the OpenTimestamps proof beside it names the Bitcoin block that holds it, whose time says by when.
   The run's numbers only chose which of the words appear.
3. **The run itself.** One attempt record, a file committed to this repository before the run that names the round and a one-time code, and one workflow run of `.github/workflows/confirm.yml`.
   The run checker (`python -m scripts.check_run`) passed this run in full, every attestation included: each part and both results files are attested to that workflow. Check one with
   `gh attestation verify <file> -R <this repository> --signer-workflow <this repository>/.github/workflows/confirm.yml`.
   The run's logs, its metadata and the attestation bundles are kept in this repository
   (`docs/truth/confirm/archive/`), because GitHub deletes them after 90 days. With no network, add
   `--bundle <its bundle in the archive> --custom-trusted-root <the archive's trusted_root.jsonl>`.
4. **Every number.** One Python command, `python -m scripts.proof_map --check`, in the runner's own
   environment (`pip install --require-hashes --only-binary :all: -r .github/confirm/requirements.txt`,
   numpy 2.4.4), recomputes both worlds from the run's raw parts with the frozen code, refuses unless
   they equal the published results, and compares every file of the map
   (`docs/truth/proof/map/MAP.md`, the cell-by-cell report this page summarises) byte for byte.
5. **The simulation itself.** The raw parts come from the frozen simulation, which gives the same
   result on another machine: a chunk of the dry run, re-run on Windows, matched GitHub's Linux
   runners in every decision and every cost (truth session 7, S7-M-26). The attempt's own parts
   cannot be re-run that way, because re-running them would read the round again, which PREREG-1
   counts as a new attempt; their attestations and the two seed verifiers stand for them instead.

## Deviations

What departed from PREREG-1 as sealed: deviation 1, recorded before the round, then the run's own,
each dated, with its effect on these numbers.

| Deviation | Dated | What departs from PREREG-1 | Effect on this map |
|---|---|---|---|
| 1, the calibration's other reading | 2026-11-24 | Section 2: the world recalibrated after freeze W, as a second world W-d1 beside the frozen one | Every claim is judged on W, as sealed, and reported on W-d1 beside it |

The confirmatory run itself departed from nothing sealed: one pushed record and one workflow run, every part and the merge started with the fixed command, and the run checker passed it in full.

## What this does not show

- **A simulated store, not a real one.** The world was fitted to FreshRetailNet-50K, with 300 items,
  batches that spoil, and suppliers with lead times. It is one store, one measured week per
  replicate, and one shock at a time.
- **Not every agent of SYNAPSE, nor its trained models.** Its agents' jobs ran here as simple, exactly
  specified policies under exactly the incumbent's information.
- **The margins were chosen before the run.** C2 asks for at least 16.02 a store-day in S1,
  about one point of fill rate in money. A smaller gain can be real and still not count.
- **The randomness rests on drand's League of Entropy.** Nobody could know the round in advance unless
  the League's threshold of independent members colluded.
