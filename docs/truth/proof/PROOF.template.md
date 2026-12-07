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

{{run_kind}}

**What was claimed.** {{claimed}}

**What was found.** {{found}}

**What was expected.** {{expected}}

**How to check it.** {{check}}

![The cost difference in every cell, with its 95% interval and margins](figures/forest-W.svg)

| Claim | On W (primary) | On W-d1 (deviation 1's recalibrated world) |
|---|---|---|
{{claims_table}}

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

{{components}}

## Check it yourself

1. **The random seeds.** PREREG-1, sealed on 2026-11-19, named drand quicknet round 34714612 before
   it existed: quicknet emits a round every 3 seconds from its genesis at 2023-08-23T15:09:27Z, so that
   round came out at 2026-12-11T00:00:00Z, and its number could not be picked afterwards.
   {{seed_source_sentence}}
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
3. **The run itself.** {{run_itself}}
   {{attested}}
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

{{deviations}}

## What this does not show

- **A simulated store, not a real one.** The world was fitted to FreshRetailNet-50K, with 300 items,
  batches that spoil, and suppliers with lead times. It is one store, one measured week per
  replicate, and one shock at a time.
- **Not every agent of SYNAPSE, nor its trained models.** Its agents' jobs ran here as simple, exactly
  specified policies under exactly the incumbent's information.
- **The margins were chosen before the run.** C2 asks for at least {{c2_margin}} a store-day in S1,
  about one point of fill rate in money. A smaller gain can be real and still not count.
- **The randomness rests on drand's League of Entropy.** Nobody could know the round in advance unless
  the League's threshold of independent members colluded.
