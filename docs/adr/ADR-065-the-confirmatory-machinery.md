# ADR-065: The confirmatory run's machinery: one workflow, a run checker and its archive, two independent verifiers, and a map written blind

## Status

Accepted (truth program session 7, stages A2 to A7). It runs ADR-064's frozen runner on GitHub's
runners for PREREG-1's confirmatory round, keeps what GitHub deletes, and fixes the words that will
report the result before the result exists. None of it is frozen: the attempt's own path cannot
run before the round (S6-D-20), so it is bounded by checks instead, each shown failing on a plant.

## Context

- ADR-064 froze the runner and its launcher and fixed the attempt's command (freeze C). PREREG-1
  section 5 makes an attempt any execution that reads R_C's signature, and requires each to be
  pushed before its output is opened.
- Five things were missing at session 7's start:
  - **A workflow.** Something had to run the fixed command 100 times and merge, identically in
    rehearsal and in the attempt. Session 6's dry run ran through a temporary workflow on a
    temporary branch.
  - **A guard against a repeat.** The runner's "used" check reads results files only, so a second
    dispatch of the same nonce before its results reach `main` would read the round again.
  - **Evidence that outlives GitHub.** Since 2026-10-01, a public repository's runs, logs and
    artifacts are deleted after at most 90 days, and logs need a signed-in account to read.
  - **Independent verification.** The round's signature was verified only by the runner's own
    py_ecc.
  - **Words written before the result.** Without them, the report of a null or a failure could be
    chosen after the fact.

## Decision

