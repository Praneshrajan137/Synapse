# Did SYNAPSE beat a strong ordering rule?

<!-- The proof page's content (truth session 7). Generated from docs/truth/proof/PROOF.template.md by
`python -m scripts.proof_map`; the template and its words were committed before the confirmatory round.
Do not edit the generated file. -->

These numbers come from the dry run: development seeds D3 stand in for the confirmatory round, which did not exist when they were computed. They are a rehearsal, not results.

**What was claimed.** Before any result existed, three claims were sealed: SYNAPSE is never materially worse than a strong ordering rule (C1); it is materially better where shocks arrive unannounced (C2); and it wastes less at equal fill where shelf lives are short (C3).

**What was found.** SYNAPSE was never materially worse than the rule (C1 holds), and it was not shown better by the margin anywhere: neither in the three shock cells (C2) nor in waste at equal fill (C3).

**How to check it.** In the confirmatory run anyone can check it: its seeds come from drand round 34714612, a public random number nobody could know in advance; the code, the analysis and these words were frozen and anchored in Bitcoin before that round; and one command recomputes every number from the run's raw parts.

![The cost difference in every cell, with its 95% interval and margins](figures/forest-W.svg)

| Claim | On W, the sealed world | On W-d1, the calibration's other reading |
|---|---|---|
| C1, never materially worse | holds in every cell | holds in every cell |
| C2 in S1, a demand surge | not shown better by the margin: gain 2.09 [1.73, 2.55], margin 16.02 | not shown better by the margin: gain 2.48 [1.98, 3.08], margin 16.06 |
| C2 in S2, a supplier's delay | no trusted challenger acted, so identical: 0.00 [0.00, 0.00] | no trusted challenger acted, so identical: 0.00 [0.00, 0.00] |
| C2 in S3, a supplier's outage | no trusted challenger acted, so identical: 0.00 [0.00, 0.00] | no trusted challenger acted, so identical: 0.00 [0.00, 0.00] |
| C3, less waste at equal fill (L) | not supported: waste cost -0.001, upper bound +0.001; needed below -14.53 | not supported: waste cost -0.003, upper bound +0.001; needed below -14.53 |

Costs are a store-day, SYNAPSE minus the incumbent, with 95% intervals. A gain is the incumbent's
cost minus SYNAPSE's; C2's margin is the least gain it counts.

A claim "not shown better by the margin" means the run could not show a gain as large as the margin
fixed in advance. It does not mean SYNAPSE did nothing: the intervals above say what it did. Studies
whose methods are accepted before any result exists (registered reports) report positive results far
less often than ordinary papers. In one count in psychology, each paper's first hypothesis was
supported in 44% of 71 registered reports, against 96% of 152 ordinary ones (Scheel, Schijen and
Lakens, 2021). This is that kind of result.

## What each part of SYNAPSE did

- The lane rule (Freshness Guardian) has a measured effect: removing it raises cost by 552.12 a store-day in L (shelf lives halved) [90%: +544.71, +559.17], an interval wholly outside the margin of 14.53.
- The surge response (Disruption Shield) has no measured effect by PREREG-1's rule: in every cell, the 90% interval of what removing it changes lies inside the margin either way; in S1 (a demand surge) it is +2.09 [90%: +1.78, +2.47].
- On W-d1, the calibration's other reading, the verdict is the same.

## Check it yourself

1. **The random seeds.** This page shows the dry run, whose seeds are the fixed development seeds D3, so there is no round to check yet; the confirmatory run's seeds come from drand round 34714612. Two independent programs verify the round's
   signature and re-derive every replicate's seed:
   `node scripts/beacon/verify_confirm.mjs --results <the two results files>` (JavaScript,
   `@noble/curves`, after `npm ci --ignore-scripts` in `scripts/beacon`), and
   `go run . -results <file> -results <file>` in `scripts/beacon/go` (drand's own crypto libraries).
2. **What was fixed before the round, anchored in Bitcoin.** Each sums file below has an
   OpenTimestamps proof beside it in `docs/truth/sealed/`:
   - the claims and the analysis plan, PREREG-1 (`SHA256SUMS`, Bitcoin block 976528);
   - the world and its incumbent, freeze W (`SHA256SUMS-W`, blocks 977338 and 977367);
   - the second world, deviation 1 (`SHA256SUMS-D1`, block 977462);
   - SYNAPSE's composition, the analysis code and the runner, freeze C (`SHA256SUMS-C`, block 978278).

   The words on this page and the map's (`docs/truth/proof/SHA256SUMS-BLIND`) were stamped before the
   round too.
3. **The run itself.** The confirmatory run is one pushed record and one workflow run of `.github/workflows/confirm.yml`. Every part and both results files are attested to that
   workflow; check one with
   `gh attestation verify <file> -R <repository> --signer-workflow <repository>/.github/workflows/confirm.yml`.
   The run's logs, its metadata and the attestation bundles are kept in the repository
   (`docs/truth/confirm/archive/`), because GitHub deletes them after 90 days. With no network, add
   `--bundle <its bundle in the archive> --custom-trusted-root <the archive's trusted_root.jsonl>`.
4. **Every number.** `python -m scripts.proof_map --check`, in the runner's own environment
   (`pip install --require-hashes --only-binary :all: -r .github/confirm/requirements.txt`, numpy
   2.4.4), recomputes both worlds from the run's raw parts with the frozen code, refuses unless they
   equal the published results, and compares every file of the map byte for byte.

## What this does not show

- **A simulated store, not a real one.** The world was fitted to a public retail dataset, with 300
  items, batches that spoil, and suppliers with lead times. It is one store, one measured week per
  replicate, and one shock at a time.
- **Not every agent of SYNAPSE.** The agents' jobs run here as light, exact policies under exactly the
  incumbent's information. Their trained models are not part of this comparison.
- **The margins were chosen before the run.** C2 asks for at least 16.02 a store-day in S1,
  about one point of fill rate in money. A smaller gain can be real and still not count.
- **The randomness rests on drand's League of Entropy.** Nobody could know the round in advance unless
  the League's threshold of independent members colluded.