1. **One workflow, three modes** (`.github/workflows/confirm.yml`, #120).
   - It is dispatched by hand only. `rehearse`, `dry-run` and `attempt` share every step and
     differ only in the mode argument.
   - The plan job refuses:
     - a ref other than `main`, or a malformed nonce (whitespace included);
     - an attempt before 2026-12-11T00:05Z, judged by the clock alone;
     - a nonce that another run carried and started parts with. This run's own parts do not count,
       because of the next rule.
   - Every part and the merge first ask whether the run already holds that job's artifact
     (`plan.py held`). If it does, every later step of the job is skipped: the job launches
     nothing, uploads nothing and succeeds (#135). So no re-run can leave the run unable to finish.
     A part or the merge that failed before its upload is re-run with `gh run rerun <id> --failed`.
   - The guard asks two of GitHub's records and launches only if both say the artifact was never
     uploaded (#138):
     - the run's artifact list;
     - in a re-run where the list does not name the artifact, the earlier executions of the job,
       whose upload step's conclusion says whether it uploaded.

     #135's guard asked the artifact list alone, and it failed open. A whole re-run deletes a
     large share of the run's earlier artifacts as it starts (E-TP-25). Measured on run
     47102719313: 45 and then 40 of 100 parts launched again in two whole re-runs. The guard
     refuses, before anything launches, if either record cannot be read, or if a succeeded
     execution has no upload step it recognises. Proven on run 47155482777 (2026-12-07): in a whole
     re-run that deleted 53 of its 102 artifacts, no part launched.
   - **A whole re-run is never issued.** The guard keeps it from reading the round twice, but
     nothing can keep it from deleting about half the run's evidence before it is archived. The
     hour's re-runs go through a helper that issues `--failed` only (E-TP-27), which deletes
     nothing, and a run is archived as soon as it completes.
   - It then runs freeze C's checker and a preflight on a past round. Rehearse needs all three
     relays; the other modes need two of three.
   - 100 part jobs and a merge job follow. Each attests its output before uploading it, so a
     failure before the upload leaves the job re-runnable within the run.
   - Pinning: actions by commit SHA, wheels by hash (`--require-hashes --only-binary :all:`),
     CPython 3.11.18, `ubuntu-26.04`, and one concurrency group.
   - Its invariants are code (`.github/confirm/shape.py`), each shown failing on a plant.
2. **The run checker and the archive** (`scripts/check_run`, #124).
   - It reads a finished run through GitHub's API and checks:
     - its identity, and the workflow at its commit, by the rehearsed digest (required for an
       attempt) and by every invariant; the workflow's helpers and its lock, by their pinned
       sha256 (#135);
     - that freeze C's sums are the Bitcoin-anchored ones;
     - every job attempt, and every job's command and guard as its log shows them. It reads GitHub's
       real listings of a re-run, measured on a cancelled and re-run dry run (#130):
       - a job that never started has no steps and no log;
       - a re-run lists every earlier success again, a copy with a new ID but the same start time;
       - ghost records can stay "queued" in a completed run.

       Each job may upload in one execution at most, and launch in none after it; an execution
       that launched and succeeded must have uploaded, and every execution that succeeded must
       have run its guard (#135). A faithful re-run therefore passes, whole or of failed jobs, and
       a launch after a job's upload fails;
     - every artifact against GitHub's digest, and every part against the results;
     - every attestation, verified offline from its downloaded bundle against one trusted root;
     - that no other run carrying the nonce started a part.
   - It writes the archive committed under `docs/truth/confirm/`: metadata, logs, the workflow,
     parts, results, the verified bundles and their trusted root.
   - No account is named in it as a person.
   - It survives GitHub's transient failures (#137). A single read is tried again after HTTP 5xx or
     429 or a dropped connection, with Full Jitter; a 404 is an answer. Listings are read in pages
     of 32, a page halved after a timeout. On 2026-12-03 three checks of one dry run had each ended
     on a single HTTP 503 or a page past GitHub's ~11 s gateway timeout. The same run then passed
     in full, with 20 HTTP 503s absorbed (E-TP-26).
3. **Two verifiers, independent of the runner and of each other** (`scripts/beacon/`, #121).
   - `@noble/curves` 2.3.0 in JavaScript, the release audited in full scope, which can also run in
     a visitor's browser.
   - Go on drand's own crypto libraries, `kyber` v1.3.3 and `kyber-bls12381` v0.3.5, assembled as
     drand v2.1.8 assembles the scheme (F-62).
   - Each verifies the recorded signature against PREREG-1's sealed key, and re-derives every
     replicate's seed and the bootstrap seed from the committed results, with no relay.
4. **The map, written blind** (`scripts/proof_map`).
   - One command recomputes both worlds from the committed parts through the frozen merge's own
     `analyse_world`. It refuses unless the committed results are exactly the parts' own, and, for
     an attempt, unless the recorded signature verifies against PREREG-1's key.
   - The run's deviations, and the run checker's archived report, come from the map's inputs.
     "None" is said only for a run with no deviation listed that the checker passed in full.
   - The words say only what the tests show. A failed C1 was not shown to stay within the margin,
     and "materially worse" is said only for an interval wholly beyond it. A measured effect is
     said only for an interval wholly outside the margin.
   - It renders, with the standard library only, the map and the proof page's content from words
     committed before the round (`docs/truth/proof/sentences.json`). There is a sentence for every
     outcome of every claim, chosen by the computed verdicts alone.
   - `--check` reproduces every file byte for byte. It is gated on Linux CI and run on the laptop;
     macOS arm64 is probed without gating.
5. **The blind sums.** `docs/truth/proof/SHA256SUMS-BLIND` lists the words, the generator, the
   template, the workflow and its lock, the run checker, the verifiers and the attempt record. It is
   stamped with OpenTimestamps and merged before the round. It is written as exact bytes and kept
   from line-ending conversion (`-text`), because its proof commits to the bytes git stores
   (E-TP-24).

## Consequences

- **The workflow is not frozen, but any change to it shows.** The run checker requires the
  rehearsed workflow's sha256, and reads every job's command from its log. The run is
  deterministic, so anyone can recompute it from its parts.
- **A stranger can check the run without GitHub.** The archive, offline attestation verification,
  the two verifiers and the map's `--check` need no account and no relay.
- **Cost.** Each archived run adds about 13 MB to the repository, most of it the parts.
- **Each change to a pinned helper makes today's checker refuse older runs.** Its rule is the
  helpers' pinned sha256. So each run is archived with the checker as it stood for that run, and
  the README says which.
- **A run's evidence is fragile until it is archived.** A single "Re-run all jobs", the first
  choice in GitHub's re-run menu, deletes about half of a run's artifacts, measured. Nothing in
  the workflow can stop it, because GitHub deletes them before any job of the new attempt runs. So
  the procedure forbids it, the helper cannot issue it, and the archive is taken as soon as the
  run completes. A merge after such a re-run would fail closed on its count of 100.
- **What remains assumed.** The beacon's unpredictability rests on the League of Entropy's
  threshold, which no check of ours can test. Rekor and GitHub's runners are trusted for what they
  attest.

## Alternatives Rejected

- **Freezing the workflow:** its attempt path cannot run before the round (S6-D-20).
- **A shadow attempt on a past round with patched constants:** it would test the patches, not the
  attempt.
- **matplotlib for the figures:** its bytes depend on its version and settings.
- **A map drawn from the results files alone:** it would not be a function of the parts.
- **A GitHub release as the durable store:** it is still GitHub. Git history is the store, and
  Software Heritage holds a copy.
- **drand's v2 Go module as the verifier:** it links a GPL-3.0 dependency (F-62).
- **Rust `drand-verify`:** dormant since 2024.
- **One verifier:** authority (drand's own crypto) and nothing to install (noble in a browser) are
  different needs.
