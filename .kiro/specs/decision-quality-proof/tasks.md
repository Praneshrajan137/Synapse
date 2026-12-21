# Implementation Plan: Decision Quality Proof

> ## SESSION PROTOCOL — READ FIRST
>
> **Work on this spec is batched: at most FORTY leaf tasks per session, in waves of about
> ten, then STOP. The ceiling is expected never to bind — barriers and phase boundaries are what
> stop a session.**
>
> The binding agreement, the batch plan, the two CI checkpoints, the verification sweep and the
> resolved tasks-11→12 circularity all live in
> [`SESSION_PROTOCOL.md`](./SESSION_PROTOCOL.md). The prompt to paste when opening a new session is
> `NEXT_SESSION_PROMPT.md`, kept beside this file on the operator's machine and never committed
> (the operator's rule, 2026-11-19; its earlier versions are in the history).
>
> **No count is written here.** Derive it:
> `python -m scripts.audit.spec_ledger_census --next 40`. That command is the census; every
> document cites it and none transcribes it. It also names every **barrier** the offered batch
> steps over — an open CI-gated checkpoint with offered ids behind it. Answer each one.
>
> **Three marks, because the honesty contract has three states (I-7).**
> `[ ]` open · `[~]` **authored, discharge pending** — the work is on disk and the proof is owed
> by the job named in its `discharge:` line · `[x]` done **and** discharged. A `[~]` is not a
> pass. "Authored and diagnostics-clean, not executed" is a legitimate result; recording it as
> `[x]` is the I-7 violation. An open leaf carrying a `discharge:` line is CI-gated and is not
> offered as authorable work.
>
> **DISK OUTRANKS THIS LEDGER.** Session 1 opened with eight tasks fully implemented on disk and
> still showing `[ ]`. Run `--files` before authoring, verify a task's artifacts do not already
> exist, and read the cited requirement criteria rather than treating file existence as
> completion.

## Overview

This plan covers all five elements. **Phases 0-2** (tasks 1-14) are **E0** (instrument hygiene,
R2/R3/R4), **E1** (gate falsifiability, R1), **E4a** (feed admission,
R8.1/R8.2/R8.16/R8.17), and **E2a / E2b / E2c** (twin decision-relevance, R5). **Phases 3-5**
(tasks 15-25) are **E3** (controlled experiment, R6/R7), **E4** (train, benchmark, publish,
R8.5-R8.15/R8.18/R9) and **E5** (measured uplift, ratchet, external anchor, R7/R10).

**Execution order, and the two edges that must not be reordered.**

```
E0  ->  E1  ->  { E2a , E4a }  ->  E2b  ->  E2c  ->  { E3 , E4 }  ->  E5
```

- **E2a before E2b** is load-bearing. Instrument the twin first, or the null is an
  instrumentation artefact rather than a measurement (R5.35, AD-17's separation clause). All
  six KPI fields are blind to stock availability today, so a regret of zero measured before
  E2a says nothing about the world.
- **E2b before E2c** is load-bearing, and it is deliberate: the `(s, S)`-regret test can
  **falsify Finding 4** and shrink R5's entire scope (R5.3, R5.4). It is sequenced early
  specifically to try to kill this spec's central claim before the project spends its largest
  single block of work on a premise it declined to test.
- **E4a before E2c** follows CF-7: R5.11 calibrates the demand shape from Real_Data_Feed
  statistics, so the licence artifact and the statistics extraction must land before
  structure 1.

**I-0 (local compute budget) is a first-class constraint on this plan.** Nothing here is
runnable on the dev box. Every heavy step names the CI job that owns it:

| Workload | Owning job | Category under I-0 |
|---|---|---|
| Falsification sweep (30 gate subprocesses over a tree copy) | `truth-gates.yml::falsification-sweep` (NEW) | 2/3 — CI Linux only, R1.13, precedent E-S13-05 |
| Fast Python properties | `ci.yml::uplift-verify` fast step (`-m "not slow"`, `HYPOTHESIS_PROFILE=ci`) | 5 |
| Slow Python properties (real SimPy twin) | `ci.yml::uplift-verify` slow step (`HYPOTHESIS_PROFILE=heavy`) | 3 — CI only |
| `digital_twin` non-slow properties | `ci.yml::quality-gates` (`-m "not slow"`, `default` budget) | 5 |
| Console properties | `frontend.yml::quality` | 2 — CI only |
| Twin measurement sweeps, regret comparator, utilisation ladder | `uplift.yml` (R5.32) | 4 — CI only |

**`-m "slow"` is a selector, not a path filter.** Every slow-marked property below names the
job that both *collects its path* and *selects on the marker*. Verified while authoring:
`ci.yml::uplift-verify`'s slow step already runs
`pytest tests/uplift tests/verify orchestrator/tests/consensus digital_twin/tests -m "slow"`,
so the four paths this plan places properties under are collected today. No path widening is
needed — but any property placed outside those four paths would be selected by **no job at
all**, which is the failure mode `ci.yml`'s own comment records.

**Example budgets are inherited, never hardcoded.** Every Python property inherits
`max_examples` from the root `conftest.py` profiles (`dev`=10, `heavy`=100, `ci`/`default`=500,
`nightly`=5000) via `HYPOTHESIS_PROFILE`. Every TypeScript property inherits `numRuns` from
`fc.configureGlobal` in `frontend/src/test/setup.ts` (task 1.2). **No task below may write a
literal `max_examples=` or a per-call `numRuns`** — that is what amplified the original I-0
incident, and CF-13 records that the tree already carries more violations than the steering
file states.

**Properties: ~~38-79~~ ~~38-95~~ 38-98.** *[CORRECTED 2026-09-29 (finding 72): 38-81
are landed, in flight or deferred in place; 82-95 are declared by the session-11 re-cut -- 82-86
renumber the design's former 61-65 and 87-95 are new. Task 15.4 carries the mapping; the phase
split below names 38-79 only.]* *[CORRECTED SESSION 12: 96 is task 13.7's comparator-under-delay
file; 97 and 98 are task 22.1's E5 suite and its supervisor.]* Each gets its own sub-task, tagged
`# Feature: decision-quality-proof, Property {N}: {title}`. Properties 38-59 land in phases 0-2;
properties 60-79 land in phases 3-5. Properties **68** and **69** belong to E4a's subject but are
numbered inside E4's block, so they land in task 19 rather than task 7 — task 7.5 carries unit
tests in the interim, and that is a stated sequencing gap, not an omission.

---

## Tasks

### Phase 0 — E0: instrument hygiene (R2, R3, R4)

- [x] 1. Make the console property surface visible to CI and make its budget inherit a profile
  - Implements **AD-13's inheritance rule** and the design's "Hypothesis budget" reuse row:
    the fast-check analogue of `conftest.py`'s profiles, resolved from the same variable.
  - Sub-tasks 1.2, 1.3 and 1.4 are a **single logical move**: R3.8 requires the
    gate's `>= MIN_NUM_RUNS` clause and its no-`numRuns` clause never to coexist, because the
    two rules are contradictory and a half-move leaves the gate red on the files 1.3 just
    corrected.

  - [x] 1.1 Commit the five declared console property files
    - Files: `frontend/src/surfaces/__tests__/degradation-rendering.property.test.ts`,
      `frontend/spec/effectiveness/__tests__/scorecard-completeness.property.test.ts`,
      `frontend/spec/effectiveness/__tests__/ratchet-sensitivity.property.test.ts`,
      `frontend/spec/effectiveness/__tests__/interruption-precision-responsiveness.property.test.ts`,
      `frontend/spec/effectiveness/__tests__/baseline-measurement.property.test.ts`
    - All five are untracked-but-not-ignored (`git check-ignore` returns nothing for any),
      so CI cannot see them at all. This is the precondition for every other E0 sub-task.
    - _Requirements: 2.1_

  - [x] 1.2 Add the fast-check budget resolver to the vitest setup file
    - **DISCHARGED on PR #84, run for `85ed97a`. `frontend.yml::quality` is GREEN — all ten steps,
      including step 6 Biome lint, step 7 TypeScript strict, and step 8 `Vitest unit + property
      tests`.** That is the job this task's `discharge:` line named, so the mark is earned rather
      than asserted. It took two repair commits to get there, and the `[~]` mark is what kept the
      claim honest in between.
    - **The route to green, because it is the record of what the third ledger state bought.** Session
      1r marked this `[~]` rather than `[x]` because no run or gate had ever judged it. PR #84's
      first run then failed on Biome, naming ONE finding. Session 2p repaired that and claimed the
      job would go green. **It did not** — CI reported `Found 3 errors`, and reading the run
      job-by-job found **four** error-level findings in total, all authored by this branch's own
      commit `5db5eb1`:
      1. `frontend/src/test/setup.ts` — `organizeImports`. Biome 1.9.4 sorts named specifiers by
         ASCII code point with the `type` keyword ignored, so SCREAMING_CASE precedes camelCase.
      2. `frontend/src/test/fc-budget.ts:163` — `lint/complexity/useLiteralKeys`. **This task's own
         module**, and the finding was unrecorded.
      3. `frontend/src/test/fc-budget.ts` — two `format` violations, on an LF file, so real on CI.
      4. `frontend/src/surfaces/operations/SloBurnBoard.tsx:114` — `lint/complexity/noUselessTernary`,
         attributed to `5db5eb1` by `git blame -L 112,116`.
      Plus three more format errors found only by reading the CI log against the local run:
      `DataPathNotice.tsx`, `surfaces/data-paths.ts`, `lib/interruption-precision.ts`.
    - **Two corrections to what was recorded about the CI run.** The finding attributed to PR #77 —
      `noNonNullAssertion` at `primary-surfaces.property.test.ts:33` — is configured `warn`, and
      `biome check` on that file exits **0**. It never failed anything. And "zero error-level
      findings remain" was wrong: it came from over-generalising a single proof that one of 40 local
      format errors was a `core.autocrlf` artifact.
    - **The mechanical proof that replaced the over-generalisation:** `biome format --write ./src`
      reports "Fixed 40 files" while `git diff` shows exactly **3** changed, because git normalises
      line endings under autocrlf. The 37 are line-ending-only; the 3 are the ones CI named.
    - **A trap for whoever lints this tree on Windows.** `biome check ./src` reports ~40
      `needs to be formatted` errors that do not exist on CI, for that same reason. **Do not "fix"
      them** — a `format --write` sweep commits line-ending churn across untouched files and changes
      nothing about the gate. A local Biome run is admissible evidence per file, on LF files, and not
      as a whole-tree exit code.
    - File: `frontend/src/test/setup.ts` (already wired as `setupFiles` in
      `frontend/vitest.config.ts:26`, and contains no fast-check configuration today, so this
      is a net addition rather than a change to an existing knob).
    - Resolve `fc.configureGlobal({ numRuns })` from `HYPOTHESIS_PROFILE` using the same
      profile names `conftest.py` registers. Unset or unknown resolves to `dev` = 10 (R3.2's
      deliberate asymmetry with the Python side's `default` = 500: an unset variable is the
      local case, and the local case must be the cheap one under I-0).
    - Report the effective count into the run record so a silently failed global is
      distinguishable from one that applied (R3.9) — fast-check's own fallback is reportedly
      100, which would look CI-legal while costing a laptop ten times the intended budget.
    - _Requirements: 3.1, 3.2, 3.5, 3.9_

  - [x] 1.3 Remove every per-call `numRuns` from the five declared files
    - Files: the five files named in 1.1.
    - A per-call value overrides `configureGlobal`, so 1.2 changes nothing until this lands.
      Only `degradation-rendering.property.test.ts` was re-verified during requirements
      authoring (10 occurrences, all `{ numRuns: 100 }`); the other four counts are
      unverified, so the sub-task is "remove all occurrences found", not "remove 10".
    - _Requirements: 3.3_

  - [x] 1.4 Invert the inventory gate's TypeScript budget clause and give it a counting rule
    - File: `tests/verify/test_property_inventory_consistency.py`
    - Remove `test_every_typescript_property_test_states_a_run_budget_of_at_least_100`
      (`:624`) and the no-`numRuns`-declared failure at `:637`/`:639`; add a rule that fails on
      **any** `numRuns` option in a declared TypeScript property file, literal or computed,
      mirroring the existing `max_examples` rule for Python (`:599`).
    - Add the executable-only counting rule for `_HARDCODED_MAX_EXAMPLES_RE` (`:233`) so
      docstring and comment occurrences are excluded — the regex currently matches a docstring
      line at `tests/uplift/test_baseline_determinism_conformance.py:22`, so without the rule
      two testers get two totals. Report the count and name each offending file and line; do
      **not** assert a total (CF-13).
    - _Requirements: 3.4, 3.6, 3.7, 3.8_

  - [x] 1.5 Write property test for the fast-check budget resolver
    - **DISCHARGED on PR #84, run for `85ed97a`, by step 8 `Vitest unit + property tests` of a green
      `frontend.yml::quality`.** Discharged by **execution**, which for this file is the only route
      there was — and that is worth stating precisely, because three separate local checks cannot
      reach it:
      - `biome check ./src` **never scans `frontend/spec/`**, so this file is not linted by that
        step at all.
      - `frontend/tsconfig.json`'s `include` names only `frontend/spec/effectiveness/harness.ts`
        and `frontend/spec/effectiveness/e2e-entry.ts`, **not**
        `frontend/spec/effectiveness/__tests__/**`. So the `pnpm typecheck` pass that went green
        for 1.2 did **not** compile this file. The only job that type-checks it is
        `frontend.yml::spec-typecheck`, which is **still red** and remains out of scope for repair
        (R2.15: a prediction is not a dispensation).
      - `frontend/vitest.config.ts`'s `include` **does** cover
        `frontend/spec/effectiveness/__tests__/**`, which is why the vitest step is what discharged
        it — and why I-0's ban on `vitest` meant nothing local could ever have judged this task.
    - **So this task is the clearest case in the spec for why `[~]` exists.** It was authored in
      session 1, could not be verified locally by construction, and sat behind two other steps'
      failures for three CI runs before its own step ever executed. An `[x]` at authoring time
      would have claimed a pass that nothing had produced.
    - `# Feature: decision-quality-proof, Property 42: The fast-check budget is a total function of the profile name`
    - File: `frontend/spec/effectiveness/__tests__/fc-budget-profile.property.test.ts`
    - Budget inherited from `fc.configureGlobal` in `frontend/src/test/setup.ts`. No per-call
      `numRuns` in this file either — the property under test is the global itself, so it reads
      the resolver as a pure function rather than configuring one.
    - Locus: `frontend.yml::quality`.
    - _Requirements: 3.1, 3.2, 3.5, 3.9_

  - [x] 1.6 Write property test for the inventory gate's budget rules
    - `# Feature: decision-quality-proof, Property 43: The inventory gate rejects any in-place budget and counts only executable assignments`
    - File: `tests/verify/test_inventory_budget_rule_property.py`
    - Budget inherited from the root `conftest.py` profile via `HYPOTHESIS_PROFILE`.
    - Locus: `ci.yml::uplift-verify` fast step.
    - _Requirements: 3.4, 3.6, 3.7_

- [x] 2. Turn the console run record into a per-file verdict
  - Implements the design's "Console run record" row: the record already exists as a
    configuration (`vitest.config.ts` `reporters: ["default","json"]` ->
    `artifacts/test-reports/vitest.json`); what is missing is a **reader with an `unavailable`
    state**. A file that matches no include pattern produces no entry at all rather than a
    zero count, which is why R2.8 is stated against the record and not against the config.

  - [x] 2.1 Make both type-check steps propagate, and the spec type-check job report honestly
    - File: `.github/workflows/frontend.yml`
    - `pnpm typecheck` in `quality` (`:48`) and `pnpm typecheck:spec` in `spec-typecheck`
      (`:114`) must carry no `continue-on-error` and no construct that discards exit status.
    - While `spec-typecheck` is red, the declared files under `frontend/spec/` are reported
      **not type-checked** — `tsconfig.spec.json`'s own header predicts red on the first run,
      and a prediction is not a dispensation (R2.15).
    - _Requirements: 2.2, 2.3, 2.4, 2.5, 2.15_

  - [x] 2.2 Add the per-file executed-assertion reader with an `unavailable` state
    - Files: `frontend/spec/check_fe_invariants.py`,
      `infrastructure/quality/fe-invariant-attestation.yaml`
    - For each of the five declared files, read executed, non-skipped assertion counts from
      the machine-readable run record. Absent entry, zero-count entry, `skipped`/`todo`
      status, or an absent/unparseable record each produce a non-passing result — never a
      pass (I-7). A shrunk counterexample names the file, the property title and the minimal
      failing input, and generators are not weakened in response (R2.9, R2.10).
    - Any document referring to a declared file with no CI run record describes it as
      **authored but not executed**; a local `getDiagnostics` probe is inconclusive, not
      evidence (R2.12, R2.13).
    - _Requirements: 2.6, 2.7, 2.8, 2.9, 2.10, 2.12, 2.13, 2.14, 2.16_

  - [x] 2.3 Write property test for the run-record verdict
    - `# Feature: decision-quality-proof, Property 44: The console run record decides five per-file verdicts, and absence is non-passing`
    - File: `tests/verify/test_console_run_record_property.py`
    - Budget inherited from the root `conftest.py` profile.
    - Locus: `ci.yml::uplift-verify` fast step.
    - _Requirements: 2.6, 2.7, 2.8, 2.9, 2.14, 2.16_

- [x] 3. Make the workflow-shape verdict green under every rule, not just one
  - Implements the design's "Workflow shape" row. C64's verdict is the **disjunction of four
    rules** (`workflow_shape_truth.py::_RULES`) plus the AD-12 bundle assertion, so a fix
    under `unlabelled-advisory` that creates a `blocking-unresolved` finding is not a fix.
  - This task is E0's reason for preceding E1: adding a gating job to an already-red shape
    gate makes the new job's own shape unattributable.

  - [x] 3.1 Correct `terminal_discarding_construct`'s continuation-joined reading
    - File: `scripts/audit/workflow_shape_truth.py`
    - `effective_command_lines` joins continuations into one logical line and
      `terminal_discarding_construct` then runs an unanchored `re.search` over it, so a step
      whose final command *does* decide its exit status is misclassified — same class as the
      `strip_js_comments` fix already recorded in that module. `cd-gcp.yml:404`
      (`deploy-to-vm`::"Pull + restart stack", `|| true` at `:428-431` inside one
      continuation-joined logical line) is the instance. Correcting the reading removes the
      finding without touching `cd-gcp.yml`; attaching an advisory marker to a step whose
      final command decides its exit status would be a false label (I-7).
    - _Requirements: 4.12_

  - [x] 3.2 Resolve the six unrecorded non-propagating steps
    - Files: `.github/workflows/security.yml` (`:67` "Secret detection via gitleaks",
      `continue-on-error` at `:71`), `.github/workflows/terraform-validate.yml` (`:78`
      "tflint (optional, won't block)", `continue-on-error` at `:80` — honest prose carrying
      neither marker word), `.github/workflows/sprint6-e2e-oracle.yml` (`:56` "Preflight — VM
      resources", `:151` "Capture evidence artifacts", `:175` "Teardown (preserve volumes)"),
      `.github/workflows/cd-gcp.yml` (`:404`, if 3.1 did not already clear it),
      `infrastructure/quality/blocking-steps.yaml`
    - Each step is either made to propagate, or labelled at the scope that owns the
      construct — step name for a step-scoped construct, **job display name** for a
      job-scoped one, matched case-insensitively against `ADVISORY_MARKERS`
      (`workflow_shape_truth.py:88`, mirrored in `tests/verify/strategies.py:433`). Precedent
      for the job-scoped form: `ci.yml`'s `v4-compliance` (`:378`, `:381`).
    - **A rename and its declaration move in one commit.** `blocking-steps.yaml` declares step
      names by string, and a rename makes those declarations resolve to no step — which the
      same gate fails on as `blocking-unresolved`.
    - _Requirements: 4.1, 4.2, 4.3, 4.10, 4.13_

  - [x] 3.3 Resolve the three recorded-and-still-findings steps and drop the over-stating entry
    - Files: `.github/workflows/ci.yml` (`:210` `quality-gates`::"Contract tests", `|| echo`
      at `:212`; `training-smoke`::"Measure per-package coverage under full ML stack (binds the
      0.0 floors)", `continue-on-error` at `:553` plus `|| true` at `:562`),
      `.github/workflows/frontend.yml` (`:135` `build`::"Size budget", `|| true` at `:136`),
      `infrastructure/quality/blocking-steps.yaml`
    - Remove the stale `frontend.yml:317` `e2e-visual`::"Generate + commit Linux baselines"
      entry: its `|| true` at `:330` is intermediate and the script's last effective line is
      `fi`, a block terminator, so the step already classifies as propagating and the recorded
      entry over-states.
    - The ledger row reads `unlabelled-advisory=10`; static re-derivation yields **9** across
      6 files. The residual tenth is not reproducible by reading. Do not invent it — let the
      first green run of the corrected gate report the true count.
    - _Requirements: 4.1, 4.10, 4.13_

  - [x] 3.4 Write property test for the shape verdict and label scoping
    - `# Feature: decision-quality-proof, Property 45: The shape verdict is the disjunction of every rule, and a label attaches by construct scope`
    - File: `tests/verify/test_workflow_shape_rule_disjunction_property.py`
    - Budget inherited from the root `conftest.py` profile.
    - Locus: `ci.yml::uplift-verify` fast step.
    - _Requirements: 4.1, 4.2, 4.10, 4.12, 4.13_

  - [x] 3.5 Write property test for declared-step rename resolution
    - `# Feature: decision-quality-proof, Property 46: A declared step's rename resolves in the tree that renamed it`
    - File: `tests/verify/test_declared_step_rename_property.py`
    - An `exact`-match entry breaks on punctuation alone, which is the whole reason the rename
      and the declaration must land in one commit.
    - Budget inherited from the root `conftest.py` profile.
    - Locus: `ci.yml::uplift-verify` fast step.
    - _Requirements: 4.3_

- [x] 4. Make the published headline a projection of the execution that enforces it
  - Implements **AD-21**. The defect is narrower than "generate the README": **no code path
    writes `README.md`** today. `ledger_gen`'s document constant is `docs/state/CURRENT.md`,
    and `:324` renders the README headline *into CURRENT.md's own generated region*. The
    transcription step is literally "copy `CURRENT.md:119` into `README.md:24`".
  - `README.md:24` (51/3/0/10/64) and `CURRENT.md:119` (52/3/0/9/64) are **two different
    executions**. A generator projecting the top-level counts would make C56 FAIL by exactly
    the recursion-guard delta. AD-21 also rejects the tempting alternative — deriving nested
    counts from the top-level verdict by applying a known one-check delta — as unsound, not
    merely inelegant: at `--write` time top-level C56 is FAIL, so the compensation would be
    computed from a status the write is about to change.

  - [x] 4.1 Promote the nested suite-counts helper to a public function
    - File: `scripts/audit/doc_truth.py`
    - `_suite_counts` becomes `nested_suite_counts() -> tuple[NestedVerdict | None, str]`
      returning the parsed `--json` payload (`{"summary": ..., "checks": ...}`), bounded by the
      existing `_SUITE_TIMEOUT_S = 900.0` and carrying `env[_NESTED_ENV] = "1"`. One execution
      semantics, one implementation, no second model of the guard.
    - _Requirements: 4.4_

  - [x] 4.2 Add the README generator
    - File: `scripts/audit/readme_gen.py` (new)
    - Renders the README's generated region from `nested_suite_counts()`. Imports
      `GENERATED_BEGIN` / `GENERATED_END` from `scripts/audit/gate_surface.py` and reuses
      `ledger_gen`'s `_standalone_marker_offsets` -> `generated_region_bounds`. `--check` is
      the default and diffs at exit 1; `--write` never creates the document; every byte
      outside the region survives, including prose quoting the markers. Zero, multiple, or
      out-of-order markers produce `LedgerMarkersError` -> `unavailable` -> exit 2 with the
      document left byte-identical.
    - Two mechanically checked constraints: the rendered counts line must match
      `doc_truth._VERIFY_CLAIMS_MENTION` (**import the pattern, do not restate it**) or
      `_readme_headline_line` returns `None` and C56 silently **skips**; and R4.8's
      compensation sentence is rendered **in words**, never with digits, so it cannot out-rank
      the counts line under `_extract_count`. Assert the counts line is the unique richest
      candidate in the document just written.
    - Accept `--counts-json PATH` so one nested execution serves both this step and
      `doc_truth --check` — `truth-gates.yml::truth-gates` carries `timeout-minutes: 25` sized
      for a single registry pass.
    - _Requirements: 4.4, 4.5, 4.8, 4.11_

  - [x] 4.3 Add the README generated region and wire the ordered steps
    - Files: `README.md`, `.github/workflows/truth-gates.yml`,
      `infrastructure/quality/blocking-steps.yaml`
    - Insert one standalone `<!-- generated:begin -->` / `<!-- generated:end -->` pair around
      the headline at `README.md:24`, preserving the disclosure prose at `:26`.
    - The two steps are **ordered and the ordering is load-bearing**: `doc_truth --check`
      produces the payload, `readme_gen --check` consumes it. Record the ordering in
      `blocking-steps.yaml` alongside the step names, in the same commit as the step names.
    - _Requirements: 4.4, 4.5, 4.8, 4.11_

  - [x] 4.4 Add the recursion-guard status test
    - File: `tests/verify/test_recursion_guard_status.py` (new)
    - Asserts that with `SYNAPSE_DOC_TRUTH_NESTED` set, the headline-counts claim reports a
      non-passing `required` status naming the guard as the cause — **without executing the
      Check_Registry suite**. A grep for `SYNAPSE_DOC_TRUTH_NESTED`, "recursion" and "nested"
      across `tests/**/*.py` returns no reference today, so R4.9 is genuinely unmet.
    - _Requirements: 4.9_

  - [x] 4.5 Write property test for the README region projection
    - `# Feature: decision-quality-proof, Property 47: The README region is a projection of the comparing execution`
    - File: `tests/verify/test_readme_region_projection_property.py`
    - Budget inherited from the root `conftest.py` profile.
    - Locus: `ci.yml::uplift-verify` fast step.
    - _Requirements: 4.4, 4.5, 4.8, 4.11_
    - **Attribution conflict, surfaced not resolved:** the design's cross-cutting AD-13
      section states the extractor-resolution clause "is Property 47's second clause", while
      the property index assigns extractor resolution to **Property 48** (R5.2, R5.11, R5.12,
      R6.3) and Property 47 to the README region only. This plan follows the index and lands
      extractor resolution in task 8.3. Raise the discrepancy rather than silently picking a
      side.
  - R4.6 and R4.7 are **already discharged** and are regression pins, not work: every
    `doc_truth` claim carries `required`, and a required claim that cannot be evaluated forces
    the aggregate to `unavailable` with exit 2. The owning obligation is
    `purpose-achievement-audit` R1.4/R1.6. Nothing in E0 re-implements them.

### Phase 1 — E1: gate falsifiability (R1)

- [x] 5. Make the falsification sweep gate a job, with a committed cost budget
  - Implements **AD-22**. The harness already exists (`--sweep`, `--gate`, `--operator`,
    `--timeout`, `--no-baseline`, four-value `Outcome`, `FaultInjectionReport`); what is
    missing is one gating job, a cost budget, and per-operator accountability. A search of
    `.github/workflows/*.yml` and `Makefile` for `gate_fault_injection` or `--sweep` returns
    no match.
  - **The unit of work is an operator, not a check.** 14 declared checks carry 16 operators
    (C44 and C56 declare two each), so every count and every failure message is per-operator —
    per-check reporting cannot identify which of C44's two mutations survived.
  - **AD-22 uses the third option OQ-5 misses.** `truth-gates.yml` carries an unfiltered
    `push: [main, develop, "sprint-*"]` with a comment recording "Deliberately NO paths-ignore
    / paths", **and** an unfiltered `pull_request: [main]`, and its `truth-gates` job is
    already in `required:`. A job there satisfies R1.1 and R1.14 **jointly** with no trade
    (CF-8). `ci.yml`'s `paths-ignore` for `**.md` makes R1.1 literally unsatisfiable there.

  - [x] 5.1 Commit the sweep cost budget as a pinned arithmetic claim
    - File: `infrastructure/quality/gate-mutations.yaml`
    - Add `sweep_budget` with `per_subprocess_timeout_s: 90` (**not** the 900 default),
      `install_budget_s: 420`, `job_timeout_minutes: 60`, and the invariant it must satisfy:
      `(baselines + operators) * per_subprocess_timeout_s + install_budget_s <=
      job_timeout_minutes * 60`, i.e. `30 * 90 + 420 = 3120 <= 3600`.
    - State honestly in the file that lowering 900 to 90 is a reduction from a bound nobody
      measured to a bound nobody measured; a gate that cannot answer inside it reports
      `indeterminate` naming the timeout, which is non-passing and therefore surfaces.
    - _Requirements: 1.11_

  - [x] 5.2 Read the committed budget and refuse baseline suppression
    - File: `scripts/audit/gate_fault_injection.py`
    - Under `--sweep`, read `per_subprocess_timeout_s` from the declaration instead of taking
      `DEFAULT_TIMEOUT_S`. Add `FaultInjectionReport.baseline_suppressed: bool`; a report
      carrying it true has verdict `unavailable` naming baseline suppression as the reason,
      because without a baseline an already-red gate reads as falsified. `--no-baseline`
      remains available for diagnosis.
    - A sweep that cannot start, exceeds the per-gate bound, is signal-terminated, or emits an
      unparseable report records a non-passing result.
    - _Requirements: 1.11, 1.16_

  - [x] 5.3 Register the budget-inequality check
    - Files: `scripts/audit/sweep_budget_truth.py` (new),
      `scripts/audit/verify_claims.py` (`@register`)
    - Asserts the inequality over the declaration's own `declared_gates` and operator count,
      so the budget cannot silently stop fitting when a fifteenth gate declares a mutation.
      This is AD-13 applied to a schedule: the number is committed, read rather than inlined,
      and pinned.
    - _Requirements: 1.11_

  - [x] 5.4 Report per-operator outcomes, derive the counts, and never assert them
    - File: `scripts/audit/gate_fault_injection.py`
    - Per probed operator: check id, operator id, exactly one of `falsified`, `survived`,
      `indeterminate`, `not-applied` (`:364`, pinned as `OUTCOMES` in
      `tests/verify/test_declared_falsification_property.py:112-118`; the report field is
      `falsified_ids` — `killed` is mutmut's word and does not appear here).
    - `survived` or `not-applied` -> exit non-zero naming check **and** operator.
      `indeterminate` -> report which condition caused it: a non-passing unmutated baseline
      **naming that baseline's exit status**, a timeout, or a subprocess that could not start.
      Any non-`falsified` operator excludes its check from the falsified-check count.
    - Report probed count and declared count **in the same unit**; unprobed declarations are
      reported **unproven** (absence of proof is never a pass, I-7); undeclared checks are
      reported undeclared and excluded from PASS-eligibility. The 49 undeclared operators stay
      undeclared — E1 makes the gap visible, it does not close it by invention.
    - _Requirements: 1.3, 1.4, 1.5, 1.6, 1.7, 1.8, 1.9, 1.10, 1.15_

  - [x] 5.5 Make the C72 row project the counts of the run that produced it
    - File: `scripts/audit/verify_claims.py`
    - Replace the fixed `no falsification was probed` detail with the probed count, the
      falsified-check count and the unproven count observed in that same job.
    - _Requirements: 1.12_

  - [x] 5.6 Add the `falsification-sweep` job and its declarations in one commit
    - **A THIRD HALF OF THE COUPLING WAS MISSED, AND SESSION 2p REPAIRED IT.** The two
      declarations below landed; the *generated* record of them did not.
      `scripts/audit/gate_surface.py` projects every job and every step of every workflow into
      `docs/state/GATE_SURFACE.md`, so adding a job makes that document stale and flips
      registered check **C63** to FAIL — and `blocking-steps.yaml` says so in its own prose at
      the point where it declines to add two other entries. The committed document named
      neither this job nor `uplift.yml::twin-regret` (task 10.3), and carried
      `52 job(s), 357 step(s)` and `8 declared-blocking entries` against a tree with 54, 370
      and 10. So C63 was red on PR #84 while `docs/state/CURRENT.md:94` records it **PASS**,
      which drifts `ledger_gen --check` too — up to four registered gates from one missed
      regeneration, and `HANDOFF.md`'s CI decomposition had it hidden inside "Truth Gates
      (enforcement spine), predicted red".
      **Repaired by `python -m scripts.audit.gate_surface --write` (+50/-5 lines);
      `--check` now exits 0.** The generator is pure file reads, which is why this was
      affordable under I-0 — `ledger_gen --write` and `readme_gen --write` are **not**, because
      each executes the whole Check_Registry in-process. They should also be unnecessary here:
      `CURRENT.md` already records C63 as PASS, so restoring PASS restores agreement rather
      than moving a count. **That last sentence is a prediction from reading the committed
      ledger, not a verified fact** — verifying it is the escalation the session close records.
    - Files: `.github/workflows/truth-gates.yml`,
      `infrastructure/quality/blocking-steps.yaml`,
      `infrastructure/quality/required-checks.yaml`,
      `docs/state/GATE_SURFACE.md` (generated; added in session 2p)
    - New job, separate from `truth-gates` (whose 25-minute budget is sized for stdlib gates):
      `runs-on: ubuntu-latest` only (R1.13, precedent E-S13-05 — the sweep copies the tree and
      spawns gate subprocesses, a category-2/3 workload, never the Windows dev box); the same
      dependency closure as `truth-gates` (several checks import an optional dependency inside
      `try/except` and SKIP when absent, and a thinner environment turns a probeable baseline
      into an indeterminate one); `concurrency: {group: falsification-sweep-${{ github.ref }},
      cancel-in-progress: false}` following `uplift.yml`'s recorded reasoning that "an
      abandoned run reports nothing, which is not a pass either"; one step,
      `python -m scripts.audit.gate_fault_injection --sweep --check`, with no
      `continue-on-error` and no discarding construct.
    - **Same-commit declaration coupling (R1.14).** The step goes into `blocking-steps.yaml`
      and the job name goes into `required-checks.yaml` — in `required:` since it reports on
      every pull request targeting `main` — **in the same commit as the job**, because
      `required_checks_truth` resolves declared job names against the workflow tree and either
      half alone is a red gate.
    - Do **not** take the `--shard K/N` route yet: matrix jobs produce dynamic status-check
      names, an aggregator without `if: always()` does not run when a shard fails, and a
      skipped job reports its required status check as satisfied. Take the unsharded job
      first, because its measurement is what tells you whether the trade is needed at all.
    - R7.9 is **not** satisfiable here: `gate-mutations.yaml` records that C60's falsification
      "moves to the generating job", so the `is_proven_uplift` operator is probed by a
      `--gate C60` invocation inside `uplift.yml::uplift-proof` in a later pass. The sweep
      reports C60 as `indeterminate`, naming the non-passing baseline.
    - _Requirements: 1.1, 1.2, 1.13, 1.14_

  - [x] 5.7 Write property test for sweep outcome classification
    - `# Feature: decision-quality-proof, Property 38: Sweep outcome classification is total, four-valued and per-operator`
    - File: `tests/verify/test_sweep_outcome_totality_property.py`
    - Budget inherited from the root `conftest.py` profile.
    - Locus: `ci.yml::uplift-verify` fast step.
    - _Requirements: 1.3, 1.4, 1.5_

  - [x] 5.8 Write property test for derived counts and PASS-eligibility
    - `# Feature: decision-quality-proof, Property 39: The falsified-check count and PASS-eligibility are derived, never asserted`
    - File: `tests/verify/test_sweep_count_derivation_property.py`
    - Budget inherited from the root `conftest.py` profile.
    - Locus: `ci.yml::uplift-verify` fast step.
    - _Requirements: 1.6, 1.7, 1.8, 1.9, 1.10, 1.15_

  - [x] 5.9 Write property test for a sweep that could not observe
    - `# Feature: decision-quality-proof, Property 40: A sweep that could not observe is non-passing`
    - File: `tests/verify/test_sweep_unobservable_property.py`
    - Budget inherited from the root `conftest.py` profile.
    - Locus: `ci.yml::uplift-verify` fast step.
    - _Requirements: 1.11, 1.16_

  - [x] 5.10 Write property test for the C72 row projection
    - `# Feature: decision-quality-proof, Property 41: The C72 row projects the counts of the run that produced it`
    - File: `tests/verify/test_c72_row_projection_property.py`
    - Budget inherited from the root `conftest.py` profile.
    - Locus: `ci.yml::uplift-verify` fast step.
    - _Requirements: 1.12_

- [x] 6. Checkpoint — review the sweep's survivor list
  - discharge: truth-gates.yml::falsification-sweep
  - **2026-10-01 -- C28's survivor is repaired IN THE GATE, and the sweep cannot exit 0 on any
    tree as committed (finding 81).** C28 now FAILs a floor below its MEASURED `ratchets.json`
    bound (`coverage-floor:packages/synapse_common`, 83.5), so `zero-a-floor` should falsify
    from the next sweep -- executed locally against the mutated floor: FAIL naming
    `packages/synapse_common` (measured). **Observed on the sweep at run `36959909056`
    (sha `aa19d9a`): C28/zero-a-floor `falsified`, and C44's two probes and C69's falsify too**
    (indeterminate while those baselines were red). That run's other `indeterminate` probes were
    C56's two (README headline drift, repaired by committing the CI-regenerated README) and the
    four named below.
    `--require-measured-floors` could never have repaired it: C28 does not run that script.
    Separately, the sweep's verdict is `pass` only with zero findings, and four declared checks
    have baselines that cannot PASS inside that job: C72 by construction (no sweep report exists
    while the sweep runs), C60 by the 2026-09-29 decision (it judges only in `uplift.yml`'s
    job), C70 until 22 of 26 ratchets carry a measurement, C71 without an Ollama runner. Their
    probes read `indeterminate`, so the REQUIRED `falsification-sweep` exits 2 on every
    possible tree and PR #84 cannot merge while it is required. **Surfaced, not resolved:** the
    operator chooses between keeping it required and red, re-homing the two structurally
    unobservable operators (C60, C72) to `reporting_tools:` as C67's is, or a repair that makes
    them observable; dropping the job from `required-checks.yaml` would weaken what blocks a
    merge and is not offered.
  - **2026-10-11 -- R1.5a lands with P1 (task 29.7).**
    - `--run-check` exits 2 for SKIP.
    - A SKIP baseline (exit 2 with the runner's `[SKIP] <id>` line) is admitted when the mutated
      run exits 1 carrying the runner's `[FAIL] <id>` or `[PARTIAL] <id>` line and names every
      declared subject. An exit 1 without that line is also an uncaught exception's status, so it
      stays `indeterminate`.
    - Measured outcome: pending P1's sweep, recorded at 29.7.
  - Ensure all tests pass, ask the user if questions arise.
  - **REVIEWED AND ACCEPTED BY THE OPERATOR, session 2q. This closes E1.** The list below was
    measured by the declared discharge job and the review it was waiting on has happened, so the
    mark is earned rather than asserted. The operator's disposition, recorded verbatim rather than
    paraphrased: *"the disclosed survivor is not a finding against the sweep; C28's real repair
    waits on `coverage_per_package.py --require-measured-floors`, which is not this spec's."*
    - **No mutation was weakened, and none may be.** The survivor stands recorded as a survivor.
      The repair belongs to C28's owner and lands when `--require-measured-floors` does; until
      then C28 is a gate proven not to enforce its own floor property, and that fact is now
      readable in this ledger rather than only in a CI log.
    - **What the acceptance rests on, stated so it can be checked:** `UNPROVEN=0` — the clause this
      task's success criterion actually names — and **no undisclosed survivor**. Those two together
      are what make the sweep's own numbers supportable. Had either failed, acceptance would have
      been unavailable regardless of the survivor count.
    - **What it does NOT license.** The sweep is not green and E1's completion criterion never
      asked it to be: "E1 is complete when the sweep's exit status gates a job and every
      non-`falsified` outcome is attributed to a check and an operator — **not** when the sweep is
      green." Both hold. `truth-gates.yml::falsification-sweep` stays red on PR #84 and that red is
      attributed, disclosed and expected.
    - **The 7-not-8 shortfall is the argument the operator acted on separately.** C56's red baseline
      removed C56 from the probeable set, so the drift cost measurement power and not just a tick.
      That is now parent task **26**'s subject: a `workflow_dispatch` CI job regenerates
      `CURRENT.md` and the README headline on a runner and uploads them, because CI runs the
      generators with `--check` and cannot repair what it detects (I-0 escalation step 1).
    - **Still recorded and still unrepaired:** `gate-mutations.yaml`'s survivor shape for C16 at
      line `26` is **misattributed** — nobody declared that mutation, and C16's declared operator
      sets `$.thresholds.break` to `10` and must fire. Ticking this task does not absorb that.
  - **THE LIST, as measured on PR #84, run `33513528766`, sha `77df3ef`.**
    ```
    Checks:    REGISTERED=67 DECLARED=14 FALSIFIED=6 PASS_ELIGIBLE=6 EXCLUDED=53
    Operators: DECLARED=16 PROBED=16 UNPROVEN=0
    ```
    - **Exactly one survivor, and it is the disclosed one.** `C28/zero-a-floor` — "gate exited 0
      under the declared mutation: it does not gate this property". **No undisclosed survivor**, so
      no number reported elsewhere in the repo is invalidated by this run.
    - **Six gates proven to bite:** C16 `lower-stryker-break`, C57 `neutralise-one-actuator`,
      C61 `shrink-the-allowlist-subject`, C65 `rename-a-declared-required-job`,
      C66 `unresolvable-registry-gate-module`, C68 `hollow-out-the-external-feed`.
    - **`UNPROVEN=0`** — every declared operator was probed. That is R1.16's obligation discharged,
      and it is the clause this task's own success criterion names.
    - **Eight indeterminate, every one for the declared reason** (the gate does not pass on its
      unmutated baseline, so its exit 1 under mutation attributes nothing): C44 x2, C56 x2, C60,
      C69, C70, C71, C72.
  - **The prediction below said 8 probeable. The actual is 7, and the missing one is C56 — because
    the README headline drift makes C56's own baseline red.** So session 1's unregenerated README did
    not merely fail a gate: it **removed a gate from the falsification measurement**. That is a
    stronger reason to run `readme_gen --write` than the red tick was, and it is recorded in
    `HANDOFF.md`'s owed list rather than acted on unilaterally.
  - **Expect red, and read the red correctly.** The honest expectation stated before the run:
    at most **8 of 14** declared checks are probeable on this tree (C16, C28, C56, C57, C61,
    C65, C66, C68 have `PASS` baselines; C44 and C69 are `FAIL`; C60, C70, C71, C72 are
    `SKIP`), because `falsifies()` reports `indeterminate` when the gate does not pass on the
    unmutated copy — a check that is already red proves nothing by staying red.
  - **C28's `zero-a-floor` is the disclosed survivor.** `gate-mutations.yaml` records it:
    C28 asserts floors `>= 0` and a `0.0` floor satisfies it until
    `coverage_per_package.py --require-measured-floors` lands. C28's baseline is `PASS`, so it
    **is** probed, and it is expected to report `survived`. That is a defect against C28, not
    against the sweep. Note also that `gate-mutations.yaml`'s recorded survivor shape for C16
    at `26` is **misattributed** — nobody declared that mutation; C16's declared operator sets
    `$.thresholds.break` to `10` and must fire.
  - **A survivor may invalidate a claim made elsewhere in the repo.** Present the survivor
    list to the user before deciding what to fix: a gate proven not to enforce means every
    number that gate reported is unsupported, and some of those numbers are quoted in
    `docs/state/CURRENT.md`, `README.md` and other specs' completed task records. Do not
    weaken a mutation to clear a survivor.
  - E1 is complete when the sweep's exit status gates a job and every non-`falsified` outcome
    is attributed to a check and an operator — **not** when the sweep is green.

### Phase 2 — E4a and E2a (parallel), then E2b, then E2c

- [x] 7. E4a — feed admission: licence, registered check, ingestion record, statistics
  - Implements **CF-7**'s split: R8's first four criteria become E4a and precede E2c, because
    R5.11 requires the demand-intensity shape to be calibrated from Real_Data_Feed statistics
    rather than invented literals. R8.5-R8.15 and R8.18 keep their stated position in E4
    (second pass). Nothing is deferred; R8 is recognised as two independently sequenced
    obligations.
  - `git grep -i "m5\|walmart"` across `*.md`, `*.py`, `*.yaml` returns no dataset reference
    anywhere in the tree: M5 is a **new** dependency and its licence terms are confirmed before
    ingestion, not after.
  - **Path note, stated rather than assumed:** the exact artifact paths below are derived from
    the neighbouring declaration files' naming convention, not read from R8's text (R8 is
    outside this pass's bounded reading). Confirm each against R8.1/R8.2/R8.16/R8.17 at
    implementation time and correct without ceremony if they differ.

  - [x] 7.1 Commit the feed licence artifact
    - File: `infrastructure/data/dataset-licences.yaml` (new) + its schema under
      `infrastructure/data/schemas/`
    - **Conflict B, resolved forward rather than moved later.** This task originally named
      `infrastructure/quality/feed-licence.yaml`, derived from neighbouring convention with an
      explicit note to "correct without ceremony if they differ". They differ: design **E4a.1**
      names `infrastructure/data/dataset-licences.yaml`, and R8.1's six fields (`dataset_id`,
      `licence_id`, `licence_text_uri`, `read_date`, `permitted_use`, `dataset_revision`) were
      confirmed by reading the criterion. Landing at the design's path here makes **task 19.1 a
      verification instead of a migration**. The companion modules land at the design's names
      too: `data_fabric/licence.py::DatasetLicence`, `data_fabric/ingest/m5.py::M5IngestRecord`,
      `scripts/audit/dataset_licence_truth.py`.
    - **The licence terms cannot be confirmed from inside this repo.** They live behind Kaggle
      competition rules requiring acceptance — an operator step. The artifact lands with fields
      **explicitly marked unconfirmed**, and the registered check reports `unavailable` -> SKIP
      until an operator confirms. That is what R8.2 and I-7 prescribe. **Do not invent a
      `licence_id`.**
    - Records the licence terms, the source URL, the retrieved-at timestamp, and the
      redistribution disposition. Every field is explicit; an absent field is **named** rather
      than defaulted, so a missing term cannot read as a permissive one.
    - _Requirements: 8.1, 8.2_

  - [x] 7.2 Register the licence check
    - Files: `scripts/audit/dataset_licence_truth.py` (new),
      `scripts/audit/verify_claims.py` (`@register`)
    - **Path corrected.** This sub-task declared `scripts/audit/feed_licence_truth.py`; the
      module landed as `dataset_licence_truth.py` to match Conflict B's artifact name, and is
      registered as **C74**. The stale name is recorded here rather than quietly swapped,
      because the census reads declared paths and a wrong one reads as an absent artifact.
    - Schema-total over the artifact; any absent or unparseable field yields `unavailable` ->
      SKIP, never PASS (`verify_claims.py::GATE_STATUS`, `"unavailable": "SKIP"`).
    - Locus: `truth-gates.yml::truth-gates`.
    - _Requirements: 8.1, 8.2_

  - [x] 7.3 Add the ingestion record and the first-ingestion reporting rule
    - RETIRED 2026-10-01: M5 declined 2026-09-29; `data_fabric/ingest/m5.py` and
      `__init__.py` removed as dead code (C44, named baseline 0). The record, digest binding
      and refusals no longer exist; this tick records retired work. R8.16/R8.17 unmet by
      decision (design E4a.3).
    - Files: `data_fabric/ingest/m5.py` (new — **design E4a.3's path and single-module
      shape**, not `tasks.md`'s `data_fabric/etl/m5_ingest.py` + `m5_statistics.py` split;
      the statistics are a product of an ingestion and carry the same identity fields, so
      splitting them would put the dataset revision in two files kept in step by hand)
    - **Conflict recorded, not resolved silently:** `tasks.md` also asked for an
      "ingestion-record block" *inside* the licence declaration. Not implemented, and
      deliberately: the declaration is a committed statement of terms, and writing runtime
      ingestion facts back into it would make the artifact that ingestion is checked against
      mutable by ingestion. The binding runs the other way — the record pins the artifact's
      `sha256:` digest.
    - `record_ingestion` **refuses** rather than annotates in three cases (I-6, a hard
      guardrail over a learned policy): the register declares no entry for the dataset; the
      entry is not confirmed (naming every unestablished field, so the message is a work list);
      or the entry's `dataset_revision` disagrees with the revision being ingested.
    - Records what was consumed: row count, file digests, the licence artifact digest in force
      at ingestion time. A first ingestion is reported as such rather than silently folded into
      a steady-state path.
    - **The straddle R8 names, carried here so it is not discovered late:** the Real_Data_Feed
      is a **training-row** source, while the tree's only provenance-bearing external seam
      (`ExternalFeedSource`) reads **Kafka topics** into `WorldState`. These are two unrelated
      ingestion paths and only the world seam carries a provenance field today. This task
      touches the training-row path; do not conflate them.
    - _Requirements: 8.16, 8.17_

  - [x] 7.4 Extract the M5 aggregate statistics structure 1 will calibrate against
    - RETIRED 2026-10-01 with 7.3: `extract_statistics`/`ShapeEstimate` removed. The intra-day
      finding stands as a reading of the feed's schema, no longer a function's output; R5.11
      was re-cut to DECLARED (ADR-055 D2.8).
    - File: `data_fabric/ingest/m5.py` (merged per design E4a.3 — see 7.3)
    - **FINDING, and it constrains task 12.1: the intra-day intensity shape is NOT derivable
      from M5.** M5's observation columns are **daily** totals per series, and an hour-of-day
      shape cannot be recovered from daily aggregates by any amount of arithmetic. R5.11 asks
      for a shape "calibrated from statistics derived from the Real_Data_Feed rather than from
      invented literals", so emitting a plausible intra-day curve — a lunch peak and an
      evening peak — would be exactly the invention R5.11 forbids while *appearing* to satisfy
      it. `extract_statistics` therefore reports that shape `unavailable` naming the
      granularity gap, and `ShapeEstimate` structurally forbids an `unavailable` shape from
      carrying values so no downstream reader can pick numbers out of it.
    - **Task 12.1 must not assume this input exists.** Whatever calibrates the intra-day shape
      has to come from elsewhere, and that decision belongs to 12.1 with this evidence in hand.
      This is also the sharpest single piece of evidence for R8.12's documented domain gap
      between daily grocery demand and 10-minute quick-commerce demand.
    - Derivable and derived: the **day-of-week** shape, and the **promotion-uplift** shape
      (through a declared price proxy, labelled as one).
    - Runs in `ci.yml::training-smoke`, never locally: a bulk streaming read over ~42,000
      hierarchical daily series is a category-3/4 workload under I-0. Written import-safe and
      fixture-testable — nothing runs at import, every path is a parameter, every reader
      streams (no pandas, no full-file materialisation).
    - Every failure names its subject and yields `unavailable`: a missing column, a
      non-numeric observation cell, a short row, a degenerate normaliser. **None returns a
      shape with zeros in it** — a zero-filled shape is a measurement claim, and defaulting an
      unreadable cell to zero would silently flatten the very shape being measured (I-7).
    - Derives the intra-day intensity shape, the day-of-week shape and the promotion uplift
      shape as **aggregate statistics**, written to the R5.12 policy file by task 12.1. The
      extraction runs in CI (`ci.yml::training-smoke`), not on the dev box: it is a bulk file
      read over roughly 42,000 hierarchical daily series.
    - This is the artefact that makes R5.11's "calibrated rather than invented" checkable.
    - _Requirements: 8.16, 8.17_

  - [x] 7.5 Write unit tests for licence schema totality and the ingestion record
    - PARTLY RETIRED 2026-10-01: the ingestion and shape tests went with the module; the
      licence tests remain (R8.1, R8.2).
    - File: `tests/verify/test_feed_licence_admission.py` (new)
    - Cover: every absent field named; an unparseable artifact yields `unavailable`; the
      ingestion record's digest binding.
    - Locus: `ci.yml::uplift-verify` fast step.
    - **No property sub-task here by design.** E4a's properties are **68** (licence schema
      totality) and **69** (provenanced ingestion, slow) — both numbered inside E4's block and
      appended by the second pass. This pass lands 38-59 only, so E4a carries unit tests now
      and its properties later. Recording that as a deliberate gap rather than an omission.
    - _Requirements: 8.1, 8.2, 8.16, 8.17_

- [x] 8. E2a — record the decision and commit the thresholds before touching the engine
  - **ADR-055 is committed before any change to `digital_twin/simulation/engine.py` made under
    R5** (R5.7). This is not ceremony: R5.5 and R5.6 require the record to state the
    inventory-theory argument, the five structures, the agent decision each structure unlocks,
    and the falsifiable claim that a base-stock `(s, S)` policy becomes measurably sub-optimal
    — so the phase is falsifiable rather than aesthetic. ADR-054 is the highest committed ADR,
    so 055 is the next free identifier.

  - [x] 8.1 Author and commit ADR-055
    - File: `docs/adr/ADR-055-twin-decision-relevance.md` (new)
    - States: the inventory-theory argument (stationary Poisson demand + independent identical
      items + i.i.d. lead times uncorrelated with demand + no capacity coupling => base-stock
      `(s, S)` is provably near-optimal, and `Par_Level_Reorder` **is** that policy); the five
      structures and the agent decision each unlocks; the falsifiable post-phase claim (R5.6).
    - Declares the **scalar regret objective** (R5.33): its KPI terms, each term's sign, the
      aggregation over replicates, and the weights — committed at declaration time, before the
      R5.1 run. `uplift/metric_contract.yaml` declares per-KPI hypothesis tests and
      `MetricContract.classify` returns a three-valued `Outcome`, **not a cost**, so regret has
      no units, no sign convention and no aggregation rule until this lands.
    - Records, **per KPI named in the objective**, whether that KPI is observably sensitive to
      the inventory policy on the unmodified twin (R5.34). Today the honest answer for all six
      is *no* — that is the finding E2a exists to fix, and recording it is what makes R5.35
      enforceable.
    - Records `spoilage_rate`'s change of meaning under R5.25/R5.26 rather than absorbing it:
      `orders_spoiled` increments **per SKU per tick**, so the ratio is a tick count and not a
      spoiled-units fraction.
    - Also names the reference policy set R5.28's Pareto comparison is taken against — without
      it R5.28 is unsatisfiable, since the Pareto frontier of a finite non-empty set is
      non-empty by construction.
    - _Requirements: 5.5, 5.6, 5.7, 5.33, 5.34_

  - [x] 8.2 Create the twin policy file, pin it, and add its ratchet entry
    - **Landed:** `digital_twin/simulation/policy.yaml` (new, design E2c.2's path — Conflict A
      above), four pins in `doc-number-pins.yaml`, two ratchet entries in `ratchets.json`.
    - **Four pins, verified by execution not assumption:** `regret-weight-shortage` (8.0),
      `regret-weight-holding` (1.0), `negative-control-seed-sets` (20),
      `negative-control-rate-tolerance` (0.20). C75 reports 13/13 pins resolving on both
      sides, and `resolve_pin` confirms all four *agree* (`8.0 == 8.0`, `1.0 == 1.0`,
      `20 == 20`, `0.20 == 0.20`). Only values ADR-055 **actually states** were pinned — a pin
      whose document side can never resolve is the dead-extractor shape C75 exists to catch.
    - **Only TWO ratchet entries, and the omission is a decision.** A ratchet asserts a
      monotonic better-direction. `negative-control-seed-sets` has one (`up` — more seed sets
      is strictly more power, so 20 is a floor) and `negative-control-rate-tolerance` has one
      (`down` — a false-positive ceiling may only tighten). The two regret **weights do not**:
      8.0 is not "safer" than 9.0, it is the newsvendor critical ratio the repo already
      commits. Inventing a `direction` for them would be the fabrication `ratchets.json`'s own
      header forbids ("Nothing here was invented"). Recorded in a
      `$note_on_absent_siblings` key so the absence reads as a decision, not an oversight;
      they are guarded by their pins and by C75.
    - Both new ratchets read as `status: unmeasured` / `outcome: skip` — correct, because they
      are **pre-registered design parameters, not observations**. Only a run that measured
      something may write `measured_at` (I-7, CF-3).
    - _Requirements: 5.2, 5.12, 5.36_
    - Files: `digital_twin/simulation/policy.yaml` (new),
      `infrastructure/quality/doc-number-pins.yaml`,
      `infrastructure/quality/ratchets.json`
    - **Conflict A, surfaced then decided — do not re-litigate.** This task originally named
      `infrastructure/quality/twin-decision-relevance.yaml`; design **E2c.2** names
      `digital_twin/simulation/policy.yaml`. **No task in this plan reconciled it** (19.1 covers
      only the licence artifact), and six requirements read from this file (R5.12, R5.18, R5.19,
      R5.27, R5.28, R5.36), so a silent pick would have stranded them. Decision: the design's
      path. `design.md` is the architecture authority and `tasks.md` derives from it, and the
      design's own reasoning — "the single committed policy file ... so no literal lands in
      `engine.py`" — argues for co-location with the engine that reads it. The pin table can
      point anywhere, so nothing is lost by leaving `infrastructure/quality/` for gate
      declarations.
    - Every threshold this phase introduces goes into the policy file, read rather than
      inlined, and pinned by AD-3's pin table (AD-13). The values this pass adds: the
      comparator restock threshold (R5.36) now; the `(s, S)` materiality margin (R5.2) after
      task 10.4 measures it; the utilisation ladder and near-saturation band (R5.18, R5.19),
      the substitution fraction (R5.27) and the objective weights (R5.33) as E2c lands them.
    - Each threshold gets a `ratchets.json` entry. **Several are deliberately committed after a
      first measuring run writes a report** — R5.2 says so in its own text, and R5.19 inherits
      the pattern. Committed-after-measurement is not committed-late; what is forbidden is
      judging a run against a threshold committed after that run.
    - _Requirements: 5.2, 5.12, 5.36_

  - [x] 8.3 Make pin extractors resolve, and verify each by running it
    - Files: `scripts/audit/doc_truth.py`,
      `scripts/audit/pin_extractor_truth.py` (new),
      `scripts/audit/verify_claims.py` (**registered as C75**),
      `infrastructure/quality/doc-number-pins.yaml` (retired a resolved drift entry)
    - **Narrower than the task assumed, and the narrowing is recorded.** `compare: string`
      and `compare: numeric` already raised on an empty extraction (`_single_source_value`
      refuses a non-singleton set), so those two were never vulnerable. The live hole was
      `compare: count` with a documented **zero**: an empty extraction produced `len == 0`,
      matched the claim, and returned `ok` — comparing nothing to nothing. That one case now
      raises, because it cannot distinguish "the source genuinely declares none" from "the
      extractor no longer resolves". Everywhere else an empty extraction remains the honest
      count `0` that FAILs a non-zero claim; that documented contract is unchanged.
    - **The real gap was reachability, not comparison.** `doc_truth` only reaches a source
      extractor once the DOCUMENT anchor has resolved, so a dead `yaml_path:` sitting behind a
      reworded sentence is never exercised at all. `pin_extractor_truth` probes both sides
      **independently and unconditionally** — that is Property 48's load-bearing clause.
    - **DISCOVERED, pre-existing, and fixed:** the `drift:` block recorded `stryker-break` as
      live drift (`document_value: 26` vs `source_value: 50`) while its own recorded
      remediation was already complete — the pin resolves `ok` and `ratchet_truth` reports
      `guard_value: 50.0, agrees_with_shipped: true`. Two tests
      (`test_every_recorded_drift_entry_is_still_mechanically_real`,
      `test_the_recorded_stryker_drift_matches_the_shipped_configuration`) were **already
      failing** before this task. Retired the entry to a note per the block's own documented
      convention that `drift:` records only live drift (`cov-fail-under` precedent). A record
      claiming a hole that has been closed is the stale-claim class this spec exists to
      eliminate; the repair is the subject, never the test (R2.10).
    - _Requirements: 5.2, 5.11, 5.12_
    - **AD-13's one-word addition: extractors are verified by running them.** A pin is a triple
      (document anchor, mechanical source, extractor). The predecessor's Property 5 asserts the
      extracted values agree and that extraction is idempotent — it does **not** assert the
      extractor *resolves*. A `yaml_path:` naming a missing key, or a `json_path:` into a
      restructured file, yields `None` on both sides, and `None == None`: two absent values
      agree and a pin that compares nothing reports green.
    - Three obligations: `doc_truth`'s pin evaluation reports `unavailable` (never `ok`) when
      **either** side's extractor resolves to nothing, naming which side and which extractor; a
      registered check **runs every declared extractor against its declared source at gate
      time** and fails on any that resolves to nothing; a pin whose document side sits inside a
      generated region is `kind: generated` and skipped, because comparing a generated
      projection against its own source compares a mechanism to itself (the defect AD-21
      rejects).
    - Not marked optional: this is where the "every new threshold gets a `ratchets.json` entry
      whose extractor is verified by running it" obligation actually lands. Skipping it means
      every threshold this phase commits is pinned by a comparison that may compare nothing.
    - _Requirements: 5.2, 5.11, 5.12_

  - [x] 8.4 Write property test for pin extractor resolution
    - `# Feature: decision-quality-proof, Property 48: Every declared pin's extractor resolves on both sides`
    - File: `tests/verify/test_pin_extractor_resolution_property.py`
    - Budget inherited from the root `conftest.py` profile.
    - Locus: `ci.yml::uplift-verify` fast step.
    - _Requirements: 5.2, 5.11, 5.12_

- [x] 9. E2a — instrument the twin so a KPI can see an inventory decision at all
  - Implements **AD-17** (a stockout costs something; the KPI change is separated from the
    physics change) and **AD-18** (foresight is a recorded trace; the comparator disables the
    twin's own `(s, S)`; named RNG substreams).
  - **The separation that makes E2b honest, and how it is checked.** These changes alter what
    the world *records*, not what it *does*: no timeout changes, no draw is added or removed on
    the delivered path, and the RNG consumption order on that path is unchanged because the SKU
    draw already happens at that point in `_delivery`. So "the unmodified twin" in R5.1 means
    "the twin with E2a's instrumentation and none of E2c's structures", and that claim is made
    **mechanically checkable** by Property 49's second clause rather than asserted.
  - Sub-tasks 9.1-9.5 all edit `digital_twin/simulation/engine.py` and are deliberately
    sequenced one per wave rather than batched — they are separable by design (AD-17 calls them
    "deliberately minimal and deliberately separable") and a single combined commit would make
    the substream churn indistinguishable from the metric change.

  - [x] 9.1 Make `_delivery` stock-conditional and add `unmet_demand_events`
    - **MEASURED, not asserted:** `fill_rate` falls **0.8556 -> 0.3592** (`stockout_rate`
      0.1444 -> 0.6408) at seed 42 over 24h with the endogenous restock disabled. Before this
      it could not fall at all. `avg_on_hand_units` responds too (1016.0 -> 202.1).
    - `demand_events` is a SEPARATE counter from `orders_created`: an order created near the
      end of a run may never reach fulfilment, and dividing unmet demand by arrivals would
      understate the rate by counting orders that were never tried.
    - Both time totals now accumulate **only on a fulfilled delivery**. Accumulating an
      unfilled order's pick/pack effort into the numerator while excluding it from the
      denominator would inflate `avg_delivery_time_min` exactly when service degraded.
    - File: `digital_twin/simulation/engine.py`
    - Draw the SKU **first**; if its level is zero, increment a new
      `SimulationMetrics.unmet_demand_events` and return **without** touching
      `orders_delivered` or `total_delivery_time_min`. Today both increment unconditionally
      before `self._inventory[sku] = max(0.0, ... - 1.0)`, so a stockout costs nothing
      measurable and all six KPI fields are blind to stock availability.
    - This resolves the documented-versus-implemented contradiction in favour of
      `uplift/kpi.py`'s docstring and in favour of `digital_twin/world/runtime.py:18-21`'s
      claim that with auto-restock disabled "stock genuinely runs out and `fill_rate` falls" —
      which is false today.
    - The refused alternative, named so it is not revisited: leaving `_delivery` unconditional
      and deriving stockouts harness-side is the **current** state, and the current state is a
      KPI vector that cannot see its subject.
    - _Requirements: 5.38_

  - [x] 9.2 Make demand events name the SKU they demand
    - File: `digital_twin/simulation/engine.py`
    - `_delivery` currently picks the depleting SKU by
      `self._rng.choice(list(self._inventory.keys()))` **after** delivery, so demand never
      names a SKU and there is no per-SKU demand path to forecast or price. Move the naming to
      demand generation.
    - _Requirements: 5.39_

  - [x] 9.3 Add the time-weighted on-hand inventory measure
    - Integrated **lazily** at every mutation and every advance boundary rather than by a
      sampling process, deliberately: a new SimPy process would add events to the queue and
      could reorder same-timestamp callbacks -- the incidental perturbation 9.4 exists to
      eliminate. Accrued BEFORE each mutation, so the level integrated is the level that
      actually held over the interval.
    - File: `digital_twin/simulation/engine.py`
    - `SimulationMetrics.inventory_minutes: float` accumulates `sum(levels) * dt` on each
      `advance` boundary and each mutation, exposed as
      `avg_on_hand_units = inventory_minutes / max(1.0, sim_time_min)`. Pure accounting.
    - This is the holding term in R5.33's objective and the KPI R5.28's third
      single-objective policy minimises; `SimulationMetrics` carries six counters and no
      inventory-time term today, so the classic `(s, S)` cost objective is not derivable
      without it.
    - _Requirements: 5.40_

  - [x] 9.4 Replace the single RNG with named substreams
    - Six streams via `SeedSequence(seed).spawn(6)`; `SUBSTREAM_NAMES` order is fixed and
      documented as un-reorderable, because `spawn` derives each child from the parent entropy
      plus its INDEX -- inserting a name mid-list silently re-seeds every stream after it.
    - **Evidence of independence:** `demand_events` is identical (2784, and 799 in the 8h
      cold-start check) across policies that produce wildly different fulfilment, and the
      recorded trace length is identical (2855). The demand path is provably unaffected by
      what any arm does.
    - File: `digital_twin/simulation/engine.py`
    - `np.random.SeedSequence(seed).spawn(n)`, one substream per process: `demand`,
      `pick_pack`, `travel`, `restock`, `spoilage`, `sku_choice`. The engine has exactly one
      `self._rng = np.random.default_rng(seed)` today, consumed by `_order_arrival`,
      `_pick_pack_dispatch`, `_delivery` (three draws), `_restock` and the SKU `choice`, so the
      realised demand path is a function of the **global draw order across all five
      processes**.
    - This is the change that makes E2c *possible*: without it, adding a queue in structure 2
      perturbs the demand stream and every seeded expectation in the PRESERVE list breaks for
      a reason unrelated to the structure being added. With it,
      `tests/uplift/test_seeded_demand_identity_property.py::test_arms_receive_identical_seeded_demand`
      becomes **stronger** — the demand substream is provably independent of any arm's actions.
    - **Stated cost:** substreams change every realised number on the seeded path. This is the
      single largest expected-value churn in the design.
    - _Requirements: 5.30, 5.37_

  - [x] 9.5 Record the demand path as a replayable trace
    - `DemandTrace` / `DemandEvent` in `engine.py`, recorded AT GENERATION TIME (before any
      fulfilment outcome is known) so an event that is generated but never fulfilled is still
      demand. A trace built from fulfilments would silently omit exactly the stockouts the
      experiment is about. Injected orders record on the same terms as endogenous arrivals.
    - Files: `digital_twin/simulation/engine.py`, `digital_twin/world/runtime.py`
    - `DemandTrace` accumulates `(t_min, sku, units)` events **as they are generated** and is
      emitted per scenario. A perfect-foresight policy is constructed *from a completed trace*,
      not by re-deriving the generator.
    - Do **not** use `start(external_demand=True)` + `inject_orders(n)` as the foresight seam:
      it takes a bare count and **replaces** the demand process, so a run using it is not the
      unmodified twin.
    - _Requirements: 5.37_

  - [x] 9.6 Move the stockout numerator into the twin and disable the comparator's endogenous restock
    - Files: `uplift/harness.py`, **`digital_twin/simulation/policy.py` (new reader)**
    - Deleted the per-step `sum(1 for level in sim.inventory.values() if level <= 0.0)`; the
      twin now counts unmet demand per demand event. `stockout_count` in the per-step
      `Observation` reads `metrics.unmet_demand_events` so the observation is arm-symmetric.
    - `_build_twin` calls `sim.set_policy(restock_threshold=comparator_restock_threshold())`,
      **read** from the policy file (AD-13). Verified `0.0`, which disables the endogenous
      `(s, S)` rather than lowering it. The reader **refuses to default a missing key** and
      raises `PolicyUnavailableError` naming it -- a default would substitute an unreviewed
      number for a committed one.
    - **BUG EXPOSED AND FIXED, and it is the reason this task matters.**
      `_apply_cold_start` used `sim._inventory.clear()`, deleting the catalogue. Once a
      stockout costs something, that became wrong: with no SKUs to draw, NO demand event is
      recorded, so `demand_events == 0` and **both** `fill_rate` and `stockout_rate` report
      `0.0` for a city where every single order fails. Now the levels are zeroed and the keys
      kept, and cold start correctly measures **`stockout_rate = 1.0000`, `fill_rate =
      0.0000`** over 799 demand events. An empty *catalogue* remains distinct from empty
      *stock* -- nothing is demanded of a catalogue that does not exist (`WorldRuntime`'s
      non-seeded path). This defect was invisible before 9.1 because a stockout cost nothing
      either way.
    - _Requirements: 5.36, 5.38_
    - Files: `uplift/harness.py`, `uplift/kpi.py`
    - Delete `uplift/harness.py`'s per-step
      `sum(1 for level in sim.inventory.values() if level <= 0.0)` — a per-step count of SKUs
      at zero whose numerator scales with `n_steps * |SKU|` before `_clamp_fraction` saturates
      it — and populate `AppliedDecisions.unmet_demand_events` from
      `SimulationMetrics.unmet_demand_events`. `stockout_rate` then measures unmet demand
      events over demand events, which is what `uplift/kpi.py:85-86` already documents.
    - In `_build_twin`, one line after `sim.start()`:
      `sim.set_policy(restock_threshold=_comparator_restock_threshold())`, read from the task
      8.2 policy file, and write the resolved value into `UpliftProvenance`. `start()` leaves
      `_restock_threshold` at its constructor default `50.0`, so through the harness a compared
      `(s, S)` policy is measured **stacked on top of the twin's own `(s, S)`**, biasing regret
      toward zero independently of whether the world is easy. `set_policy` clamps with
      `max(0.0, ...)`, so `0.0` is reachable and `if level < safety_stock` is then false for
      every clamped level. **A run whose recorded threshold differs from the committed one is
      inadmissible.**
    - _Requirements: 5.36, 5.38_

  - [x] 9.7 Update every committed expectation these changes move, stating each new expectation
    - **Outcome: almost nothing moved, and that is itself the finding.** All **33**
      `digital_twin/tests` pass unchanged, as do the three PRESERVE-list tests
      (`test_seed_reproducibility_property`, `test_seeded_demand_identity_property`,
      `test_nonsynthetic_ingestion_replay_property`). The named casualties
      (`test_run_produces_valid_metrics`, `test_perceive_after_start_is_full_stock`,
      `test_demand_depletes_inventory_and_auto_restock_is_disabled`, `test_longer_run_more_orders`,
      `TestMonteCarlo::test_shock_params_affect_output`) all survive because their assertions are
      genuinely comparative or structural — the ledger said to "read them before assuming", and
      reading them was correct.
    - **The one expectation that DID move was not in the predicted list:** `_apply_cold_start`.
      See 9.6 — it deleted the catalogue, which silently zeroed both `fill_rate` and
      `stockout_rate` for a scenario in which every order fails. Repaired, with its new expected
      values stated: `stockout_rate = 1.0000`, `fill_rate = 0.0000` over 799 demand events.
    - **`digital_twin/tests/test_env_response.py` CANNOT be verified on this machine**, and the
      reason is not I-0: it carries `pytest.importorskip("gymnasium")` at module level (line 17)
      and gymnasium is not installed here, so it collects **0 items / 1 skipped**. It runs in CI
      where the ML stack is present. `test_good_action_beats_bad_over_seeds` asserts
      `mean(fast) > mean(slow)`, which is comparative and should survive — but there is a **real
      new interaction to watch**: faster dispatch now consumes stock sooner, which can raise
      stockouts, so the reward ordering is no longer guaranteed by dispatch latency alone.
      **Authored unchanged, not executed.**
    - `test_run_deterministic_with_seed` passes, as predicted: substreams preserve
      same-seed reproducibility.
    - _Requirements: 5.30, 5.31_
    - Files: `digital_twin/tests/test_simulation.py`, `digital_twin/tests/test_env_response.py`,
      `digital_twin/tests/test_world_runtime.py`
    - `fill_rate` falls on the unmodified twin the moment 9.1 lands, so every expectation
      reading `orders_delivered` or `fill_rate` moves. Named casualties:
      `test_world_runtime.py::test_demand_depletes_inventory_and_auto_restock_is_disabled`
      (this **repairs** its intent), `test_env_response.py::test_good_action_beats_bad_over_seeds`,
      `test_simulation.py::TestSimPyEngine::test_run_produces_valid_metrics`, and
      `test_world_runtime.py::test_perceive_after_start_is_full_stock` (depends on the
      `{f"sku_{i}": 100.0 for i in range(10)}` literal).
    - `test_run_deterministic_with_seed` should still pass — it asserts two runs at one seed
      agree, which substreams preserve. `test_longer_run_more_orders` and
      `TestMonteCarlo::test_shock_params_affect_output` survive only if their assertions are
      genuinely comparative, which static reading suggests but **did not confirm** (the
      assertion bodies were not read). Read them before assuming.
    - Also keep green: `tests/uplift/test_seed_reproducibility_property.py`,
      `tests/uplift/test_seeded_demand_identity_property.py`,
      `tests/verify/test_nonsynthetic_ingestion_replay_property.py`.
    - Each updated expectation states its **new** value and why it moved. Do not weaken an
      assertion to absorb a change (R5.31).
    - _Requirements: 5.30, 5.31_

  - [x] 9.8 Write property test for the stockout cost and the instrumentation-only claim
    - **8 tests, all passing.** `@pytest.mark.slow`, locus `ci.yml::uplift-verify` slow step.
    - **Clause 2 is stated in an equivalent invariant form, and the substitution is recorded.**
      The task text frames it as "equals the sequence produced by the pre-change engine". That
      comparison is not constructible — the pre-change engine no longer exists, and
      reconstructing it in a test would mean maintaining a second copy of the physics whose
      fidelity nobody checks, a worse foundation than the claim it supports. Instead: *the demand
      path is invariant to fulfilment* — for one seed under two policies with divergent outcomes,
      `orders_created` is identical, the `DemandTrace` is identical event-for-event, and
      `demand_events == orders_delivered + unmet_demand_events` **exactly** (the accounting form
      of "differs only on zero-stock events"). Non-vacuity is asserted separately.
    - **A first draft of this file failed, and the failure was informative.** It asserted
      strictly lower fill rate at an 8h horizon; falsifying example `seed=62, hours=8.0` showed
      only 889 demand events against 1000 opening units, so nothing ran out and both arms tied at
      1.0. The precondition was wrong, not the subject: split into a universal *never improves*
      claim and a strict claim at a horizon that provably exhausts the shelf (R2.10 — fix the
      assertion, not the subject).
    - `# Feature: decision-quality-proof, Property 49: A stockout costs something, and the instrumentation changed only what is recorded`
    - File: `digital_twin/tests/test_stockout_instrumentation_property.py`
    - **Second clause is the load-bearing check of AD-17:** for any seed, the sequence of
      `(sim_time_min, inventory, orders_created)` triples produced by the instrumented engine
      equals the sequence produced by the pre-change engine on the same seed, with
      `orders_delivered` differing **only** on events whose drawn SKU was at zero.
    - `@pytest.mark.slow`. Selected by **`ci.yml::uplift-verify`'s slow step**, whose path list
      already collects `digital_twin/tests` and whose selector is `-m "slow"` at
      `HYPOTHESIS_PROFILE=heavy`. A slow-marked test placed outside those four paths is
      selected by no job at all.
    - Budget inherited from the profile; no `max_examples` literal.
    - _Requirements: 5.38, 5.39_

  - [x] 9.9 Write property test for the on-hand integral
    - **6 tests, all passing in 4.6s.** Correctly **NOT** slow-marked; locus
      `ci.yml::quality-gates`, verified as the job that collects `digital_twin` without the marker.
    - Cheapness is by construction, not luck: every case uses `start(external_demand=True)` with
      **no injected orders**, so the demand process is off and inventory is constant. The integral
      then has a closed form (`sum(levels) * elapsed`), which makes the assertions **exact
      equalities** rather than tolerances. A slow-marked test placed here would be excluded by
      `quality-gates`' own `-m "not slow"` filter, so the marker decision is not cosmetic.
    - Includes the accrue-before-mutate clause: stock added midway accrues only over the
      remaining horizon. Accruing after the mutation would attribute the new higher level to the
      interval the old level actually held, overstating holding cost.
    - `# Feature: decision-quality-proof, Property 50: The time-weighted on-hand measure is a correct integral`
    - File: `digital_twin/tests/test_on_hand_integral_property.py`
    - **Not** slow-marked. Locus: `ci.yml::quality-gates` (`-m "not slow"` over
      `packages/tests agents orchestrator digital_twin api`, `default` budget) — verified as
      the job that collects `digital_twin` without the marker.
    - Budget inherited from the profile.
    - _Requirements: 5.40_

  - [x] 9.10 Write property test for demand-path replay
    - 6 tests passing. `@pytest.mark.slow`, `ci.yml::uplift-verify` slow step. Covers same-seed
      replay, generation-order and horizon bounds, one-event-per-created-order accounting, the
      per-SKU decomposition `demand_prophet` will forecast, trace reset on `start()`, and that an
      injected order records on the same terms as an endogenous arrival.
    - `# Feature: decision-quality-proof, Property 51: The demand path replays exactly`
    - File: `digital_twin/tests/test_demand_trace_replay_property.py`
    - `@pytest.mark.slow`; selected by `ci.yml::uplift-verify`'s slow step
      (`-m "slow"`, `HYPOTHESIS_PROFILE=heavy`, `digital_twin/tests` already collected).
    - Budget inherited from the profile.
    - _Requirements: 5.37_

  - [x] 9.11 Write property test for substream independence
    - 7 tests passing. `@pytest.mark.slow`. **`SUBSTREAM_NAMES`' order is asserted, not merely
      documented** — `SeedSequence.spawn` derives children by INDEX, so inserting a name
      mid-list silently re-seeds every stream after it, changing every realised number on the
      seeded path without touching a line of physics. A comment cannot fail; this does.
    - The behavioural clause is the one the comparator depends on: two runs at one seed under
      policies that consume `pick_pack`/`travel`/`restock` differently generate **identical
      demand**. Under a single shared generator that is false by construction.
    - `# Feature: decision-quality-proof, Property 52: Named RNG substreams are independent`
    - File: `digital_twin/tests/test_rng_substream_independence_property.py`
    - This is what makes the two-pass comparator protocol sound: pass two's demand must be
      identical to pass one's despite a different policy consuming different draws elsewhere.
    - `@pytest.mark.slow`; selected by `ci.yml::uplift-verify`'s slow step.
    - Budget inherited from the profile.
    - _Requirements: 5.30, 5.37_

  - [x] 9.12 Write property test for the comparator's recorded restock configuration
    - 6 tests passing. `@pytest.mark.slow` (`tests/uplift` is in that step's path list).
    - Asserts on **behaviour, not the private attribute**: `restocks_triggered == 0` over a 24h
      comparator run, plus a positive control that the twin genuinely runs out
      (`orders_delivered <= 1000`). A threshold that is set but not honoured would satisfy an
      attribute check and still bias the measurement.
    - Also pins the cold-start repair (`stockout_rate == 1.0`), that the value is **read** from
      the committed file, that a missing key is **refused rather than defaulted**, and that every
      `deferred:` entry is prose naming its owning task rather than a placeholder number — a
      placeholder would be judged against, which R5.2 forbids.
    - `# Feature: decision-quality-proof, Property 53: The comparator runs with the twin's own restock disabled and recorded`
    - File: `tests/uplift/test_comparator_restock_disabled_property.py`
    - `@pytest.mark.slow`; selected by `ci.yml::uplift-verify`'s slow step
      (`tests/uplift` is in that step's path list).
    - Budget inherited from the profile.
    - _Requirements: 5.36_

- [x] 10. E2b — measure `(s, S)` regret on the unmodified twin, and try to kill Finding 4
  - **This task is sequenced here deliberately, to attempt to falsify this spec's central
    claim before the project builds on it.** Finding 4 is *analytical, not measured*: it rests
    on reading `engine.py` plus inventory theory, and it is recorded as *plausible but
    unverified*. R5.1-R5.4 are the criteria that falsify it. If the measured regret is at or
    above the R5.2 margin, Finding 4 is **falsified**, R5's remaining scope shrinks
    substantially, and this spec is **re-cut rather than executed as written** (R5.3, R5.4).
  - "Unmodified" means "with E2a's instrumentation and none of E2c's structures" — E2a changed
    what the world records, not what it does, and Property 49's second clause is what makes
    that claim checkable rather than asserted.

  - [x] 10.1 Implement the scalar regret objective declared in ADR-055
    - `uplift/regret.py`. Five cost terms, every weight/normaliser/aggregation rule **read**
      from `policy.yaml`; `MetricContract.classify` untouched. **Verified ranking:** starved
      cost 11.55 > replenished 4.43 on the task-9 measurement pair.
    - The loader **refuses** a missing weight, a non-positive normaliser, an unrecognised
      aggregation rule, an unpaired replicate comparison, and — per ADR-055 D3 — a
      `sensitive: true` with no `demonstrated_by` citation. A bare `true` is an assertion.
    - **Found a gap in my own policy file:** the loader rejected the objective because
      `unmet_service` (the `1 - fill_rate` term) had no sensitivity record. Added explicitly
      rather than inferred from `fill_rate`, since an unrecorded term must never be treated as
      sensitive (I-7).

  - [x] 10.5 Make an insensitive instrument outrank a null
    - Implemented as `RegretVerdict` / `classify_regret` inside `uplift/regret.py`, four-valued:
      `material` | `sub-margin` | `inconclusive` | `unavailable`. `confirms_finding_4` is true
      for **exactly one** verdict and never while an insensitive KPI is on record.
    - **The consequence, recorded before the run it decides.** `spoilage_rate` and
      `delivery_latency` are still `sensitive: false` — `_spoilage` reads neither inventory nor
      order size, `_delivery` draws travel time from an independent uniform. So **task 11
      cannot confirm Finding 4**: it can only *falsify* it by measuring material regret, or
      report `inconclusive`. Verified: `classify_regret(0.0, margin=1.0)` returns
      `inconclusive`, `confirms_finding_4=False`. Structures 2 and 4 (tasks 12.3, 13.3) earn
      the flips.
    - `material` requires the **interval to exclude** the margin, not merely the point estimate
      to exceed it — otherwise noise could falsify Finding 4.
    - _Requirements: 5.3, 5.14, 5.34, 5.35_
    - File: `uplift/regret.py` (new)
    - Total function over the `KpiVector` with the terms, signs, weights and replicate
      aggregation ADR-055 declares. `MetricContract.classify` stays untouched — it is a
      three-valued hypothesis outcome, not a cost, and conflating them is how a regret number
      acquires units nobody declared.
    - _Requirements: 5.1, 5.33_

  - [x] 10.2 Implement the two-pass foresight comparator
    - `uplift/foresight.py`: `NoOpRecordingPolicy` (pass one, observes), `ForesightPolicy`
      (pass two, built **from the completed trace**), `run_two_pass`.
    - **Soundness invariant is recorded, not assumed:** `TwoPassResult.demand_identical`
      compares pass two's trace against pass one's, and `usable` is false when they differ. A
      replicate whose passes saw different demand is excluded rather than averaged in. Verified
      `demand_identical=True` over a 2855-event trace at seed 42.
    - **Measured:** foresight cost 2.93 / fill 0.9149 vs no-op 11.79 / fill 0.3592.
    - **The oracle's limit is stated, not implied:** with a non-zero lead time the true optimum
      would order earlier, so `ForesightPolicy` is a *lower bound* on achievable performance and
      the regret it induces is therefore **conservative** — it can only understate how much room
      intelligence has, never overstate it. That is the safe direction.
    - `inject_orders` is explicitly **not** used as the foresight seam: it takes a bare count,
      discards per-SKU identity, and replaces the demand process, so a run through it is not the
      unmodified twin.
    - _Requirements: 5.1, 5.37_

  - [x] 10.3 Add the regret measurement job
    - `.github/workflows/uplift.yml::twin-regret` (its own job, `timeout-minutes: 120`,
      `ubuntu-latest`, no `continue-on-error`), plus a `python -m uplift.regret` CLI and the
      **same-commit** declaration in `blocking-steps.yaml`. Verified: the workflow parses, C64
      reports `verdict=pass` over 370 steps with the new declaration resolving.
    - Its own job rather than a step inside `uplift-proof`, because the two-pass protocol
      doubles per-replicate cost and `uplift-proof` already sits at 350 minutes against a ~360
      ceiling — folding it in would let one measurement time out the other.
    - **Honest scope, carried in the report's own `comparator` field:** the contrast is
      no-op vs perfect-foresight, which is **not yet** the `(s, S)` regret R5.1 asks for.
      `Par_Level_Reorder` is owned by `decision-integrity-uplift-proof` and is a
      **precondition**, not a deliverable here. What this job establishes is the comparator's
      own headroom, which bounds the `(s, S)` regret from above.
    - **AMENDED IN SESSION 2p, BEFORE THE FIRST DISPATCH: the report now carries an interval,
      and the job can be dispatched alone.** Two changes, neither of which alters what is
      measured:
      - `_measure` estimates a paired percentile bootstrap over the per-seed costs
        (`uplift/interval.py`, design E3.1) at `1 - alpha` from the committed Metric_Contract,
        reports `interval_low/high/point/alpha/method/resamples/seed` plus
        `interval_excludes_rule_margin`, and passes the bounds to `classify_regret`. The
        interval's point estimate is **pinned** against `objective.regret`'s rather than
        trusted to agree. A measurement whose dispersion cannot be estimated now reports
        `status: unavailable` and the CLI exits 2, which fails the job -- it is never
        downgraded to a point-estimate verdict. **Why this had to land before checkpoint A is
        recorded under task 11.**
      - `uplift.yml` gained `workflow_dispatch.inputs.job` with an `if:` guard per job, so
        `twin-regret` dispatches without also spending `uplift-proof`'s ~350 runner-minutes.
        `default: both` preserves the previous behaviour and the schedule is unaffected. No
        step was added, so no new `blocking-steps.yaml` entry is owed; the existing
        declaration still resolves, re-verified at C64 `verdict=pass` over 370 steps.
      - **THREE DEFECTS IN THIS JOB, FOUND ONLY BY RUNNING IT (session 4, once the repository
        went public and CI could start at all). Two are repaired in `245d0dc`; the third is
        open.** Recorded here because this sub-task owns the job.
        1. **The measure step reported `success` while measuring nothing.** Under `bash -e` a
           pipeline's status is its LAST command's, so `python -m uplift.regret ... | tee <file>`
           returns `tee`'s success even when the Python crashed. Run `34364879758`: the
           measurement died at import, `tee` wrote a **zero-byte** artifact, and the step was
           **green** while `blocking-steps.yaml` declares it `role: producer` emitting canonical
           JSON. **The job was red only because the DISCLOSURE step below it — explicitly "not a
           gate" — failed on the same root cause. Without that step this job would have been
           GREEN with no measurement in it.** Repaired with `set -o pipefail`. `| tee` kept: the
           JSON in the log is what lets a reader check the artifact against the run, and with
           `pipefail` that visibility is free.
           - **`scripts/audit/workflow_shape_truth.py` CANNOT CATCH THIS.** Its
             `DISCARDING_CONSTRUCTS` is four literals — `|| true`, `|| echo`, `; exit 0`, bare
             `exit 0` — and an unguarded pipeline is none of them, so a declared-blocking step
             can discard its exit status with **C64 reporting pass**. Its own docstring is "A gate
             whose exit status is discarded is not a gate." `| tee` occurs **exactly once** in
             the workflow tree (this step), so the exposure is closed here; **extending the gate
             is a registered-check change and is the operator's call, not this task's.**
        2. **`scipy` was missing from the install closure, and the proof that it was not was
           wrong in an instructive way.** The step's comment claimed a static walk of the 9
           first-party modules reachable from `uplift.regret` found `pydantic-settings` as "the
           ONLY gap". The walk followed imports *from* `uplift.regret`, but `python -m` executes
           the **package initialiser** first, and `uplift/__init__.py` → `uplift.consensus_arm`
           → `uplift.harness` → `uplift.contract` → `from scipy import stats` is nowhere in that
           graph. **Correct about the module graph, wrong about the entry point's import
           closure. A closure proof must start at the command the job actually runs.** This is
           also HANDOFF defect 14 recurring: that defect named this exact import, and the repair
           taken then routed `uplift/interval.py` around `load_contract` instead of widening the
           closure, leaving the import on the package-initialisation path. Fixed narrowly, this
           job only, per defect 22's precedent. `scipy` is pinned in **no** requirements file in
           the repository (`policy.yml` installs it bare), so `>=1.11,<2.0` is a **choice**,
           flagged as one.
        3. **OPEN — the artifact is not canonical JSON.** Run `34366766968` uploaded
           **215,293,577 bytes**: the twin's `structlog` writes to stdout, so `tee` captured a
           debug flood with the report on the final line. `json.load` on the artifact raises
           `JSONDecodeError: Extra data: line 1 column 5`, while `blocking-steps.yaml` declares
           this step `emits: "artifacts/uplift/twin-regret.json (canonical JSON, --json)"` —
           **so that declaration is false as written.** The number was recovered from the last
           line, which is why task 10.4 has figures at all. Not repaired in `245d0dc` because
           the repair is a choice between suppressing twin logging in the measurement path
           (`structlog.configure(wrapper_class=make_filtering_bound_logger(logging.ERROR))`, the
           documented idiom) and writing the report to the file directly instead of through
           stdout — and the second loses the log visibility `pipefail` was just made safe for.
           **Downstream consumers matter here: tasks 17.x, 22.3 and 25 read uplift artifacts
           with a JSON parser, and a 90-day retention on 215 MB per run is its own cost.**
    - _Requirements: 5.1, 5.32_
    - Files: `uplift/foresight.py` (new), `uplift/harness.py`
    - Pass one runs the twin with a no-op policy at seed `s` and records the `DemandTrace`;
      pass two replays the **same seed** with a perfect-foresight policy reading pass one's
      trace. `DecisionPolicy.decide(obs)` sees only present state, so foresight cannot exist
      without the recorded trace.
    - **Stated cost:** the two-pass protocol doubles the twin cost of every comparator
      replicate. That is why the measurement gets its own job rather than sharing
      `uplift-proof`'s 350-minute budget.
    - _Requirements: 5.1, 5.37_

  - [x] 10.4 Commit the materiality margin **after** the first run measures it
    - discharge: uplift.yml::twin-regret (checkpoint A)
    - **HALF LANDED, HALF OWED — read this before re-authoring anything.** Session 1r committed
      the *derivation rule*; the *value* is still `null` and is owed at checkpoint A. That split
      is the whole point (ADR-055 D2.5) and is not an unfinished edit.
      - **Landed and locally verified:** ADR-055 **D2.5**; `regret_objective.materiality_margin`
        in `digital_twin/simulation/policy.yaml` with `value: null` plus its `derivation`,
        `bracketing` and `must_be_below_measured_headroom` blocks;
        `policy.py::materiality_margin_rule` and `::materiality_margin`;
        `uplift/regret.py::_measure` now *reads* the margin instead of hardcoding `None` and
        reports the rule beside the measurement; pin
        `materiality-margin-service-points` (C75 reports **14/14** resolving on both sides);
        a `ratchets.json` entry with `direction: down`;
        `tests/uplift/test_materiality_margin_rule.py` (13 tests passing).
      - **Owed at checkpoint A:** read the reported regret, instantiate
        `materiality_margin.value` **from the rule** (`service_points * 0.01 *
        weights.unmet_service`), record the measured headroom it was checked against, and add
        the pin for the derived value itself.
      - **MEASURED, SESSION 4 — run `34366766968`, sha `245d0dc`, `uplift.yml::twin-regret` via
        the `measure-twin-regret` label. The first real measurement this spec has ever
        produced.** `status: measured`, **200 of 200** replicates usable, `unusable_seeds: []`,
        24.0 h per replicate.

        | field | measured |
        |---|---|
        | `mean_baseline_cost` | `11.835228527152536` |
        | `mean_foresight_cost` | `2.897339574184977` |
        | `comparator_headroom` | `8.937888952967558` |
        | `regret` | `8.937888952967558` |
        | `interval_low` / `interval_high` | `8.916389405913677` / `8.958204644600675` |
        | `interval_point` | `8.937888952967558` (agrees with `regret`) |
        | `interval_method` / `alpha` / `resamples` / `seed` | `paired_percentile_bootstrap` / `0.05` / `2000` / `0` |
        | `margin_rule_derives` | `0.4` |
        | `margin_rule_below_headroom` | `true` |
        | `interval_excludes_rule_margin` | `true` |
        | `margin_committed` | `null` |
        | `verdict` | `unavailable` — exactly as finding 16 predicted |
        | `insensitive_kpis` | `["spoilage_rate", "delivery_latency"]` |

      - **THE HEADROOM MOVED, so the D2.5 amendment owes the `bracketing.upper` correction.**
        D2.5 and `policy.yaml`'s `bracketing.upper` both record `11.79 - 2.93 = 8.86`; the
        measurement is `11.835228527152536 - 2.897339574184977 = 8.937888952967558`. That is
        prose and is not pinned, but it is a recorded number that no longer matches the tree.
      - **DO NOT COMMIT THE MARGIN YET. Committing any value inside D2.5's own bracket forces
        `verdict: material`, which instructs a reader to declare Finding 4 falsified and stop
        the spec — on a measurement of the WRONG COMPARATOR. See conflict M under task 11.**
        The value the rule derives is confirmed as `0.40` and the guard would accept it; that
        is precisely what makes this dangerous rather than merely incomplete.
    - Files: `digital_twin/simulation/policy.yaml`,
      `infrastructure/quality/ratchets.json`,
      `infrastructure/quality/doc-number-pins.yaml`
    - **Path corrected.** This sub-task originally named
      `infrastructure/quality/twin-decision-relevance.yaml`; Conflict A decided the single
      committed twin-parameter file is `digital_twin/simulation/policy.yaml` (design E2c.2), and
      that file exists while the other deliberately does not.
    - **The conflict this sub-task had to resolve, surfaced rather than absorbed.** R5.2 says
      the margin is committed *only after it has been measured*. Every other threshold in this
      plan is pinned *before* the run judged against it (tasks 12.4, 16.2). Taken naively the
      two rules license choosing the margin with the number already in hand, which decides task
      11's verdict by the choice of margin — the pattern task 25's pre-commitment forbids.
    - **Resolution, landed.** The rule is pre-registered; only the magnitude is measured.
      `policy.py::materiality_margin` **re-derives** a committed value from the rule and refuses
      one that disagrees, so the pre-registration is enforced rather than decorative. It also
      refuses a margin at or above the measured comparator headroom, which would be
      unfalsifiable by construction. The ratchet direction is **down**, because raising the
      margin is the self-serving move: it makes `material` harder to reach, which makes Finding
      4 harder to falsify. **A margin that could not have been written down before the number
      existed is not admissible.**

    - **SESSION 7 -- THE VALUE IS LANDED. THIS LEAF IS STILL `[~]`, AND THE REASON IS THE POINT
      OF THE MARK: run 1 reported `margin_committed: null` because the value did not exist when
      it ran, so the job named in this leaf's `discharge:` line has not yet exercised the
      committed margin. Run 2 does that, and this leaf is ticked on run 2's own verdict.**

      **What landed, all in one commit** (ADR-055 D2.5's rule puts the amendment before the run
      judged against the amended text, so the document moves first):
      - **ADR-055 D2.5** now states the derived value as a literal on exactly one line, in the
        `derives` form the pin's anchor requires, with an amendment-log line.
      - `digital_twin/simulation/policy.yaml`: `value: null` -> **`value: 0.40`**. The measured
        headroom it was checked against is recorded **as prose, not as a new key**, because that
        file's own contract 2 pins every *value* it holds -- a new key would owe a further pin,
        move `doc_truth`'s claim set a second time and compound the owed regeneration.
      - The parked pin **`materiality-margin-derived-value` graduated** from `pending_pins:`
        into `pins:`. `pin_extractor_truth` reports **15 declared / 15 probed / 15 both sides**,
        exit 0 -- the predicted 15, and not the 16 the prompt's stop condition named (conflict P).
      - `policy.py::materiality_margin` accepts it, verified by calling it both ways:
        `materiality_margin()` -> `0.4`, and with `measured_headroom=8.937888952967558` -> `0.4`,
        so the re-derivation and the headroom guard both pass on the committed value.

      **THE ANCHOR WAS PROBED, THE PROBE WAS VALIDATED FIRST, AND IT STILL CAUGHT A DEFECT I
      HAD MADE -- in the SIBLING pin, not the one I was adding.** `doc_truth.documented_value`
      was run as a pure function against the *unamended* ADR first, where it correctly reported
      zero matches, so the instrument was checked before its verdict was trusted. After the
      amendment it reported `ok -- value '0.40'` on one line. But `pin_extractor_truth` then
      failed: my new paragraph contained the words `service_points = 5.0`, which gave
      **`materiality-margin-service-points`** a second matching line (256 and 284), and under the
      exactly-one-line contract a second match is as fatal as none. Rephrased to
      `` `service_points` of `5.0` `` and re-probed.

      **The transferable repair, and it is now a tool rather than a resolution.** A document
      edit's blast radius is **every pin anchored to that document**, and **eight of the fifteen
      are anchored to ADR-055**. Probing only the pin being added is the finding-48 mistake in a
      new place: enumerate what READS the text, not what you changed. `.tmp/probe_all_anchors.py`
      probes all eighteen rows (15 live + 3 parked) on both sides and reports live document-side
      failures; it found `0` after the repair. **That whole-table probe is what should be run
      before any commit that touches a pinned document**, and it is cheap and pure.

    - **DISCHARGED. Run `34574731853` (sha `2d86899`), `uplift.yml::twin-regret` by label -- the
      job this leaf's `discharge:` line names, reporting on the committed margin rather than on
      an intention.** The evidence is one field:

      | field | run 1 (`34570166681`) | run 2 (`34574731853`) |
      |---|---|---|
      | `margin_committed` | `null` | **`0.4`** |
      | `margin_rule_derives` | `0.4` | `0.4` |
      | `margin_rule_below_headroom` | `true` | `true` |
      | `status` | `measured` | `unavailable` |

      **`margin_committed: 0.4` is the whole discharge**, and it is stronger than "the file
      contains 0.40": it means `policy.py::materiality_margin` **re-derived** the value from the
      pre-registered rule and accepted it, and that the
      `must_be_below_measured_headroom` guard ran against the measured
      `8.937888952967558` and passed. A value the rule did not produce would have raised inside
      that call instead of appearing here. The pre-registration is therefore enforced on this
      run, not merely recorded.

      **Every other number is identical to run 1 to every digit**, which confirms prediction 5:
      seeds are fixed, so run 2 was a verdict *materialisation* and not a re-measurement. There
      was no metric-shopping surface and none was used.

      **The job is RED, and that is the honest outcome rather than a failure of this leaf.** Step
      6 exits 2 on the new negative-regret refusal; steps 7 and 8 still ran under `if: always()`
      and the artifact uploaded, so the measurement is readable. **No `verdict` key appears in
      the artifact at all** -- the refusal returns before `classify_regret`, so nothing was
      fabricated and no reader can mistake an absence for a null (I-7).

      **A side confirmation worth recording, because it was authored blind in session 6.**
      `set -o pipefail` on that step is now proven by a **real** failure rather than by
      prediction: without it, `| tee` would have made this step report **success** with a
      refusal sitting inside the artifact -- precisely the defect session 6 repaired after run
      `34364879758` wrote a zero-byte artifact and reported green. The repair's first genuine
      exercise was this run.
    - _Requirements: 5.2_

  - [x] 10.6 Write property test for regret totality and the insensitivity precedence
    - `tests/uplift/test_regret_totality_property.py` — **16 tests passing**, not slow-marked
      (pure arithmetic over a policy-file read; locus `ci.yml::uplift-verify` fast step).
    - The precedence clause is asserted as an **implication over the whole verdict space**
      rather than a case analysis, so adding a fifth verdict later cannot quietly open a path to
      confirmation.
    - `test_today_a_sub_margin_regret_cannot_confirm_finding_4` pins the insensitive set to
      exactly `{spoilage_rate, delivery_latency}` **on purpose**: when structures 2 and 4 earn
      those flips, this test fails and forces the reader to notice that what task 11 may conclude
      has changed. A note would not fail.
    - `# Feature: decision-quality-proof, Property 54: Regret is total against the declared objective, and an insensitive KPI outranks a null`
    - File: `tests/uplift/test_regret_totality_property.py`
    - Budget inherited from the root `conftest.py` profile.
    - Locus: `ci.yml::uplift-verify` fast step.
    - _Requirements: 5.1, 5.3, 5.14, 5.33, 5.34, 5.35_

- [x] 11. Checkpoint — did the regret test falsify Finding 4?
  - discharge: uplift.yml::twin-regret (checkpoint A)
  - Ensure all tests pass, ask the user if questions arise.
  - **Decision point, not a status report.** If the measured `(s, S)` regret on the unmodified
    twin is already **materially positive** — at or above the R5.2 margin, with its interval
    excluding the margin — then **Finding 4 is falsified**. Stop. Do not begin task 12. R5's
    remaining scope shrinks substantially and R5 must be **re-cut** before implementation
    continues (R5.3, R5.4). Report the falsification plainly; it is a good outcome, not a
    failure of the plan.
  - If regret is below the margin, check R5.35 **before** reading the result as confirmation:
    if any KPI in the objective is recorded under R5.34 as not observably sensitive, the
    result is **inconclusive**, and the repair is to the instrument, not to the twin's physics.
  - Only a regret below the margin **with every objective KPI recorded sensitive** licenses
    task 12.
  - **The verdict is four-valued, and the fourth value is the one this tree is in.**
    `uplift/regret.py` returns `material` | `sub-margin` | `inconclusive` | `unavailable`, and
    today it returns `unavailable`, because task 10.4 has not committed a margin. `unavailable`
    is **not** `inconclusive`: one is a measurement that could not decide, the other is the
    absence of a measurement, and I-7 forbids reading absence as either a pass or a null.
    `SESSION_PROTOCOL.md`'s checkpoint-A table states what each of the four licenses. Checkpoint
    A exists to move this task off `unavailable` **before** task 12 is authored — which is the
    sequencing `## Overview` calls load-bearing.
  - **A THIRD CONFLICT, FOUND AND CLOSED IN SESSION 2p BEFORE THE MEASURING RUN.** Three
    sources disagreed about what `material` requires, and the disagreement decided whether this
    spec could be stopped by a number with no dispersion.
    - `RegretVerdict`'s docstring and `SESSION_PROTOCOL.md`'s checkpoint-A table both define
      `material` as regret at or above the margin **with its interval excluding it**.
    - **R5.3 does not.** It says: at or above the margin, therefore falsified. The interval
      clause is **R5.13**, which governs the *non-stationary* twin at task 13.7 — not this run.
    - And `_measure` supplied **no interval at all**. `classify_regret`'s material branch reads
      `regret >= margin and (interval is None or excludes_margin)`, so an absent interval was
      not a missing precondition, it was a *satisfied* one. On a point estimate alone, this
      checkpoint could have reported Finding 4 falsified and ended the spec.
    - **Resolved in favour of the stricter reading, and by changing the instrument rather than
      the standard.** `uplift/interval.py` (design E3.1's estimator, landed early out of task
      15.2) now supplies a paired bootstrap interval at `1 - alpha` from the committed
      Metric_Contract, and `_measure` passes it. `classify_regret`'s logic is **unchanged** —
      supplying a non-`None` interval is what makes `excludes_margin` load-bearing, so all 17
      of task 10.6's pinned properties still hold. A run whose dispersion cannot be estimated
      reports `status: unavailable` and exits 2 rather than falling back.
    - **This is stricter than R5.3 requires, deliberately.** Adopting a standard the criterion
      does not demand is only legitimate in the direction that makes falsification *harder to
      claim*, never easier; the reverse would be metric-shopping. Recorded here rather than
      absorbed, because a reader comparing this run to R5.3 should find the deviation stated.
  - **This task's own precondition conflicts with task 12's, and the conflict is in this file.**
    Task 12's preconditions say only "task 11 did not falsify Finding 4", which an
    `inconclusive` satisfies; the licensing clause above requires every objective KPI recorded
    sensitive, which is unreachable until tasks 12.3 and 13.3 land. Resolved in favour of task
    12's precondition, on task 11's own words that "the repair is to the instrument" — E2c *is*
    that repair. Recorded in `SESSION_PROTOCOL.md`; not to be re-litigated silently.

  - **CONFLICT M — SESSION 4. THE INSTRUMENT CAN NOW ONLY RETURN `material`, AND `material`
    WOULD BE A CLAIM ABOUT A COMPARATOR THIS TASK IS NOT ABOUT. Read this before committing a
    margin; it is the reason task 10.4's remaining half was NOT taken when it became possible.**

    Run `34366766968` (sha `245d0dc`) measured `regret = 8.937888952967558` with interval
    `[8.916389405913677, 8.958204644600675]`. Run 1 correctly reports `verdict: unavailable`
    because no margin is committed. But trace what run 2 must return:

    - `classify_regret`: `regret >= margin` → `8.9379 >= 0.40` → **true**;
      `excludes_margin = interval_low > margin` → `8.9164 > 0.40` → **true**;
      therefore **`material`** → "FINDING 4 IS FALSIFIED" → this task says **STOP**.

    **Two independent reasons that verdict would be wrong, and the second is structural.**

    1. **The baseline arm is a NO-OP, not a base-stock `(s, S)` policy.** `uplift/foresight.py`
       pass one is `NoOpRecordingPolicy` — its own docstring is "Pass one: change nothing" — and
       the run reports `restock_threshold: 0.0`. The artifact's own `comparator` field states it
       outright: *"this is NOT yet the (s, S) regret R5.1 asks for -- Par_Level_Reorder is owned
       by decision-integrity-uplift-proof and is a PRECONDITION. This job measures the
       comparator's own headroom, which bounds it"*. This task, R5.1 and Finding 4 are all about
       the `(s, S)` policy's regret. **8.9379 is the regret of doing nothing**, which bounds the
       `(s, S)` regret from above and does not equal it. In service-point equivalents it is
       `8.9379 / 0.08` ≈ **112 points**, against an incumbent whose recorded shortfall against
       its own newsvendor target is about **3.3** points — the number is describing a different
       subject, not a surprising result about this one.

    2. **`regret` and `comparator_headroom` are the SAME EXPRESSION, so the guard that exists to
       keep `material` reachable-but-not-inevitable is vacuous here.**
       `RegretObjective.regret(policy, reference)` is `aggregate(policy) - aggregate(reference)`,
       and `_measure` computes `headroom = mean_baseline - mean_foresight` — identical, and the
       run confirms it: `regret == comparator_headroom == interval_point` to every digit.
       `policy.py::materiality_margin`'s `must_be_below_measured_headroom` therefore admits
       exactly the margins that are **below the regret it will be compared against**. Any
       admissible margin below `interval_low` satisfies both `material` clauses by construction.
       D2.5's own bracket is 3.3–8.86 **service points** = `0.264`–`0.709` objective units, all
       far below `8.9164`. **Inside its own declared bracket, this task can return nothing but
       `material`.**

    **That is the mirror of this project's own rule.** "A number that cannot fail is not a
    number"; a verdict that cannot be anything else is not a verdict. The guard was written to
    prevent an unfalsifiable margin in one direction and is blind to the other, because it
    checks the margin against the very quantity being judged rather than against an independent
    bound.

    **Not resolved here, because both candidate resolutions are the operator's** (authority
    rule: surface, never silently resolve). Recorded so the next reader does not commit `0.40`
    and read the result as the end of the spec:

    - **Land the real comparator.** `Par_Level_Reorder` is the `(s, S)` arm R5.1 names and is a
      declared **precondition** owned by `.kiro/specs/decision-integrity-uplift-proof/`. With it
      in place, `regret` and `comparator_headroom` stop being the same expression, the guard
      regains its discriminating power, and the verdict becomes a claim about the right subject.
      This is the repair the design already implies.
    - **Or give the guard an independent bound**, so a margin is checked against a contrast other
      than the one it judges. Cheaper, and it changes a committed pre-registered rule, which is
      exactly the kind of change D2.5 requires to land *before* the run judged against it.

    **Until one of them lands, task 11's honest state is `unavailable` on a run that succeeded**
    — not `inconclusive`, and emphatically not `material`. I-7: the measurement happened, and
    what it measured is not what this task asks.

  - **SESSION 5 — CONFLICT M's FIRST REASON IS REPAIRED, AND CONFLICT N IS WHY IT WAS CHEAPER
    THAN COSTED. This task is still `[ ]`: no margin is committed and no run has been made
    against the new comparator.**

    **CONFLICT N — the repair option was costed against a false premise, twice.**

    1. `SESSION_PROTOCOL.md:285` recorded `Par_Level_Reorder` as "a declared precondition owned
       by another spec and **has not landed**", and `NEXT_SESSION_PROMPT.md` as "another spec's
       **unlanded** precondition". **It had landed.** It is on disk at
       `uplift/baselines/par_level_reorder.py`;
       `.kiro/specs/decision-integrity-uplift-proof/tasks.md` marks its tasks **2, 2.1 and
       2.2 `[x]`**; and `tests/uplift/test_par_level_reorder_properties.py` already runs
       Property 1 against it on `uplift-verify`'s fast step. Ownership is that spec's and is
       not adopted here. **Availability was never the blocker: `run_two_pass` invoked no
       `DecisionPolicy` at all.** The gap was wiring, not a missing deliverable.
    2. **`HANDOFF.md`'s repair note was wrong in its second half.** It said landing the arm
       would make `regret` and `comparator_headroom` "stop being the same expression". It would
       not: `regret` is `aggregate(policy) - aggregate(reference)` and the headroom was
       `mean_baseline - mean_foresight` over the same two arms, so whatever pass one became the
       two coincided. **They separate only if the no-op arm is RETAINED as a third pass.**
       Repair option (b) alone would have fixed reason 1 and left reason 2 intact.

    **FINDING 40 — the line where the wrong comparator entered, and why `restock_threshold`
    needed no amendment.** `comparator.restock_threshold: 0.0`'s committed rationale is about
    `uplift/harness.py`, where an arm supplies its own `(s, S)` through `decide()` so the twin's
    own must be off. `uplift/regret.py::_measure` reused the same key in a path that drove **no
    policy**, so `0.0` there did not de-stack an arm — it deleted the incumbent. Supplying the
    `(s, S)` arm through `decide()` with the threshold still `0.0` is exactly the configuration
    that rationale calls correct, so R5.36 is unamended and Property 53 is untouched.

    **FINDING 39 — the instrument at the centre of this checkpoint had no test.**
    `run_two_pass` had one consumer and **no test file in the tree imported
    `uplift.foresight`**. `NoOpRecordingPolicy` was instantiated nowhere and
    `ForesightPolicy.decide` was never called, so both documented arms were prose rather than
    behaviour. That is why a no-op reference arm sat at the centre of this spec for four
    sessions with nothing objecting.

    **What landed (commit `4b9d0d4`).** Three arms per replicate at one seed and one cadence:
    **A** no-op (`NoOpRecordingPolicy`, now the mechanism) supplying
    `comparator_headroom = A - C`; **B** the committed `(s, S)` reference arm supplying
    `regret = B - C`; **C** the foresight oracle. The interval is estimated over the **judged**
    contrast. `headroom >= regret` was a tautology under two arms and is now a claim about the
    world, with `_measure` reporting `unavailable` and exiting 2 if it fails. Both levels are
    **read** — `s = 50` from `engine.py::_restock_threshold`, `S = 100` from its initial-stock
    literal — so the comparator introduces no chosen constant. ADR-055 gained an amendment-log
    line and **D2.5.1**, in the same commit as the code, per D2.5's own ordering rule; its
    `bracketing.upper` moved from session 1's four-replicate `11.79 - 2.93 = 8.86` to the
    measured `8.937888952967558` from run `34366766968`.

    **What did NOT land, deliberately.** `regret_objective.materiality_margin.value` is still
    `null`; the parked derived-margin pin is still parked; no second label was added. The two
    new `s`/`S` pins are **parked** in `pending_pins:` rather than landed, because landing them
    moves `doc_truth`'s claim set and can move C56, and a second regeneration is already owed
    for the inverted `ledger_gen`/`readme_gen` order — one diff should not carry two causes.

    **The unproven claim, stated so nobody assumes it.** That `Par_Level_Reorder(s=50, S=100)`
    *reproduces* the twin's endogenous restock is **not** proven: an internal engine guard
    versus an external order-up-to decision on the comparator's cadence. D2.5's lower bracket
    (`fill_rate = 0.8556`) is a comparable reference for this arm, not a measurement of it.

    **WHAT THIS TASK STILL NEEDS, and the verdict may still be `material`.** Run 1 by label on
    the new comparator, then the D2.5 amendment stating the derived literal, then the margin
    commit, then run 2. A `material` verdict on the reference arm would be an **admissible**
    falsification about the right subject — which is a good outcome under this spec's own
    design — as distinct from the inadmissible one conflict M prevented.

  - **SESSION 6 — CHECKPOINT A WAS DELIBERATELY NOT RUN. This is a recorded decision, not an
    oversight, and the next session should not read it as one.**

    Nothing was taken from this task: `regret_objective.materiality_margin.value` is still
    `null`, the derived-margin pin is still parked, the two `s`/`S` pins are still parked, no
    D2.5 amendment landed, and no label was added. `pin_extractor_truth` reports **14** declared
    at close — not 15, not 16 — which is the mechanical statement of all three.

    **The reason, by explicit operator decision.** The instrument this checkpoint judges sat in
    a tree whose own property surface was red in nine places, eight of them this spec's. A
    `material` verdict read off that tree would be a claim about a comparator standing in a
    suite that nothing had ever executed — weaker evidence than the same verdict read off a
    green one, and this spec exists to refuse exactly that kind of weak evidence. Session 6
    spent itself on the surface instead, and the whole of checkpoint A's remaining procedure —
    run 1 by label, the D2.5 amendment, the margin commit, run 2 — carries over **unchanged and
    in that order**, D2.5's own rule still putting the amendment before the run judged against
    it.

    **What changed in its favour anyway.** `quality-gates` step 18's repair (task 27.5, session
    6) is predicted to unblock steps 19–23, and the fast property surface has had its first
    repair pass. Neither is a precondition of this checkpoint — `twin-regret` has no `needs:` —
    but both mean the next reading of a `material` verdict happens against a tree whose gates
    report something.

  - **SESSION 7 -- CHECKPOINT A IS BEING RUN. THIS BLOCK IS THE PRE-REGISTRATION AND IT IS
    WRITTEN BEFORE THE LABEL WAS ADDED.** Its point is that a prediction recorded after the
    number arrives is not a prediction. Session 6's own lesson is to prove the SHAPE of a
    deviation rather than its size, so each clause below is falsifiable by run 1 alone.

    **The deferral condition recorded in the session-6 block has expired, measured not assumed.**
    At HEAD `5f55d3a`, run `34505290388`: `quality-gates` **`success`, 26 of 26** (so the whole
    chain is still clear, and step 18's replay, 19's unit tests and 20-22's coverage/contract
    gates all still report), and `uplift-verify`'s fast step is **`850 passed, 0 failed`**. The
    slow step is red on exactly ONE test and it is `main`'s (finding 50). So a verdict read off
    this tree is read off a tree whose gates report.

    **PREDICTION 1 -- the comparator headroom does not move.** Arms A (`NoOpRecordingPolicy`) and
    C (`ForesightPolicy` built from A's trace) are the same two arms run `34366766968` measured,
    at the same fixed seeds `0..199`, the same 24.0 h per replicate and the same cadence; ADR-055
    D2.5.1 adds arm B beside them rather than in front of them, and R2.1/R2.5 guarantee an
    identical demand realisation per seed across arms. So `comparator_headroom` should return
    **`8.937888952967558`** exactly. **If it moves, that is a finding about arm independence --
    adding B perturbed A's or C's realisation -- and it forces the `bracketing.upper` correction
    into the same D2.5 amendment.** It is not a licence to proceed as though it had not moved.

    **PREDICTION 2 -- `verdict: unavailable`, and that is finding 16 rather than a fault.**
    `materiality_margin` returns `None` at `committed is None` before the headroom guard is
    reached, and `classify_regret` maps a `None` margin to `unavailable`. Reading a verdict off
    run 1 would mean hand-computing one the instrument did not produce (I-7).

    **PREDICTION 3 -- `regret` and `comparator_headroom` are now DIFFERENT numbers.** Under the
    two-arm comparator they were the same expression to every digit, which is what made the
    headroom guard vacuous (conflict M). `regret = B - C` and `comparator_headroom = A - C` are
    now different subtractions over different pairs. **If run 1 reports them equal again, the
    three-arm repair did not take effect and no margin may be committed** -- that is the exact
    state conflict M forbids, and it would mean arm B is not being driven.

    **PREDICTION 4 -- and this one can fail honestly, which is why it is written down.**
    `_measure` reports `status: unavailable` and exits 2 if `headroom >= regret` fails. That
    inequality is no longer a tautology but a claim about the world: doing nothing cannot cost
    less than running the incumbent. `Par_Level_Reorder(s=50, S=100)` orders up to the opening
    level on the comparator's cadence, so if it over-orders it can cost MORE than the no-op and
    the job will go red with no verdict. **That would be a finding about the reference arm, not
    a margin problem, and the repair would not be to the margin.**

    **PREDICTION 5 -- run 2's verdict is fully determined by run 1's numbers.** Seeds are fixed
    (`for seed in range(replicates)`) and the interval seed is committed, so run 2 is a verdict
    *materialisation*. Once run 1 reports `regret` and `interval_low`, run 2 must return
    `material` iff `regret >= 0.40` **and** `interval_low > 0.40`, else `inconclusive` while
    `insensitive_kpis` is non-empty. **Run 2 disagreeing with that arithmetic is a determinism
    defect, not a measurement.**

    **What is NOT predicted, and must not be inferred.** The value of `regret` itself. No twin
    measurement has ever been taken against the `(s, S)` reference arm. `material` remains an
    admissible outcome and a good one; the pre-commitment binds either way.

  - **SESSION 7 -- RUN 1 IS IN. ALL FIVE PREDICTIONS RESOLVED, FOUR CONFIRMED, AND THE FIFTH
    EXPOSED A DEFECT NOBODY HAD NAMED. THIS LEAF STAYS `[ ]`.**

    Run `34570166681` (sha `e94a1ac`), `uplift.yml::twin-regret` by the `measure-twin-regret`
    label, **all 8 steps `success`**, `status: measured`, **200 of 200** replicates usable,
    `unusable_seeds: []`. `uplift-proof` correctly **skipped** at zero cost, which is the
    per-job allow-list working as designed.

    | field | measured | prediction |
    |---|---|---|
    | `comparator_headroom` | `8.937888952967558` | **1: confirmed to every digit** |
    | `verdict` | `unavailable` | **2: confirmed** (finding 16) |
    | `regret` vs `comparator_headroom` | `-0.812...` vs `8.938...` | **3: confirmed** |
    | `headroom_minus_regret` | `9.750241398919835` | **4: did not fire** -- ordering sane |
    | `mean_noop_cost` (A) | `11.835228527152536` | |
    | `mean_foresight_cost` (C) | `2.897339574184977` | |
    | `mean_reference_cost` (B) | `2.0849871282327` | |
    | **`regret` = B - C** | **`-0.8123524459522771`** | **5: see below** |
    | 95% interval | `[-0.8273245113311902, -0.7977944274457321]` | excludes zero |
    | `margin_rule_derives` / `margin_committed` | `0.4` / `null` | |
    | `insensitive_kpis` | `["spoilage_rate", "delivery_latency"]` | |

    **Prediction 1 confirmed to sixteen significant figures**, which is worth more than it looks:
    it proves adding arm B perturbed neither arm A's nor arm C's realisation, so `bracketing.upper`
    needs no correction and the two runs remain comparable. **Prediction 3 confirmed** means
    conflict M's structural defect is genuinely closed -- `regret` and `comparator_headroom` are
    different subtractions over different pairs, measured rather than argued.

    **FINDING 54 -- THE REGRET IS NEGATIVE. THE ARM LABELLED `perfect_foresight` LOSES TO THE
    INCUMBENT IT IS SUPPOSED TO BOUND, SO IT IS NOT AN ORACLE AND THE DIFFERENCE IS NOT A
    REGRET.** The interval excludes zero over 200 of 200 replicates, so the sign is not noise.
    Arm C sits strictly between the other two: better than doing nothing, worse than `(s, S)`.
    Full record in **ADR-055 D2.5.2**, landed this session. In short:

    - **Three candidate mechanisms were excluded before a fourth was accepted**, and excluding
      them is what makes the survivor more than a guess. (a) *Unequal footing* -- excluded by
      construction: `run_three_pass` imports `observe`, `_apply_reorders` and `_derive_unit_costs`
      from `uplift/harness.py` and drives every arm on one cadence with one `restock_threshold`,
      precisely so those cannot drift between the arms being subtracted. (b) *Lead time
      penalising just-in-time ordering* -- excluded: `_apply_reorders` applies stock through
      `sim.add_stock`, which is **instantaneous**, and the engine's own `_restock` lead time is
      off in all three arms at `restock_threshold: 0.0`. (c) *The `Mapping[str, int]` truncation
      asymmetry D2.5.1 records* -- excluded, and this one was **checked rather than assumed
      because the ADR predicted an effect of the right order (~0.24 units) in the right
      direction**: arm C is genuinely not routed through `_drive`, so the protection the document
      claims is in the code.
    - **The surviving explanation, stated as a hypothesis with a falsifier.** `stockout_rate`
      carries weight **8.0** -- equal to `unmet_service`, eight times `on_hand` -- and **ADR-055
      D3 already records that its numerator counts SKUs at zero stock and "does not count unmet
      demand".** `ForesightPolicy.decide` orders the shortfall "no more, no less", so by
      construction it drives on-hand toward zero every window; `Par_Level_Reorder(s=50, S=100)`
      holds a 50-100 unit buffer and is almost never at zero. Against a term that measures
      *empty shelf* rather than *unserved customer*, the efficient policy is charged 8.0 for
      being efficient and the hoarding one 1.0 for hoarding. **The per-term decomposition was
      NOT measured** -- the artifact reports five aggregate costs and no breakdown -- so this is
      inference from the weights plus D3's own statement of the numerator. **The falsifier is
      cheap and is owed: report each arm's per-term contribution in `twin-regret.json`.**
    - **Why the D2.5.1 guard could not have caught it, and this is the transferable part.**
      `headroom >= regret` substitutes to `(A - C) >= (B - C)`, which reduces to **`A >= B`** --
      "doing nothing costs at least as much as the incumbent". True, and entirely silent about C,
      because **C cancels**. A guard built from two expressions that share a term cannot
      constrain that term. The three-arm repair fixed the identity defect and left the oracle's
      validity unasserted, and **nothing anywhere asserted `regret >= 0`**.

    **THE REFUSAL THIS SESSION ADDS, AND WHY IT IS NOT DEFENSIVE.**
    `uplift/regret.py::negative_regret_refusal` is a module-level pure function; `_measure` now
    reports `status: unavailable` and exits 2 on a negative regret, naming both arm costs. Same
    shape as the sibling `headroom >= regret` refusal, for the reason that guard already gives:
    a measurement whose comparator has been invalidated is not handed to a classifier.
    `tests/uplift/test_regret_comparator_admissibility_property.py` (**Property 61**, 9 tests,
    fast step) proves the hole is real rather than asserting it: on the measured numbers with the
    committed margin, `classify_regret` returns **`inconclusive` today** and -- with an empty
    insensitive set, which is exactly what tasks **12.3 and 13.3** produce -- **`sub-margin`,
    whose `confirms_finding_4` is `True`.** Conflict M's defect forced `material`, which stops
    the spec loudly. **This one would have CONFIRMED the premise quietly, on a comparator that
    loses to its own subject. A false stop is recoverable; a false confirmation is the outcome
    this entire spec exists to prevent (I-7).**

    **FINDING 56 -- PROPERTY 61's OWN FIRST DRAFT WAS FALSIFIED BY CI AT 500 EXAMPLES, AND THE
    DEFECT WAS THAT AN ALGEBRAIC IDENTITY IS NOT A FLOATING-POINT IDENTITY.** Run `34575448394`,
    `uplift-verify` step **5** -- the *fast* surface, which had been `850 passed, 0 failed` --
    failed on one test, mine, with step 6 skipped behind it. Hypothesis's counterexample is
    exact: `noop=0.0`, `reference=2.2722106724604736e-180`, `foresight=1.0`. Both subtractions
    round to exactly `-1.0`, so `headroom >= regret` is **true** while `noop >= reference` is
    **false**. **`(A - C) >= (B - C)` reduces to `A >= B` over the reals and NOT over IEEE 754**,
    because subtracting a large term from two nearly-equal small ones destroys the difference
    between them.

    **Repaired by correcting the claim's DOMAIN, not by adding a tolerance, and the difference is
    the one R2.10 turns on.** The reduction is now asserted over `Fraction`, where it is a
    theorem and cannot fail for any finite input; a tolerance would have asserted a blurrier
    version of the same claim in order to pass, which is the weakening R2.10 forbids. **The
    subject did not change; the domain the claim was stated over was wrong.**

    **And the repair exposed a second defect in the same clause, which is the more interesting
    one.** Once the reduction is exact, the float-level branch that followed it -- "if the guard
    passes and the regret is negative, the refusal fires" -- became a **restatement of clause 1's
    iff**, because `negative_regret_refusal` returns non-`None` exactly when `regret < 0`. Its
    real content was an **existence** claim: that the guard passing and the comparator being
    invalid are *simultaneously reachable*. A `@given` body cannot assert existence -- it asserts
    over the cases it is handed -- so that claim is now made **concretely, on run
    `34570166681`'s own arm means**, which is stronger than a constructed example. That is the
    "assert non-emptiness wherever a 'nothing bad happened' clause could be satisfied by an empty
    set" rule, applied to a clause that had quietly become one.

    **The budget lesson, for the third consecutive session: `heavy` and `ci` fail what `dev`
    passes.** `dev`'s 10 examples never reached a subnormal. Verified after repair at **`heavy`
    (100)** and then at **`ci` (500)** -- the exact budget that found it -- 9 and 22 tests green.
    A single scoped pure-arithmetic file at 500 examples costs about five seconds, which makes
    "verify at the budget that will judge you" affordable for exactly the files where it matters.

    **FINDING 57 -- THE CONSTRUCTION GUARD IS CONFIRMED BY CI, AND THE ASSERTION BEHIND IT IS A
    FALSE POSITIVE. THE CHAIN ADVANCED BY ONE.** Run `34578002704` (sha `4539b91`): step 5 back to
    **`success`** (finding 56 repaired, confirmed at the 500-example budget that found it), and
    **step 6 RAN** rather than being skipped.

    **`paid client used` no longer fires.** `guard.paid_client_attempts == []` passes for the
    first time since that property first executed in session 6, so **the construction guard at
    `playbook_retriever.py` is verified by the job that owns the assertion** -- not by the
    in-process probe that predicted it. Finding 52's walk to the constructor was correct and there
    was no second site.

    **The test still fails, on the NEXT assertion, and that one is the guard's own defect:**
    `real-data file read: ['/opt/hostedtoolcache/Python/3.11.16/x64/lib/python3.11/site-packages/
    codecarbon/data/hardware/cpu_power.csv']`. That is a dependency's **bundled hardware lookup
    table**, shipped inside its own wheel -- not a real, scraped or purchased dataset, which is
    what R10.1 is about.

    **The mechanism is one operator.** `_ZeroCostGuard._recording_open` reads
    `if suffix in _DATA_SUFFIXES or under_data:` -- an **OR**. The suffix clause alone flags any
    `.csv` **anywhere on the filesystem**, which makes the declared `_REAL_DATA_DIRS` clause
    redundant in the flagging direction: it can never be the reason a path is recorded that the
    suffix clause has not already recorded. So the constant that encodes *where* real data lives
    is inert, and the assertion is about file extensions rather than about provenance.

    **This is the mirror of a defect shape this spec already carries.** The recorded lesson is "a
    level floor is a tolerated-exception disjunct -- assert a clause unconditionally", which is
    about a disjunct producing a false **pass**. This is the same operator producing a false
    **failure**. Both come from an `or` whose second term was meant to narrow the first.

    **Why it had never been seen:** `paid_client_attempts` is asserted **before**
    `data_file_reads` in the same test, so the property could never reach this line while the
    Pinecone construction stood. **Fixing assertion N revealed assertion N+1** -- the same
    structure as the six-obstruction chain, now inside a single test function.

    **Recorded, not repaired, and it is another owner's.** `tests/uplift/` is on `origin/main`.
    The repair is a judgement rather than a mechanical fix: tightening to
    `suffix in _DATA_SUFFIXES and under_data` would let a purchased CSV placed outside `data/`
    pass, which is a real narrowing and is forbidden; excluding paths inside the installed-package
    tree is probably right but is a decision about what R10.1 means. **Do not weaken the property
    to make the job green (R2.10).**

    **WHY THIS LEAF IS NOT TICKED, stated as a decision rather than an omission.** The verdict
    the instrument would have produced is `inconclusive`, whose own wording is "regret below the
    margin" -- and recording that would tell a reader the `(s, S)` regret is small when it is
    negative for a reason that has nothing to do with the policy. The precedent is this leaf's
    own conflict M: session 4 measured a number, established it was about the wrong subject, and
    **did not** commit the margin. Same shape, opposite direction. Task 10.4 **is** discharged,
    because the margin is valid and independent of the comparator; task 11 is not, because its
    subject is.

    **AND E2c IS NOT AUTHORED THIS SESSION -- A BARRIER STOP, AND A DELIBERATE DEVIATION FROM
    THE SESSION'S OWN PLAN, WHICH HAD APPROVAL TO AUTHOR ALL ELEVEN LEAVES ON AN `inconclusive`
    VERDICT.** Three reasons, in increasing order of force:
    1. Task 13.7 wires **four** E2c measurements, all of them regret against this comparator, and
       one of them is **checkpoint B**, which can cancel E3 outright. Authoring eleven leaves
       whose measurements run through a comparator known to be inverted is what
       "checkpoints come before the work they gate" exists to forbid.
    2. Every E2c structure makes the inversion **wider, not narrower**. 13.1 correlates lead
       times with demand and auto-correlates them across days; 13.3 makes spoilage rise with
       order size. Both raise the cost of holding a buffer -- but both also raise the cost of the
       just-in-time arm, and neither touches the `stockout_rate` numerator that the hypothesis
       names. Nothing in E2c repairs the oracle.
    3. **Decisively: 12.3 and 13.3 are the two flips that empty the insensitive set.** With them
       landed, this same negative regret becomes `sub-margin` and **confirms** Finding 4. E2c is
       precisely the work that converts this defect from a wrong verdict into a false
       confirmation. It must not be authored until the comparator is dispositioned.

    **What the operator owns, costed.** (a) Repair the objective's `stockout_rate` numerator so
    it counts unserved demand rather than empty shelves -- the largest change, and it moves a
    committed weight's meaning, so D2.3/D3 and every historical value quoting it are affected.
    (b) Replace `ForesightPolicy` with an arm that actually minimises the committed objective
    over the known trace, making it an oracle by construction rather than by name. (c) Report the
    per-term decomposition first -- cheapest, and it is the falsifier the hypothesis above needs
    before either repair is chosen. **The refusal makes the defect loud in the meantime; it does
    not choose between these, and it does not expire on its own.**

  - **SESSION 8 -- OPTION (a) IS DISCHARGED, AND IT ANSWERED THE QUESTION. THE CANONICAL RECORD
    IS ADR-055 D2.5.3; THIS IS THE LEDGER ENTRY AND THE DISPOSITION, NOT A SECOND COPY OF IT.**

    Run `34590696403` (sha `e02c1c2`) reports the per-term decomposition. **Finding 58 is why it
    could be had so cheaply and why it had not been:** `RegretObjective.contributions()` has
    decomposed a cost into its five weighted terms since task 9 -- with a docstring saying "a
    regret number whose composition cannot be inspected is a number nobody can argue with" --
    and `_measure` called `cost()` and never `contributions()`. **Capability is not use.**

    **FINDING 59 -- the hypothesis is right in direction and wrong about there being one
    defect.** `stockout_rate` dominates at a **0.808** share, as predicted. But:
    - **`stockout_rate` and `unmet_service` are the same measured quantity** -- identical to
      every digit for all three arms -- each weighted `8.0`, so **one KPI is priced at 16.0**.
      **D3 asserts they diverge; across 600 arm-replicates they never do.**
    - **The oracle leaves 8.2% of demand unmet; the incumbent leaves exactly zero.** It orders
      the shortfall "no more, no less" and therefore carries **no buffer**. Perfect foresight of
      window totals is not perfect foresight of arrival order.

    **THE DISPOSITION, decided by arithmetic rather than by preference.** Remove the
    double-count and the regret is `-0.6566 + 0.4980 + 0.0027 = -0.1559` -- **still negative.**
    So repairing the objective is **necessary but not sufficient**, and **option (b) -- replace
    `ForesightPolicy` with an arm that minimises the committed objective over the known trace --
    is the repair the measurement demands.** Option (a) is discharged; (c) remains owed but
    cannot stand alone.

    **E2c stays blocked, and the reason is now stronger rather than weaker.** Both defects sit
    in the two terms tasks 12.3 and 13.3 do not touch, so nothing in E2c repairs either. The
    refusal stands.

    **A side benefit, recorded because it cost nothing:** the decomposition independently
    confirms two of D3's insensitivity records -- `spoilage_rate` is identical across all three
    arms and contributes exactly zero regret, and `delivery_latency` moves `0.0027` across arms
    with radically different stocking behaviour.

  - **SESSION 9 -- OPTION (b) IS LANDED AND THIS BLOCK IS THE PRE-REGISTRATION. IT IS WRITTEN
    BEFORE THE LABEL WAS ADDED.** The canonical design record is ADR-055 **D2.5.4**; this is the
    ledger entry and the falsifiable predictions, not a second copy of the argument.

    **What landed.** `uplift/foresight.py::HindsightOraclePolicy` -- arm D, and from this session
    the JUDGED comparator. It sizes each order against **cumulative** generated-but-not-yet-
    consumed demand rather than per-window totals, which reduces in closed form to
    `cumulative supply through t + w = max(opening_stock, generated_before(t + w))`. Arm C is
    **retained** and still measured, so one run reports both oracles; the comparator now runs four
    arms at +33% twin cost. `uplift/regret.py::hindsight_min` is a new module-level pure function
    supplying the per-run falsifier, and **Property 80**
    (`tests/uplift/test_hindsight_oracle_admissibility_property.py`) asserts coverage, minimality,
    the non-negativity theorem over `Fraction`, and -- so the theorem cannot be read as a
    tautology -- that a family EXCLUDING the subject can still go negative.

    **`negative_regret_refusal` is RETAINED and not relaxed.** With an oracle that attains the
    service terms' floor by construction it becomes a guard that can only fire on a bug. Removing
    it because the number is now expected to be positive would delete the only thing that would
    say so if it were not.

    **PREDICTION 1 -- ARM C AND ARM A ARE UNPERTURBED, to every digit.** Arm D is constructed
    after arms A, B and C and from arm A's completed trace; each `_make()` builds an independent
    `SupplyChainSimulation(seed=seed)`. So `comparator_headroom_vs_foresight` must read
    **`8.937888952967558`** and `regret_vs_foresight` must read **`-0.8123524459522771`**, both
    exactly. **If either moves, adding arm D perturbed an arm it was supposed to sit beside**, and
    that is a finding about arm independence rather than a licence to read the new numbers.

    **PREDICTION 2 -- `hindsight_attains_zero_unmet` is `True`.** This is D2.5.4's construction
    argument reduced to one boolean. A `False` means the coverage inequality was violated -- a
    coverage hole, an arm pair that did not share a demand path, or a decision cadence wider than
    the window -- and it falsifies the repair rather than merely looking wrong.

    **PREDICTION 3 -- `hindsight_arm_is_pointwise_best` is `True`.** An arm optimal by
    construction must BE the pointwise minimum of the declared family at every replicate. A
    `False` says another arm beat the arm this verdict is read against, on this run's own numbers.

    **PREDICTION 4 -- `status: measured`, and the refusal does NOT fire.** `regret > 0`, so
    `negative_regret_refusal` returns `None`. **This is the prediction that can fail honestly and
    it is why the guard stays**: if the sign is still negative, option (b) did not repair what
    D2.5.3 said it would and the disposition is wrong, not the arm.

    **PREDICTION 5 -- THE MAGNITUDE STRADDLES THE MARGIN, AND THE ARITHMETIC IS SHOWN SO IT CAN
    FAIL.** Derived from D2.5.3's own per-term numbers, not guessed. Arm C leaves 8.2% of demand
    unmet at weight 8.0 per service term, so its two service terms cost `0.082 * 8.0 = 0.656`
    each, which is the `-0.6566` the decomposition reports; the reference arm's are **zero**.
    Backing the rest out of the reported means -- `mean_reference_cost = 2.0850`,
    `mean_foresight_cost = 2.8973`, `spoilage = 0.0592` for all arms -- leaves the reference arm
    holding about `0.73` objective units of `on_hand` against arm C's `0.24`, which is the
    `+0.4980` reported. Arm D attains the service floor like the reference arm, so **the service
    terms cancel in the judged contrast** and the regret is essentially the holding difference:

    ```
    regret(B - D) ~ on_hand_B - on_hand_D  ~ 0.73 - [0.24 .. 0.40]  ~ 0.33 .. 0.49
    ```

    with `delivery_latency` contributing near zero because both arms serve every demand event and
    that KPI accumulates only on fulfilled deliveries. **The committed margin is `0.40`, which
    sits inside that band.** So this run's verdict is genuinely undecided in advance, which is
    what a gate is supposed to look like.

    **PREDICTION 6 -- THE VERDICT IS `material` OR `inconclusive`, AND NOTHING ELSE.**
    `unavailable` is excluded because the margin is committed at `0.40`; `sub-margin` is excluded
    because `insensitive_kpis` is non-empty (`spoilage_rate`, `delivery_latency`) until tasks 12.3
    and 13.3 land. So `classify_regret` returns **`material`** iff `regret >= 0.40` **and**
    `interval_low > 0.40`, else **`inconclusive`**.

    **WHAT EACH LICENSES, PRE-COMMITTED BEFORE THE NUMBER IS KNOWN.** `material` means **Finding 4
    is FALSIFIED** about the right subject, against an oracle that bounds it: task 12 must NOT be
    authored, R5 is re-cut (R5.3, R5.4), and it is reported plainly as a good outcome.
    `inconclusive` licenses proceeding to task 12 on this task's own words that "the repair is to
    the instrument". **Neither reading is preferred here, and the session's leaf count is not a
    reason** -- `material` removes E2c's eleven leaves from the batch, which is the same shape as
    the scheduling temptation task 14 names in its own body.

    **NOT PREDICTED, and must not be inferred:** arm D's absolute `on_hand` figure, the interval's
    width, and whether `spoilage_rate` stays identical across four arms rather than three.

  - **SESSION 9 -- RUN 2 IS IN. ALL SIX PREDICTIONS RESOLVED AND ALL SIX CONFIRMED. THE VERDICT IS
    `material`: FINDING 4 IS FALSIFIED, ABOUT THE RIGHT SUBJECT, AGAINST AN ORACLE THAT BOUNDS IT.
    THIS LEAF IS `[x]`, DISCHARGED ON THE NAMING JOB'S OWN VERDICT.**

    Run `34685048665` (sha `c746463`), `uplift.yml::twin-regret` by the `measure-twin-regret`
    label, **`status: measured`**, **200 of 200** replicates usable, `unusable_seeds: []`.

    | field | measured | prediction |
    |---|---|---|
    | `comparator_headroom_vs_foresight` | `8.937888952967558` | **1: confirmed to every digit** |
    | `regret_vs_foresight` | `-0.8123524459522771` | **1: confirmed to every digit** |
    | `hindsight_attains_zero_unmet` | `True` (**0** unmet of **560,858**) | **2: confirmed** |
    | `reference_attains_zero_unmet` | `True` (**0** unmet) | — |
    | foresight arm's unmet | `46,032` of `560,858` = **8.2%** | matches finding 59 exactly |
    | no-op arm's unmet | `360,858` of `560,858` | — |
    | `hindsight_arm_is_pointwise_best` | `True` | **3: confirmed** |
    | `regret_vs_hindsight_min` | `0.4533668749999997` — **equals `regret`** | **3: confirmed** |
    | `status` | `measured`, refusal did not fire | **4: confirmed** |
    | **`regret` (B − D)** | **`0.4533668749999997`** | **5: confirmed, inside 0.33–0.49** |
    | 95% interval | `[0.4524633333333333, 0.45426833333333333]` | excludes the margin |
    | `comparator_headroom` (A − D) | `10.203608273919835` | — |
    | `margin_committed` | `0.4` | — |
    | **`verdict`** | **`material`** | **6: confirmed, and the arithmetic AGREES** |

    **Prediction 1 confirmed to sixteen significant figures, for the third consecutive session.**
    Adding arm D perturbed neither arm A nor arm C, so `bracketing.upper` needs no correction and
    all three runs remain comparable. **Prediction 5's arithmetic was derived from D2.5.3's own
    per-term numbers before the run and landed inside the predicted band**, which is what makes
    this a measurement rather than a number to interpret.

    **THE PER-TERM ATTRIBUTION IS THE RESULT, and it is unambiguous.** The judged contrast is now
    **entirely `on_hand`**: `dominant_regret_share = 1.0000000000000009`, and every other term is
    **exactly `0.0`**.

    | term | regret (B − D) | regret (B − C), pre-repair |
    |---|---|---|
    | `stockout_rate` | **`0.0`** | `-0.6565601472286673` |
    | `unmet_service` | **`0.0`** | `-0.6565601472286673` |
    | `on_hand` | **`0.4533668750000001`** | `0.4980411141416081` |
    | `spoilage_rate` | `0.0` | `0.0` |
    | `delivery_latency` | **`0.0`** | `0.0027267343634498342` |

    **So finding 60's double-count contributes EXACTLY NOTHING to this verdict, measured rather
    than argued.** D2.5.4 predicted that sentence and the artifact proves it: with arm D and the
    incumbent both at zero unmet demand the service terms cancel, so `material` is not an artefact
    of the 16.0 weighting. The exact zeros on `delivery_latency` and `spoilage_rate` are
    explicable rather than suspicious and they independently confirm arm comparability: both arms
    serve all 560,858 demand events, so the same fulfilment count draws the same travel times,
    and `_spoilage` reads neither inventory nor order size (D3).

    **WHAT THE NUMBER MEANS, in the units D2.5 chose so a supply-chain reader can evaluate it.**
    The incumbent holds `0.7382` objective units of inventory; the hindsight-optimal arm holds
    `0.2849`. That gap alone is `0.4534`, which at `0.08` units per service point is about **5.7
    service-point equivalents** against a pre-registered margin of **5.0**. The incumbent buys its
    perfect service with a 50-100 unit par band that hindsight shows was not needed.

    **EVERY GUARD THIS VERDICT HAD TO CLEAR, checked rather than assumed.** Conflict M's identity
    defect: `regret` `0.4534` and `comparator_headroom` `10.2036` are different subtractions over
    different pairs. Finding 54's oracle defect: `regret >= 0` **and**
    `hindsight_arm_is_pointwise_best` is `True`, so the comparator is the family's minimum at
    every replicate. The interval clause: `[0.45246, 0.45427]` excludes `0.40`. The margin was
    committed in session 7, **before** this run, and re-derived from its rule by
    `policy.py::materiality_margin`. `must_be_below_measured_headroom`: `0.40 < 10.2036`, against
    an independent quantity. And D2.5.4 records the arm as a **conservative** bound, so the true
    regret is at least this — `material` is robust in the safe direction.

    **CONSEQUENCES, AND THEY ARE BINDING.** Task 12's precondition is "checkpoint A has run and
    task 11's verdict is **not** `material`". It **is** `material`. **E2c is therefore NOT
    authorable and tasks 12 and 13 are not authored.** R5 must be **re-cut** (R5.3, R5.4), and
    checkpoint B (task 14) is downstream of E2c and moves with it. **This removes eleven leaves
    from session 9's batch, which was pre-registered above as the cost of this branch and is not a
    reason to reread the number.** Reported plainly: it is a good outcome, and it is what the
    pre-commitment at task 25 binds either way.
  - **FINDING 4 IS SUBSTANTIVELY TRUE, AND THIS TASK STAYS `[x]`.** Task 28.5's split shows R5.3's
    mechanical test fired `material` correctly but **about the wrong quantity**: 85.6% of this
    regret is baseline mis-tuning. The verdict above was correctly recorded and correctly
    discharged, and this does **not** reopen it -- what changed is what the verdict **licenses**,
    recorded at 28.5. Design reasoning: ADR-055 **D2.7**.

- [ ] 12. E2c — structures 1 and 2: non-stationary demand, and capacity that binds
  - **DISPOSITION, 2026-09-11 -- TASKS 12, 13 AND 14 ARE HELD PENDING THE R5 RE-CUT. ELEVEN
    LEAVES, NEITHER TICKED NOR DELETED.** Task 11's verdict is `material`, so E2c is
    non-authorable on this task's own stated precondition and R5 must be re-cut (R5.4). **The
    argument is not restated here:** the design reasoning is ADR-055 **D2.6** and the re-cut
    criteria are in `requirements.md`.
    - **Structures 2, 4 and 5 are recorded DEFERRALS** -- capacity that binds (12.3, 12.4), and
      perishability coupling with substitution (13.3, 13.4). Deferred with the reason recorded,
      which is not the same as dropped (I-7).
    - **Structures 1 and 3 are CONDITIONAL** on the tuned-static comparator arm's
      **information-gap measurement**: non-stationary demand (12.1, 12.2), and correlated lead
      times with observable supplier state (13.1, 13.2). If that measurement finds no information
      gap for an arm to exploit, neither structure unlocks a decision and both join the deferrals.
    - **CONDITION TESTED AND MET, 2026-09-12 -- STRUCTURES 1 AND 3 ARE REINSTATED.** Task 28.5's
      measurement (run `35125443185`, sha `34d861b`) puts the information ceiling **below** the
      committed margin, so the hold above is resolved **by measurement** rather than by argument:
      **12.1, 12.2, 13.1 and 13.2 are back in scope and authorable.** They are **not** ticked --
      reinstated as authorable is not done. Design reasoning: ADR-055 **D2.7**.
      - **Structure 3 is the decisive one.** It is the only reinstated structure that introduces a
        replenishment **DELAY**, and delay is what makes knowing the future worth anything: under
        instantaneous replenishment an arm can order **after** observing demand, which is why the
        ceiling is only `0.0652`.
      - **Structures 2, 4 and 5 stay DEFERRED** (12.3, 12.4, 13.3, 13.4): each unlocks other
        agents rather than this measurement, and none of them introduces a replenishment delay.
    - **Nothing is deleted and nothing is ticked.** A deleted leaf is indistinguishable from a
      discharged one in the census; a held leaf carrying its reason is not.
    - **The measurement that resolves the conditionality is task 28** (arm E's two-term split of
      the regret). Pointer only -- ADR-055 D2.6 carries the argument.
  - Implements the first two of ADR-055's five structures. **Every structure names the agent
    decision it unlocks; nothing is added for realism's sake.**
  - Preconditions: **checkpoint A has run and task 11's verdict is not `material`** — not
    merely "task 11 did not falsify Finding 4", because an unrun task 11 falsifies nothing by
    never having looked (I-7). ADR-055 is committed (8.1); E4a's statistics exist (7.4).

  - [x] 12.1 Structure 1 — non-stationary demand calibrated from the real feed
    - discharge: ci.yml::uplift-verify slow selection (Property 55; Property 93 clauses d-e)
    - **DISCHARGED: run 36860316695 (SYNAPSE CI, sha ec0eb91, 2026-10-01), slow selection `success`, 88 passed / 0 failed** -- Property 55
      4/4 and Property 93 clauses (d) 3/3 and (e) 3/3 PASSED; aggregate `uplift-verify` green.
      Read per test id. Locally: golden SHA-256 digests identical to da46ec5 (measured).
    - **RE-SCOPED 2026-09-29 (session-11 plan, operator-approved).** R5.11 is re-cut by decision
      1=a: the shape is DECLARED in `digital_twin/simulation/policy.yaml` `world.structure_1`,
      flagged `chosen` with research provenance, each profile normalised to mean EXACTLY one
      (Property 91; the reader refuses otherwise) and swept by B-prime's amplitude cells. No real
      feed is admitted (M5 declined). Arrivals come from exact time-rescaling over the
      piecewise-constant intensity (Property 93), so structure 1 changes demand's SHAPE and never
      its whole-week volume; only a declared promotion adds volume. The start weekday is derived
      from the seed. Property 55 (slow) stands as before.
      - Demo: with structure 1 off, KPI vectors for sampled seeds equal HEAD's to every digit.
    - Text below is retained as the record; where it conflicts with the re-scope above, the re-scope governs.
    - Files: `digital_twin/simulation/engine.py`,
      `digital_twin/simulation/policy.yaml`
    - **Path corrected before session 2 could act on it.** This sub-task declared
      `infrastructure/quality/twin-decision-relevance.yaml`, which Conflict A decided against:
      the single committed twin-parameter file is `digital_twin/simulation/policy.yaml` (design
      E2c.2), `policy.py` reads it, and `pin_extractor_truth` (C75) resolves its 13 pins.
      Creating the other file here would fork the twin's parameters across two artifacts.
    - *Unlocks the Demand_Forecaster: forecasting has zero value under stationary demand.*
      `_order_arrival` currently draws
      `self._rng.exponential(1.0 / (order_arrival_rate * demand_mult))` — stationary Poisson.
    - Intensity varies within a simulated day, across days of the simulated week, and rises for
      a configured promotion's duration. The shape is **calibrated from task 7.4's statistics,
      not invented literals**, and the calibrated parameters are **committed to the policy
      file, not embedded in `engine.py`**.
    - _Requirements: 5.8, 5.9, 5.10, 5.11, 5.12_

  - [x] 12.2 Write property test for the demand-intensity shape
    - discharge: ci.yml::uplift-verify slow selection (Property 55)
    - **DISCHARGED: run 36860316695 (SYNAPSE CI, sha ec0eb91, 2026-10-01), slow selection `success`** -- Property 55 4/4 PASSED. Read per
      test id.
    - `# Feature: decision-quality-proof, Property 55: Demand intensity varies by hour, by weekday and under promotion, from the committed policy`
    - File: `digital_twin/tests/test_demand_intensity_shape_property.py`
    - `@pytest.mark.slow`; selected by `ci.yml::uplift-verify`'s slow step (`-m "slow"`,
      `HYPOTHESIS_PROFILE=heavy`, `digital_twin/tests` in the path list).
    - Budget inherited from the profile.
    - _Requirements: 5.8, 5.9, 5.10, 5.11_

  - [ ] 12.3 Structure 2 — a finite rider pool and finite pick stations that queue
    - deferred: structures 2/4/5 deferred by the R5.4 re-cut; none introduces a replenishment delay (ADR-055 D2.7)
    - File: `digital_twin/simulation/engine.py`
    - *Unlocks `routing_navigator` and dispatch prioritisation: with infinite capacity,
      dispatch policy is a no-op.* `git grep
      "simpy.Resource\|simpy.Container\|simpy.Store\|PriorityResource"` across `*.py` returns
      **no match** — there is no contended resource anywhere in the twin today.
    - Model both pools as contended resources and make the delivery wait a **function of the
      queue state** rather than the independent `self._rng.uniform(10.0, 45.0)` draw.
    - Replace the OSRM travel-time claim in **both** the `SupplyChainSimulation` class
      docstring and the `_delivery` docstring with a description of the travel time the code
      actually produces. Do **not** bind the twin to the repository's OSRM container
      (`docker/docker-compose.mumbai.yml::osrm-mumbai`): that would make every twin run a
      category-1 workload under I-0.
    - **Flip `delivery_latency` to `sensitive: true` in `digital_twin/simulation/policy.yaml`
      in this same commit, and move the pin that reads it.** This obligation was unassigned
      until now: `SESSION_PROTOCOL.md` recorded that structures 2 and 4 *earn* the two
      sensitivity flips, but no sub-task instructed the edit, and `policy.py` refuses to
      default a missing key. The flip is what makes task 11's `sub-margin` verdict reachable at
      all, so leaving it implicit leaves the whole R5.35 precedence chain resting on nothing.
      Record the evidence for the flip — the utilisation-wait relationship task 12.4 measures —
      rather than asserting it.
    - **Same-commit coupling.**
      `tests/uplift/test_regret_totality_property.py::test_today_a_sub_margin_regret_cannot_confirm_finding_4`
      pins the *current* insensitivity and **fails the moment this flip lands**, deliberately:
      it exists to force whoever earns the flip to notice that what task 11 may conclude has
      changed. Update it in the same commit and state the new expectation in its docstring.
      This is a **precondition correction, not an assertion weakening** — R2.10 forbids the
      latter, and the distinction is that the subject changed, not the standard.
    - _Requirements: 5.15, 5.16, 5.17, 5.20_

  - [ ] 12.4 Write property test for the utilisation-wait relationship
    - deferred: structures 2/4/5 deferred by the R5.4 re-cut; none introduces a replenishment delay (ADR-055 D2.7)
    - `# Feature: decision-quality-proof, Property 56: Wait time is non-decreasing in utilisation and its increments rise in the declared band`
    - File: `digital_twin/tests/test_utilisation_wait_property.py`
    - The ladder levels and the near-saturation band boundaries are read from the task 8.2
      policy file and are **committed before the run judged against them** — the same deferral
      R5.2 uses. No value is stated in the property.
    - `@pytest.mark.slow`; selected by `ci.yml::uplift-verify`'s slow step.
    - Budget inherited from the profile.
    - _Requirements: 5.15, 5.16, 5.17, 5.18, 5.19_

- [ ] 13. E2c — structures 3, 4 and 5, and the Pareto guard that can cancel the experiment
  - **HELD under the disposition recorded at task 12.** Structure 3 (13.1, 13.2) is CONDITIONAL on
    the tuned-static comparator arm's information-gap measurement; structures 4 and 5 (13.3, 13.4)
    are recorded deferrals. Pointer only -- ADR-055 D2.6 and `requirements.md`'s re-cut carry the
    argument.
  - **STRUCTURE 3 REINSTATED 2026-09-12** by task 28.5's measurement: 13.1 and 13.2 are back in
    scope and authorable (not ticked); 13.3 and 13.4 stay deferred. Pointer only -- task 12's
    disposition block and ADR-055 **D2.7** carry it.

  - [x] 13.1 Structure 3 — correlated lead times and observable supplier state
    - discharge: ci.yml::quality-gates (digital_twin fast tests) plus ci.yml::uplift-verify
    - **DISCHARGED: run 36976629141 (SYNAPSE CI, sha 5eef6ee, 2026-10-02), `quality-gates`
      `success` in 958 s under the measured 25-minute bound, unit step `1610 passed` /0 failed;
      `uplift-verify` aggregate `success`** -- `test_world_structure_property.py` 44/44 fast
      PASSED (Properties 90 and 91, read per test id) and 3/3 slow PASSED; Property 89
      (`test_inventory_position_equivalence_property.py`) 4/4 PASSED in fast shard 1/4.
    - previously: run 36860316695 (sha ec0eb91) -- `quality-gates` CANCELLED at its 15-minute
      bound inside `test_world_structure_property.py` (6 fast tests PASSED, the rest unread).
    - previously: run 36827018572 (sha 1ebb93e) -- slow selection `success` incl. Property 90's
      slow clauses; Property 89 PASSED in fast shard 1/4; `quality-gates` CANCELLED at step 7.
    - **RE-SCOPED 2026-09-29 (session-11 plan, operator-approved).** The delay lives on the
      ORDER-PLACEMENT path every measured arm uses, not in `_restock` (finding 66). Obligations:
      - `SupplyChainSimulation.place_order(sku, qty)` schedules arrival at the lead-time path's
        arrival time; with structure 3 off it calls `add_stock` synchronously and schedules
        nothing.
      - One lead-time path per supplier -- daily AR(1) on the log scale, coupled to the DECLARED
        demand intensity at placement, times the shock multiplier, non-crossing by running
        maximum -- drawn once per seed from the `restock` substream, identical for every arm
        (common random numbers) and readable by the hindsight arm.
      - `Observation` gains `on_order`, `supplier_lead_time_history` (arrived orders only),
        `demand_to_date`, `sku_supplier` and `start_weekday`, each defaulting to empty/None.
      - `Par_Level_Reorder` orders on inventory position (decision Q1=a, edited in its owning
        spec's file; finding 67).
      - Values live in `world.structure_3`, flagged `chosen`. Properties 89, 90 and 91.
      - Demo: with structure 3 off, KPI vectors for sampled seeds equal HEAD's to every digit.
    - **FINDING 66 (session-11 review, read not measured unless stated).** Every measured arm
      restocks through the instantaneous `add_stock` (engine.py:415) with the endogenous loop
      off (harness.py:214); `_lead_time_mult` is read only inside that loop (engine.py:575), so
      the adversarial scenarios' lead-time shocks reach no measured path, and design E2c.3 put
      structure 3 in the same switched-off loop. The engine line numbers are the review
      revision's; wave 1's engine edits moved them (`add_stock` now :487, the `_restock` read
      now :814; read 2026-09-29).
    - **FINDING 67 (session-11 review, read not measured unless stated).**
      `Par_Level_Reorder.decide` reorders from on-hand stock only and `Observation` has no
      on-order field, so under any delay every `(s, S)` arm over-orders the pipeline.
    - **FINDING 75 (session-11 review, read not measured unless stated).** At the 24 h horizon
      the daily AR(1) coefficient is inert -- a replicate spans one simulated day, so each
      supplier draws ONE day state; the within-day persistence it creates is what makes realised
      history informative. Declared primary lead times stay 4/6/8 h because a once-daily 13 h
      mean would put the slowest supplier's first arrival past half the horizon, an initial
      transient no policy can influence (derived); the high cell (x1.5 -> 6/9/12 h) reaches the
      once-daily band. Research provenance: the session-11 research record in
      `SESSION_PROTOCOL.md`'s progress ledger.
    - **FINDING 78 (read, not measured).** Non-crossing arrivals hold at a constant shock
      multiplier only; a mid-run `inject_shock` changes the multiplier and can reorder arrivals
      (only by LOWERING it; a mid-run `set_policy(lead_time_mult=...)` is the same path).
      Documented in `lead_time.py`, not repaired, because repairing it would make arrivals
      depend on order history (breaking common random numbers).
    - Text below is retained as the record; where it conflicts with the re-scope above, the re-scope governs.
    - Files: `digital_twin/simulation/engine.py`, `digital_twin/world/runtime.py`
    - *Unlocks `supplier_trust` and `inventory_sentinel` safety-stock decisions: under i.i.d.
      lead times a static safety stock is optimal.* `_restock` currently draws
      `self._rng.uniform(30.0, 120.0) * lead_time_mult` — i.i.d. and uncorrelated with demand.
    - Correlate lead time with concurrent demand; auto-correlate across consecutive simulated
      days; attribute each restock to a **named supplier** and expose that supplier's realised
      lead-time history in the `Observation` presented to **every arm**, so `supplier_trust`'s
      reliability scoring has an observable subject.
    - _Requirements: 5.21, 5.22, 5.23_

  - [x] 13.2 Write property test for lead-time correlation and supplier attribution
    - discharge: ci.yml::quality-gates (fast clauses) plus ci.yml::uplift-verify slow selection
    - **DISCHARGED: run 36976629141 (SYNAPSE CI, sha 5eef6ee, 2026-10-02), `quality-gates`
      `success` and the slow selection `success` (85 passed, 0 failed)** -- Property 57 7/7 fast
      and 6/6 slow PASSED, read per test id.
    - previously: run 36860316695 (sha ec0eb91) -- every Property 57 test id PASSED, but
      `quality-gates` was cancelled at its 15-minute bound before concluding.
    - `# Feature: decision-quality-proof, Property 57: Lead time is demand-correlated, day-autocorrelated and supplier-attributed`
    - File: `digital_twin/tests/test_lead_time_correlation_property.py`
    - `@pytest.mark.slow`; selected by `ci.yml::uplift-verify`'s slow step.
    - Budget inherited from the profile.
    - _Requirements: 5.21, 5.22, 5.23_

  - [ ] 13.3 Structures 4 and 5 — perishability coupling and substitution
    - deferred: structures 2/4/5 deferred by the R5.4 re-cut; none introduces a replenishment delay (ADR-055 D2.7)
    - File: `digital_twin/simulation/engine.py`
    - *Unlocks `freshness_guardian` and `pricing_oracle`, and creates the multi-objective
      tension.* `_spoilage` currently applies `decay_rate = 0.01 * spoilage_rate_multiplier`
      against a fixed `0.3` threshold with freshness keys frozen at `start()`, reading neither
      inventory nor order size.
    - Make spoilage a function of **age-at-arrival** and of **order size**, so bulk ordering
      raises spoilage. When a demand event names a SKU whose stock is zero, divert the
      **substitution fraction committed in the task 8.2 policy file** to that SKU's declared
      substitutes, giving `pricing_oracle`'s cross-SKU pricing and `freshness_guardian`'s
      markdown decisions a channel to act on.
    - State `spoilage_rate`'s change of meaning in ADR-055 rather than absorbing it (8.1
      already records the obligation): `orders_spoiled` increments per SKU per tick, so the
      ratio is a tick count, not a spoiled-units fraction.
    - **Flip `spoilage_rate` to `sensitive: true` in `digital_twin/simulation/policy.yaml` in
      this same commit**, on the same reasoning as task 12.3's flip of `delivery_latency`, and
      with the same coupling to
      `tests/uplift/test_regret_totality_property.py::test_today_a_sub_margin_regret_cannot_confirm_finding_4`.
      With both flips landed, that test's premise is spent and its replacement states the new
      one. Record what makes `spoilage_rate` sensitive — that spoilage now reads age-at-arrival
      and order size — rather than asserting the flag.
    - _Requirements: 5.25, 5.26, 5.27_

  - [ ] 13.4 Write property test for spoilage coupling and the substitution channel
    - deferred: structures 2/4/5 deferred by the R5.4 re-cut; none introduces a replenishment delay (ADR-055 D2.7)
    - `# Feature: decision-quality-proof, Property 58: Spoilage rises with age and order size, and a stockout diverts the declared substitution fraction`
    - File: `digital_twin/tests/test_spoilage_substitution_property.py`
    - `@pytest.mark.slow`; selected by `ci.yml::uplift-verify`'s slow step.
    - Budget inherited from the profile.
    - _Requirements: 5.25, 5.26, 5.27_

  - [ ] 13.5 Implement the four single-objective policies and interval-aware Pareto dominance
    - deferred: superseded by R5.45 (conflict R resolved by supersession): checkpoint B-prime tests the information ceiling, not Pareto membership (task 14)
    - Files: `uplift/single_objective_arms.py` (new), `uplift/pareto.py` (new)
    - The four policies: minimise `stockout_rate`; minimise `spoilage_rate`; minimise the
      R5.40 on-hand measure; minimise `avg_delivery_time_min`. (R5.28 as originally written
      named "minimise holding cost", which exists nowhere in the tree, and "maximise SLA",
      which is not a `KpiVector` field — hence the R5.40 term from task 9.3.)
    - Dominance is **interval-aware**: one policy dominates another only if it is no worse on
      every KPI named in the R5.33 objective and strictly better on at least one **with their
      reported intervals disjoint**. Evaluate the four **together with the reference policy set
      declared in ADR-055** — the Pareto frontier of a finite non-empty set is non-empty, so
      evaluating only the four makes R5.28 unsatisfiable by construction.
    - The Baseline_Policy suite itself (`Par_Level_Reorder`, `Static_Pricing`,
      `Greedy_Routing`, `No_Op_Disruption`) is owned by
      `.kiro/specs/decision-integrity-uplift-proof/` and is a **precondition**, not a
      deliverable here.
    - _Requirements: 5.28, 5.29_

  - [ ] 13.6 Write property test for interval-aware Pareto dominance
    - deferred: superseded by R5.45 (conflict R resolved by supersession): checkpoint B-prime tests the information ceiling, not Pareto membership (task 14)
    - `# Feature: decision-quality-proof, Property 59: Interval-aware Pareto dominance is correct and excludes the single-objective set`
    - File: `tests/uplift/test_pareto_dominance_property.py`
    - Budget inherited from the root `conftest.py` profile.
    - Locus: `ci.yml::uplift-verify` fast step.
    - _Requirements: 5.28, 5.29_

  - [x] 13.7 Wire E2c's comparative measurements into CI
    - discharge: uplift.yml::twin-regret (the B-prime matrix, all eight cells) plus ci.yml::uplift-verify fast shard 2/4 (Property 81), fast shard 1/4 and the slow selection (Property 96)
    - **DISCHARGED: Uplift Proof run 36860454801 (sha ec0eb91, 2026-10-01), all eight `twin-regret` cells `success`, split admissible with
      residual 0.0 in each; run 36860316695 (SYNAPSE CI, sha ec0eb91, 2026-10-01): Property 81 79/79 PASSED (shard 2/4), Property 96 3/3
      slow PASSED, its fast clauses in shard 1/4 (job `success`; not read per test id).** The
      discharge line is corrected in the same edit: Property 96's file
      (`test_comparator_under_delay_property.py`) was never in shard 2/4's `test_[p-z]*` glob.
    - **FINDING 80 (measured 2026-10-01; cause inferred).** The repository is PRIVATE (API:
      `visibility: private`; it was public at creation, PublicEvent 2026-04-06), so
      `ubuntu-latest` is GitHub's private standard runner -- 2 vCPU / 8 GB against 4 vCPU / 16 GB
      for public repositories (GitHub's runner reference). Every pre-existing test file ran ~1.35x
      slower than at da46ec5, and the two files that drive the consensus arm's 4-worker
      Monte-Carlo pool ran 3.3x slower with no code change on their path (null result, read):
      halved cores predict exactly that split. Consequences: `quality-gates` was cancelled at
      its 15-minute bound, shard 2/4 sat at 88% and the slow selection at 84% of theirs; all
      three bounds are raised from the measurement in `ci.yml`. And Actions minutes are now
      METERED against the account's allowance (~1,031 billable minutes on 2026-10-01 alone,
      estimated from job durations), so `execution-routing.md`'s 'free and unmetered' premise
      is false while the repository is private -- an I-1 question for the operator.
      - **RESOLVED 2026-10-02 (measured).**
        - The operator made the repository public again after a history secrets audit: 132 remote
          refs, 439 commits and 527,987 added lines scanned; 0 high-confidence hits;
          56 low-confidence, all development defaults; `.env.cloud` never committed.
        - The API reads `visibility: public` (re-read 2026-10-11), so `ubuntu-latest` is the
          4 vCPU / 16 GB public runner again and Actions minutes are unmetered.
    - **RE-SCOPED 2026-09-29 (session-11 plan, operator-approved).** Wire the B-prime factorial:
      `uplift.yml::twin-regret` becomes a matrix over the eight `world.cells`, one artifact per
      cell, under `set -o pipefail`.
      - Six arms: A no-op; B incumbent; C retired foresight, routed through `place_order`; D
        hindsight, generalised to read the lead-time path; E tuned static, RE-DERIVED per cell
        (grid by committed rule from lead-time-plus-review demand, incumbent included,
        deterministic local refinement, split refused on a search-box boundary or on
        non-convergence); O structure-aware base-stock (16.1).
      - Report B - D = (B - E) + (E - O) + (O - D), exact over `Fraction`, each term with its
        interval (R5.46).
      - Add a label-triggered `uplift-cost-probe` job that measures seconds per consensus
        decision by tier (finding 70).
      - Declarations and `gate_surface --write` land in the same commit.
      - The four measurements named below are superseded: R5.13 is the primary cell's split;
        R5.18/R5.19 stay deferred with structure 2; R5.24 is judged on the scalar objective
        (O vs E); R5.28 is superseded by R5.45.
    - Text below is retained as the record; where it conflicts with the re-scope above, the re-scope governs.
    - Files: `.github/workflows/uplift.yml`,
      `infrastructure/quality/blocking-steps.yaml`
    - Four measurements, each a category-4 workload and each CI-only (R5.32): `(s, S)` regret
      on the **non-stationary** twin exceeding the R5.2 margin with its interval excluding it
      (R5.13), and its converse — a regret that is not strictly positive is reported as
      *non-stationarity too weak to make forecasting pay* (R5.14); the utilisation ladder's
      mean wait times (R5.18, R5.19); the supplier-aware versus supplier-blind comparison on
      the same replicate seeds, better on every objective KPI with intervals disjoint on at
      least one (R5.24); and the Pareto evaluation of task 13.5 (R5.28).
    - Declare every new step in `blocking-steps.yaml` in the same commit as the step names.
    - _Requirements: 5.13, 5.14, 5.18, 5.19, 5.24, 5.28, 5.32_

- [x] 14. Checkpoint — is consensus provably unnecessary?
  - discharge: uplift.yml::twin-regret (the B-prime factorial wired by task 13.7)
  - **DISCHARGED -- CHECKPOINT B-PRIME PASSES: `room_to_win` in the primary cell.**
    Uplift Proof run 36860454801 (sha ec0eb91, 2026-10-01): all eight `twin-regret` cells `success`, 200 usable replicates each, no refused
    search, split or recheck. Read per artifact field.
    - **Binding (primary; structures 1 and 3 on).** Information ceiling E - D = `0.62953`, interval
      `[0.59583, 0.66606]`; in-sample `[0.59486, 0.66380]`. Both lie wholly above the committed
      `0.40` margin, so `room_to_win` binds under the rule committed before the label. E3/E5
      proceed in session 2; they are NOT deferred.
    - P1 PASS (off_off reproduces every committed digit, the four 1e-9 clauses exactly). P2 PASS
      (s3_only ceiling low `0.23224` > `0.06524`). P3 PASS (s1_only ceiling high `0.05894` <
      `0.40`). P4 PASS (primary `0.62953` >= s3_only `0.24847`).
    - **P5 FAILED as pre-registered, on one clause in three descriptive cells, and is recorded as
      failed, not reinterpreted (finding 79).** `hindsight_arm_is_pointwise_best` is false in
      s3_only, s1_only and amplitude_quarter. Every other P5 clause holds in all seven
      structure-on cells (split admissible, residual 0.0, hindsight unmet pointwise least,
      D <= O <= E in mean). The binding cell satisfies all of P5.
    - Descriptive cells (cannot be promoted): amplitude_half `room_to_win` [0.4027, 0.4472];
      lead_time_high `room_to_win` [0.6493, 0.7080]; lead_time_low straddles [0.4004, 0.4607];
      amplitude_quarter no room [0.3126, 0.3482]; s3_only no room [0.2322, 0.2662]; s1_only no
      room [0.0481, 0.0589]; off_off no room [0.0157, 0.0186].
    - Cost probe run `36860581054` (finding 70's measurement): a Tier-4 consensus decision costs
      `25.9 s` mean, Tier-2 `0.047 s`; projected `518.6` core-hours at `MIN_SCENARIOS` (1000
      replicates x 4 scenarios). That is the E5 budget session 2 plans against.
    - Canonical design record: ADR-055 **D2.9**.
  - **FINDING 79 (measured, run 36860454801).** Arm D is unmet-pointwise-least in every cell but
    NOT cost-pointwise-least in three: in s3_only, s1_only and amplitude_quarter some replicate's
    minimum weighted cost belongs to another arm, so `mean_hindsight_min_cost` sits below
    `mean_hindsight_cost` by `1.78e-4`, `1.98e-4` and `2.95e-5`. D2.5.4's 'optimal by
    construction' holds for unmet demand, not for the weighted objective (D does not minimise
    the on-hand and latency terms). Direction: E - D UNDERSTATES the ceiling against the
    pointwise minimum, so every ceiling read from D is conservative for `room_to_win`, and the
    gap is three orders below every margin P2/P3 were judged against, so neither flips. Not
    repaired here: restate D's claim as 'unmet-pointwise-least' (true in all eight cells) or
    make D cost-optimal -- a session-2 design decision, owed before E3 cites D as a bound.
  - Re-pointed 2026-09-29; formerly uplift.yml, task 13.7's E2c measurement steps (checkpoint B).
  - **RE-SCOPED 2026-09-29 (session-11 plan, operator-approved).** CHECKPOINT B-PRIME: R5.45
    applied to ONE pre-registered primary cell (`world.primary_cell`).
    - PASS iff the information-ceiling interval (E - D) lies entirely above the committed `0.40`
      margin.
    - Below it, or straddling it: record "no room to win at the declared structure", defer
      E3/E5 BY MEASUREMENT, and run only task 25's null write-up and 24.2's regeneration.
    - The seven other cells are descriptive and cannot be promoted by a session; only a recorded
      operator decision before any E5 run can promote one.
    - Conflict R is resolved by supersession: R5.28/R5.29 are replaced by R5.45.
    - Predictions P1-P5 are written into THIS body before the label is added.
  - **PRE-REGISTRATION (written before the B-prime label)**
    - Committed in the same commit as the matrix that measures it, BEFORE the
      `measure-twin-regret` label is added; git history is the evidence. Every number below is
      read from run `35125443185`'s own artifact (sha `34d861b`) or derived from it by stated
      arithmetic. Arms: A no-op, B incumbent, C retired foresight, D hindsight, E tuned static,
      O structure-aware.
    - **P1 -- the off_off cell reproduces the unmodified twin, repriced once (finding 65).** B and D
      leave zero unmet demand in that run, so the zeroed `stockout_rate` weight leaves them alone:
      `mean_reference_cost` = `2.0849871282327`, `mean_hindsight_cost` = `1.6316202532327002`,
      `regret` = `0.4533668749999997` with interval `[0.4524633333333333,
      0.45426833333333333]`, all to every digit. A and C leave demand unmet, so each falls by
      exactly 8 x its mean `stockout_rate` (1e-9 relative): `mean_noop_cost` ~
      `6.688922379147906` (11.835228527152536 - 5.14630614800463) and `mean_foresight_cost` ~
      `2.2407794269563097` (2.897339574184977 - 0.6565601472286673), so
      `comparator_headroom_vs_foresight` ~ `4.448142952191596` and `comparator_headroom` ~
      `5.057302125915205`. A miss on B or D means the engine or an arm moved: a finding about
      arm independence, not a licence to read the other cells.
    - **P2 -- a replenishment delay alone opens the ceiling.** In `s3_only`,
      `information_ceiling_interval.low` > `0.06524434327342887` (finding 63's ceiling).
    - **P3 -- non-stationarity alone does not.** In `s1_only`, `information_ceiling_interval.high`
      < the committed `0.40` margin: with instantaneous replenishment an arm can order after it
      observes demand, so forecasting buys only within-cadence cover (ADR-055 D2.7's mechanism).
    - **P4 -- the two structures compound.** The primary cell's `information_ceiling` point >=
      the `s3_only` cell's.
    - **P5 -- the instrument holds in every cell with a structure on.** `split_admissible` true,
      `|split_residual_float|` <= 1e-12, `hindsight_unmet_pointwise_least` true,
      `hindsight_arm_is_pointwise_best` true, and in mean D <= O <= E. A cell where O > E means
      arm O is not adequate as E3's positive-control arm; E3 stops until it is repaired.
    - **Handling rules, committed now.** A refused search or split in a cell makes that cell's
      `room_to_win` `unavailable`; for the primary cell that is NOT a verdict -- the defect is
      repaired and the factorial re-run, and no other cell is promoted. `room_to_win` binds only
      when BOTH the out-of-sample and the in-sample ceiling intervals lie wholly above 0.40.
    - **NOT PREDICTED, and must not be inferred:** whether the primary cell clears 0.40 (the
      verdict itself); E's selected levels; O - D's magnitude; any interval width.
  - Text below is retained as the record; where it conflicts with the re-scope above, the re-scope governs.
  - Ensure all tests pass, ask the user if questions arise.
  - **HELD under the disposition recorded at task 12: this checkpoint is downstream of E2c and
    moves with it.**
  - **The measurement that resolves this checkpoint's conditionality is task 28** (arm E's
    two-term split of the regret). Pointer only -- ADR-055 D2.6 carries the argument.
  - **CHECKPOINT B'S CONDITIONALITY IS LIKEWISE RESOLVED, 2026-09-12** by task 28.5's measurement:
    E2c is authorable again, so this checkpoint moves with it rather than waiting on a condition.
    **CONFLICT R below (R5.28's unsatisfiability) is untouched by this measurement and still
    stands** -- nothing in the reinstatement repairs it.
  - **CONFLICT R, RAISED 2026-09-11 -- R5.28 IS UNSATISFIABLE AS WRITTEN, AND R5.29 THEREFORE
    MAKES THIS CHECKPOINT A PROJECT-CANCELLATION TRIPWIRE THAT IS GUARANTEED TO FIRE. SURFACED,
    NOT RESOLVED.**

    R5.28 requires the Pareto-optimal subset to **exclude all four** single-objective policies.
    But a **unique minimiser of a coordinate can never be dominated**: domination requires being
    no worse on every KPI in the objective and strictly better on at least one, and nothing can be
    strictly better on a coordinate than that coordinate's unique minimiser. "Minimise on-hand
    inventory" has a **trivially attainable unique minimum -- hold none.** So that policy is
    non-dominated **by construction**, R5.28 can never be satisfied, and R5.29 then **cancels E3
    and declares SYNAPSE's central claim false on a theorem** rather than on a measurement.
    - **Interval-aware dominance makes it strictly worse, not better.** Requiring disjoint
      intervals only shrinks the dominance relation, which can only enlarge the non-dominated
      set. Task 13.5's interval clause cannot rescue R5.28; it widens the hole.
    - **This body already names the scheduling temptation** -- firing deletes E3's twenty-one
      leaves, the single largest schedule saving left in the plan. A tripwire that is **guaranteed
      to fire** sitting next to that saving is the most dangerous shape in this spec, because the
      cancellation would arrive looking like a measurement.
    - **The costed repair: judge scalar-objective optimality against the committed R5.33
      weights**, instead of coordinate-wise Pareto membership. That is the question R5.28 is
      reaching for -- whether a single-objective policy beats consensus on the objective the
      project actually committed to -- and it admits a real answer in both directions.
    - **It would also decouple checkpoint B from E2c entirely**, which is what makes it cheap: the
      scalar comparison runs on the **unmodified** twin with arms that **already exist**, so it
      does not wait on the eleven held leaves above.
    - **Not resolved here.** R5.28 and R5.29 are requirement text and belong to `requirements.md`'s
      re-cut. This body records the defect and the costed repair so neither is re-derived.
  - **PRECONDITION ADDED IN SESSION 9, AND IT IS A SEQUENCING DECISION RATHER THAN A
    MEASUREMENT ONE. This checkpoint MUST NOT RUN until finding 60's double-count is
    dispositioned.**

    Task 13.5 defines dominance over "every KPI named in the R5.33 objective". Finding 60
    establishes that **two of those five are one quantity** on the path `_measure` uses —
    `SimulationMetrics.fill_rate` is the exact complement of `stockout_rate` by construction, so
    `unmet_service` and `stockout_rate` are the same number, each weighted `8.0`. The objective
    therefore has **four effective dimensions with one double-weighted**, not five independent
    ones. **A Pareto verdict computed over it is a verdict about a different objective than R5.28
    names** — which is conflict M's shape a third time: a gate answering correctly about the
    wrong subject. Canonical record: ADR-055 **D2.5.3**.

    **This is NOT a prediction about which way the verdict would go, and it must not become
    one.** Dimensionality changes what dominance means in both directions, and interval widths
    decide it — those are unmeasured. Whoever runs this checkpoint records the verdict the
    instrument produces, after the objective it is computed over is the one the requirement
    names.

  - **AND THE SCHEDULING TEMPTATION IS NAMED HERE SO IT CANNOT OPERATE SILENTLY.** This
    checkpoint firing would delete E3's twenty-one leaves, which makes it the single largest
    schedule saving available in the remaining plan. **It would also mean any single-objective
    policy is Pareto-optimal — consensus is provably unnecessary — and SYNAPSE's central
    claim is FALSE.** Those are the same event. **Preferring the cancellation because it is
    faster is preferring the project to fail**, and a session that reaches this checkpoint under
    schedule pressure should read this paragraph before reading the numbers. The pre-commitment
    at task 25 binds here too: a result is reported as it comes.
  - **Decision point with a stop condition.** If **any** single-objective policy is
    Pareto-optimal on the modified twin under R5.29's interval-aware dominance, then the
    consensus experiment is reported as **having no room to win and must NOT be run**. A
    Pareto-optimal single-objective policy is a proof that consensus is unnecessary. Do not
    proceed to E3 in that case; report the finding and re-scope.
  - Also review before proceeding: every PRESERVE-list expectation from task 9.7 still holds
    or has a stated new expectation (R5.31); ADR-055's falsifiable claim (R5.6) — that a
    base-stock `(s, S)` policy is now measurably sub-optimal on this twin — is supported by
    task 13.7's regret measurement; and every threshold committed in tasks 8.2, 10.4, 12.x and
    13.x has a `ratchets.json` entry whose extractor was verified **by running it**.

### Phase 3 — E3: the controlled experiment (R6, R7)

- [ ] 15. E3 — the interval, the schema that carries it, and the explicit comparator
  - Implements **AD-15** and **AD-16**. R6.1, R6.2 and R7.14 are each judged on a 95% interval,
    and **no interval exists anywhere in `uplift/`**: a grep for
    `bootstrap|confidence_interval|ci_low|ci_high|percentile(` returns no match, and
    `tests/uplift/test_uplift_null_arm_property.py:67` states outright that "no interval is
    estimated here at all". Three criteria are therefore judged on a quantity nothing produces.
  - **AD-15 is affordable for exactly one reason:** `arm_aggregates_digest` is SHA-256 over
    `canonical_arm_aggregates`, which serialises **only** the `ArmAggregate` sequence, so an
    interval block leaves the digest byte-identical and predecessor Property 15 (cross-process
    byte identity, R6.11) does not move. That is what makes this a tractable schema change on an
    `extra="forbid"`, `frozen=True` model rather than a chain-rewrite-shaped one.
  - **AD-16 changes reachability, not behaviour.** `_resolve_baseline_arms` keeps its pooling
    semantics; what changes is that pooling must be asked for. `cli.py::main` never passes
    `baseline_arm=` today, so R6.1's premise — two identical policies compared — fails before the
    run starts: a `Par_Level_Reorder` copy of the consensus arm is still compared against a pool
    of four.

  - [x] 15.1 Add the versioned interval block to `UpliftArtifact`
    - discharge: ci.yml::uplift-verify fast shard 1/4 (Property 82) and fast shard 2/4
      (purpose-achievement-audit Property 14, the canonical-roundtrip file)
    - **DISCHARGED: run 40086235858 (SYNAPSE CI, sha d8aafe6, 2026-10-24),
      fast shards 1/4 and 2/4 `success`; the aggregate `uplift-verify` `success`.**
      Read per test id, 0 failed:
      Property 82's file 21 PASSED (shard 1); the canonical round-trip file 11 PASSED
      (shard 2).
    - previously: last-checked run 38298457507 (sha ecf517b) -- pre-change.
    - **AUTHORED, SESSION 12.** `UpliftArtifact` is schema version 2.
      - New fields: `ArtifactInterval` (the seven `Interval` fields; admissibility is
        delegated to `Interval`), `headline_verdict`, `materiality_margin`, `comparator`
        and `run_incomplete`. `UpliftProvenance.arm_roles` is required.
      - The headline is pinned to `interval.point`, and the stored verdict is
        re-derived; a verdict that contradicts it is refused.
    - **Deviation, stricter.** Version 1 is REFUSED, not accepted with `interval:
      null` as this body and AD-15 point 2 say. No committed v1 artifact exists
      (measured: no tracked JSON carries `headline_uplift`). A v1 headline was a
      fill-rate percentage, so reading it beside a v2 cost is the unit confusion v2
      exists to remove.
    - **FINDING 98 (read; repaired in the same change).**
      - `uplift_truth._provenance_reasons` built an `UpliftProvenance` without
        `arm_roles`, so every attributed `admit()` would have raised. Three agents
        found it independently; it is the translator coupling 3 names.
      - It now adopts the artifact's roles and compares the arm sets directly.
    - Files: `uplift/harness.py`,
      `tests/uplift/test_uplift_artifact_canonical_roundtrip_property.py`, every committed
      artifact fixture under `tests/uplift/`
    - Frozen `ArtifactInterval` (`method`, `alpha`, `resamples`, `seed`, `low`, `high`, `point`)
      plus a top-level `schema_version: int`, `extra="forbid"` preserved on both. `point` equals
      `headline_uplift` and is **pinned against it**, not computed twice.
    - `from_canonical_json` accepts `schema_version: 1` payloads with `interval: null` and
      refuses to report them proof-grade for the interval clause; `schema_version: 2` requires
      the block for a completed powered run. `unavailable_reasons` gains one entry naming the
      absence, so an artifact can state honestly that its interval could not be estimated (I-7).
    - **Same-commit coupling.** The round-trip property's expected key set and every fixture's
      `schema_version` move with the model, because that property enumerates rejection cases
      including "an unknown fidelity field" and "a restated `arm_aggregates_digest`" — an
      unknown key inside `interval` must become a *rejection*, which makes the property more
      discriminating, not less. Wide but shallow; this is AD-15's stated price for putting the
      interval inside the byte-pinned model rather than in a second file nobody keeps in sync.
    - _Requirements: 6.13, 7.14, 7.17_

  - [x] 15.2 Implement the interval estimator and read `alpha` from the contract
    - discharge: ci.yml::uplift-verify fast shard 1/4 (Properties 82 and 94)
    - **DISCHARGED: run 40086235858 (SYNAPSE CI, sha d8aafe6, 2026-10-24),
      fast shard 1/4 `success`; the aggregate `uplift-verify` `success`.**
      Read per test id, 0 failed:
      Property 82's file 21 PASSED, Property 94's 8, and the carried estimator file
      (Property 60) 20.
    - previously: last-checked run 38298457507 (sha ecf517b) -- pre-change.
    - **CALL-SITE HALF AUTHORED, SESSION 12.** `assemble_uplift_result` estimates the
      contract's `1 - alpha` interval on the seed-paired objective difference and
      sets the headline from its point. `alpha` and the resample count are read from
      the contract.
    - **FINDING 96 (read; falsified by construction; repaired).**
      - The headline interval was estimated over the surviving replicates of an
        INCOMPLETE contrast, so `verdict: win` could stand beside `incomplete:
        true`. That re-admits, through the headline, the self-selected sample R2.5
        refuses per scenario.
      - Measured with a `.tmp` probe: one complete-win scenario plus one
        baseline-failed scenario read `win` under the old rule.
      - An incomplete contrast now records no interval, no verdict and the sentinel.
        decision-integrity Property 19's file asserts it, and the same probe shows
        that assertion failing on the old rule.
    - Files: `uplift/interval.py` (new), `uplift/harness.py` (the `assemble_uplift_result` call
      site)
    - `alpha` is **read** from `uplift/metric_contract.yaml` (a committed `0.05`), never inlined
      — the `95%` in R6.1 and R6.2 is `1 - alpha` from that contract and is not an invented
      number (AD-13). The resampling `seed` is recorded so the interval replays.
    - **HALF LANDED EARLY, IN SESSION 2p. LEFT OPEN ON PURPOSE — read this before authoring.**
      The estimator exists and is executed; the wiring does not and cannot yet. Left `[ ]`
      rather than `[~]` because the owed half is *authoring blocked on task 15.1*, not a proof
      owed by a CI job, and a `discharge:` line naming a job would be false — it would also make
      the census stop offering this as authorable work, which is exactly what session 3 needs
      it to do.
      - **Landed and executed:** `uplift/interval.py` — `paired_difference_interval`,
        `headline_interval` (E3.1's declared name, a thin alias), a frozen `Interval` carrying
        the seven fields `ArtifactInterval` declares, `contract_alpha`, and `resamples_for`.
        `tests/uplift/test_interval_estimation_property.py` (task 15.3) is **20 tests passing at
        both `dev` and `heavy`**. `uplift/regret.py::_measure` is the first consumer.
      - **Still owed here:** the `uplift/harness.py::assemble_uplift_result` call site, which
        needs task **15.1**'s `ArtifactInterval` and `schema_version` to exist first.
      - **Three deviations from the design, all recorded in design.md E3.1 rather than absorbed:**
        the return type is `uplift.interval.Interval` and not `ArtifactInterval` (importing
        `harness.py` would drag the twin and numpy into `regret.py`'s light import path);
        `alpha` is read with `yaml` and not through `uplift.contract.load_contract` (which
        imports `scipy`, absent from `uplift.yml::twin-regret`'s install closure — the two
        readers are pinned together by a test); and **the design's order-invariance mechanism
        was wrong** and is corrected there.
      - **Why it came forward:** see task 11's third conflict. Without an interval,
        `classify_regret` reached `material` on a point estimate, and `material` stops the spec.
    - _Requirements: 6.13, 7.14_

  - [x] 15.3 Write property test for the interval estimator
    - `# Feature: decision-quality-proof, Property 60: The interval is estimated at 1 - alpha, brackets the point estimate and is order-invariant`
    - File: `tests/uplift/test_interval_estimation_property.py`
    - **20 tests passing**, executed at `HYPOTHESIS_PROFILE=dev` **and re-verified at `heavy`**.
      Not slow-marked (pure arithmetic over stdlib `random`; locus `ci.yml::uplift-verify` fast
      step). Landed early with 15.2's estimator half; ticked because it is both authored and
      executed, not because the estimator exists.
    - All three declared clauses are asserted, and the third found a design defect: E3.1 claimed
      sorting the resample statistics gives input-order invariance, which it does not — the
      seeded index stream is fixed, so a permutation changes which values each resample draws.
      The subject sorts the paired differences *before* resampling and the statistics *after*;
      design.md E3.1 now records the correction.
    - Bracketing is asserted **unconditionally**, with no tolerated-exception disjunct: the
      percentile bootstrap of a mean does not guarantee it as a theorem, so a counterexample
      would be a finding about the estimator (R2.10). The refusal path is proven separately by
      constructing an inadmissible `Interval` directly, because "no generated example triggered
      it" is not evidence that a guard works.
    - Carries the **two-reader agreement test** that stops `contract_alpha` drifting from
      `MetricContract.alpha`. It runs here rather than in `twin-regret` because `scipy` is
      present in this job's closure and absent from that one — which is the whole reason the
      narrow read exists.
    - **A lesson worth carrying: `dev` passed and `heavy` failed.** The degenerate-sample test
      asserted `point == value` exactly; `fmean` of `n` copies of a value is one ulp off at
      `value=4.413920275115946e-253, count=5`. Fixed the **precondition** (closeness for
      point-vs-value, exact equality retained for `low == high == point`), not the assertion,
      and did not touch the subject. **A `dev`-profile green is ten examples of evidence.**
    - Budget inherited from the root `conftest.py` profile via `HYPOTHESIS_PROFILE`.
    - Locus: `ci.yml::uplift-verify` fast step.
    - _Requirements: 6.13, 7.14_

  - [x] 15.4 Write property test for the interval-carrying artifact's canonical form
    - discharge: ci.yml::uplift-verify fast shard 1/4
    - **DISCHARGED: run 40086235858 (SYNAPSE CI, sha d8aafe6, 2026-10-24),
      fast shard 1/4 `success`; the aggregate `uplift-verify` `success`.**
      Read per test id, 0 failed:
      `test_interval_artifact_roundtrip_property.py` 21 PASSED.
    - previously: last-checked run 38298457507 (sha ecf517b) -- pre-change.
    - **AUTHORED, SESSION 12:** `tests/uplift/test_interval_artifact_roundtrip_property.py`.
      Its digest clause is recomputed with `hashlib` over the aggregates alone.
    - `# Feature: decision-quality-proof, Property 82: An interval-carrying artifact round-trips canonically and leaves the aggregate digest unchanged`
    - **FINDING 72 (session-11 review, read not measured unless stated).** Properties 61-64 are
      already held by landed files: `tests/uplift/test_regret_comparator_admissibility_property.py`
      (61), `tests/uplift/test_regret_decomposition_property.py` (62),
      `tests/verify/test_census_harvest_property.py` (63) and
      `tests/uplift/test_service_term_identity_property.py` (64). The not-yet-landed leaves are
      therefore renumbered: 15.4 61 -> 82, 15.6 62 -> 83, 16.5 63 -> 84, 16.6 64 -> 85 and
      17.4 65 -> 86 (65 is held by no landed file and moves with its block). New properties this
      plan adds are 87-95.
    - File: `tests/uplift/test_interval_artifact_roundtrip_property.py`
    - The digest clause is the load-bearing half: it is what proves AD-15's affordability claim
      rather than assuming it.
    - Budget inherited from the root `conftest.py` profile.
    - Locus: `ci.yml::uplift-verify` fast step.
    - _Requirements: 7.17_

  - [x] 15.5 Make the comparator explicit and scope incompleteness by contrast
    - discharge: ci.yml::uplift-verify fast shard 1/4 (Property 83) and fast shard 2/4
      (the carried CLI and reproduction files)
    - **DISCHARGED: run 40086235858 (SYNAPSE CI, sha d8aafe6, 2026-10-24),
      fast shards 1/4 and 2/4 `success`; the aggregate `uplift-verify` `success`.**
      Read per test id, 0 failed:
      Property 83's file 16 PASSED (shard 1); the carried CLI integration file 4, the
      disclosures file 1 and the stability file 1 (shard 2).
    - previously: last-checked run 38298457507 (sha ecf517b) -- pre-change.
    - **AUTHORED, SESSION 12.**
      - `ArmRole` and `ArmSpec` have no default role, and an arm without one is
        refused before any replicate runs.
      - Pooling takes only `baseline`-role arms. The verdict reads
        `_contrast_is_incomplete`; `run_incomplete` is reported beside it.
      - `cli.ControlSpec` with `--pooled-baseline` / `--baseline-arm`, required for any
        arm set other than the canonical five.
    - **FINDING 97 (read; repaired).** An unregistered SUBJECT resolved and was assembled
      as an incomplete contrast. That is the honest state for an arm that ran and
      failed, misapplied to an arm that never ran. It is refused now, and Property 83
      asserts the refusal.
    - **FINDING 99 (read; repaired at the declaration).**
      - `DecisionPolicy.name` was a settable protocol member. So every frozen-dataclass
        policy (`Static_Pricing`, `GroupParLevelReorder`) failed `mypy --strict` at
        registration, while satisfying the protocol at run time.
      - It is now a read-only property, and `NoOpDisruption` satisfies the protocol
        structurally instead of subclassing it.
    - Files: `uplift/harness.py`, `uplift/cli.py`
    - Add `arm_role: Literal["consensus", "baseline", "oracle", "excluded"]` to arm registration
      and make `_resolve_baseline_arms` **refuse to pool** an `oracle` or `excluded` arm. The
      pooled default then means "every arm declared a baseline", which is what its docstring
      already claims. Record the resolved roles in `UpliftProvenance.arm_roles`.
    - Add `ControlSpec` to `uplift/cli.py` and require one of `--pooled-baseline` or
      `--baseline-arm NAME` for any run whose arm set is not exactly the five `build_arms`
      returns. An unrecognised arm with no explicit comparator is a `ValueError`, not a pooled
      default.
    - Replace `_run_is_incomplete`'s use at the verdict with
      `_contrast_is_incomplete(harness_result, consensus_arm, baseline_arms)`. The whole-run
      predicate is **retained and still reported**; the C60 verdict reads the consensus contrast.
      Without this, one failed oracle replicate drives C60 to `EXIT_UNAVAILABLE` — the oracle
      would break the *consensus* verdict without being its subject.
    - **The multiplicity cost, stated and not paid here.** `MetricContract.classify` is strictly
      two-sample and `decision_rule` is validated by string equality against
      `significant_and_favorable_and_meets_mde`, so two contrasts in one job is a multiplicity
      problem and any correction is a `metric_contract.yaml` version bump. AD-16 declines the
      correction and keeps the oracle contrast in its own job with its own artifact (task 16.7).
      The accepted tradeoff: **the oracle contrast's artifact is not admissible to C60**, which
      is correct, because C60's subject is consensus.
    - _Requirements: 6.14_

  - [x] 15.6 Write property test for comparator resolution
    - discharge: ci.yml::uplift-verify fast shard 1/4
    - **DISCHARGED: run 40086235858 (SYNAPSE CI, sha d8aafe6, 2026-10-24),
      fast shard 1/4 `success`; the aggregate `uplift-verify` `success`.**
      Read per test id, 0 failed:
      `test_named_comparator_property.py` 16 PASSED (14 test functions).
    - previously: last-checked run 38298457507 (sha ecf517b) -- pre-change.
    - **AUTHORED, SESSION 12:** `tests/uplift/test_named_comparator_property.py`.
    - `# Feature: decision-quality-proof, Property 83: A named comparator is never pooled, and an oracle-role arm is never absorbed`
    - File: `tests/uplift/test_named_comparator_property.py`
    - Budget inherited from the root `conftest.py` profile.
    - Locus: `ci.yml::uplift-verify` fast step.
    - _Requirements: 6.14_

- [ ] 16. E3 — the negative control, the positive control, and the job that runs both
  - **This is the most important task in the spec.** It converts "we measured zero" from an
    ambiguous non-result into a finding, because the instrument is then known to have the power
    to see an effect of that size. Without it, E5's number is unfalsifiable (R6.7).
  - No spec in `.kiro/specs/` specifies a **positive** control — a grep for "positive control"
    across every spec document returns no match. The negative control is specified by
    `purpose-achievement-audit` R2.6 and has never run.
  - The Oracle_Arm needs **zero** model change beyond task 15.5:
    `assemble_uplift_result(..., consensus_arm="oracle", baseline_arm="Par_Level_Reorder")`
    already works, seeds derive from `(scenario.seed, index)`, and `arm_aggregates`,
    `UpliftProvenance.arms` and C60 are all arm-count agnostic.

  - [x] 16.1 Implement the Oracle_Arm as the analytically optimal policy for the injected structure
    - discharge: ci.yml::uplift-verify fast shard 2/4 (Property 92)
    - **DISCHARGED: run 36860316695 (SYNAPSE CI, sha ec0eb91, 2026-10-01), fast shard 2/4 `success`, 290 passed / 1 skipped (another file's
      powered-proof test)** -- Property 92 44/44 PASSED. Read per test id.
    - **RE-SCOPED 2026-09-29 (session-11 plan, operator-approved).** The Oracle_Arm is arm O,
      `uplift/oracle_arm.py`: a `DecisionPolicy` that reads only the `Observation` and the
      declared structure, ordering up to the critical-ratio quantile of Poisson demand over
      `[t, t + L_hat + R]` on inventory position -- lambda from the declared profile, `L_hat`
      from the supplier's arrived history, the ratio from the committed weights and
      normalisers; stdlib `math` only. Property 92.
      - It is B-prime's third arm (E - O = achievable information value) and E3's
        positive-control arm against E.
      - No closed-form optimum exists for lost sales with a lead time, so R6.3's "analytic
        optimum" is re-cut to cross-instrument agreement (16.4).
    - Text below is retained as the record; where it conflicts with the re-scope above, the re-scope governs.
    - File: `uplift/oracle_arm.py` (new)
    - Registers with `arm_role="oracle"`, so task 15.5's pooling refusal keeps it out of the
      baseline and a failed oracle replicate cannot mark the consensus contrast incomplete.
    - The "known-exploitable structure" is one of E2c's five (task 12/13), and the analytic
      optimum is stated **for that structure specifically** — an oracle whose optimum is not
      analytically derivable cannot support R6.3's tolerance comparison.
    - _Requirements: 6.2, 6.3_

  - [x] 16.2 Commit the control policy values and pin them before any run judged against them
    - discharge: truth-gates.yml::truth-gates (the registry: C70 ratchets, C75 pin
      extractors, C56 per-pin lines) and ci.yml::uplift-verify fast shard 1/4 (the reader
      clauses of Property 85)
    - **DISCHARGED: run 40095429848 (SYNAPSE Truth Gates, sha b3a98a8, 2026-10-24),
      all 12 steps `success`.** Step 5 read `PASS=57 FAIL=0 PARTIAL=0 SKIP=11 TOTAL=68`,
      with `pin_extractor` at 18 declared and 18 resolved. Step 8's `ledger_gen --check`
      matched the committed CURRENT.md, whose C70 row reads 27 ratchets with 23 unmeasured,
      and whose C75 row reads PASS. Step 6 read 20 of 20 doc claims, including
      `positive-control-detection-probability` at 0.80 == 0.80. Property 85's reader
      clauses passed in fast shard 1/4 of runs 40086235858 and 40095429857.
    - previously: last-checked run 40086235844 (sha d8aafe6) -- step 5 failed on C56 alone.
    - previously: last-checked run 38298457581 (sha ecf517b) -- pre-change.
    - **AUTHORED, SESSION 12, at the path this body's path note anticipated.**
      - `policy.yaml::positive_control.detection_probability: 0.80`, labelled a
        pre-registered target, with the reader `policy.py::detection_probability`.
      - Ratchet entry `positive-control-detection-probability`, direction up (a
        higher target is the stricter one).
      - Pin `positive-control-detection-probability` on requirements.md:1358.
    - Verified locally (measured): the pin was probed as a pure function on both
      sides (`0.80 == 0.80`); `ratchet_truth` reads 27 rows, PASS 4 / FAIL 0; and
      `pin_extractor_truth` reads every declared pin resolving.
    - Not done, by the re-scope: no `uplift-controls.yaml`. R6.3's numeric tolerance
      is superseded by the agreement rule, so no number exists to commit.
    - Files: `infrastructure/quality/uplift-controls.yaml` (new),
      `infrastructure/quality/ratchets.json`, `infrastructure/quality/doc-number-pins.yaml`
    - Values: the R6.3 oracle tolerance (which "does not yet exist and SHALL be committed as a
      pinned value before the run that is judged against it"), and the declared detection
      probability `0.80` — labelled in the file as what it is, a **pre-registered target carried
      from the blueprint, not a measurement**.
    - Each value gets a `ratchets.json` entry whose extractor is verified **by running it** (task
      8.3's registered check).
    - **Path note, surfaced rather than assumed:** the design's "New committed configuration
      files" list names `digital_twin/simulation/policy.yaml`,
      `infrastructure/data/dataset-licences.yaml` and `gate-mutations.yaml::sweep_budget` — it
      names **no** file for the control values. This path is this plan's choice; confirm it
      against AD-13's pin table at implementation time.
    - _Requirements: 6.3, 6.5_

  - [x] 16.3 Amend ADR-055 to declare the repetition count and the rate tolerance R6.15 reads
    - File: `docs/adr/ADR-055-twin-decision-relevance.md`
    - **SESSION 9 RECONCILIATION -- ALREADY SATISFIED BEFORE THIS SESSION, AND THIS BODY WAS
      STALE.** ADR-055 section **D6** declares both numbers R6.15 reads: the 20 independent seed
      sets and the rate tolerance. The ADR's own amendment log attributes D6 to task 8.1, so the
      work landed with that task and the mark was never moved. Read from the ADR, not inferred.
    - **The false premise, corrected rather than deleted.** This body asserted in the present
      tense that task 8.1's list of ADR-055 contents included **neither** number, and therefore
      that R6.15 was unsatisfiable until an amendment landed. Both halves are false on disk.
    - R6.15 judges the proportion of negative-control repetitions reporting a proven gain against
      the tolerance the Decision_Relevance_Record declares, for the contract's committed `alpha`
      of `0.05`, and against the number of independent seed sets that record declares.
    - The reason the repetition is needed at all: a single run classifies only four pairs
      (`primary_kpis: fill_rate` across four scenarios), and four pairs cannot estimate a rate.
    - _Requirements: 6.15_

  - [x] 16.4 Implement control classification by interval position
    - discharge: ci.yml::uplift-verify fast shard 1/4 (Properties 84 and 85)
    - **DISCHARGED: run 40086235858 (SYNAPSE CI, sha d8aafe6, 2026-10-24),
      fast shard 1/4 `success`; the aggregate `uplift-verify` `success`.**
      Read per test id, 0 failed:
      Property 84's file 33 PASSED and Property 85's 47.
    - previously: last-checked run 38298457507 (sha ecf517b) -- pre-change.
    - **AUTHORED, SESSION 12: `uplift/controls.py`.**
      - Negative control: E against E on disjoint seed ranges. A proven gain iff
        `low > 0`. Below the declared repetition count the verdict is `unavailable`;
        dependent ranges are refused.
      - Positive control: detected iff `low > 0`, strictly.
      - Agreement: a normal-approximation difference interval; `agrees` or
        `harness_mis_measuring`. No under-performance value exists.
      - Every reading re-derives its verdict and refuses one that contradicts it.
    - Note for wave 2 (`controls_run`): E3.4's "Par_Level_Reorder copy" cannot share
      its arm's name, because `HarnessResult` refuses duplicate names. The negative
      control's two copies are named distinctly.
    - **FINDING 101 and CONFLICT S (inferred, hand-computed; decision owed BEFORE the
      `measure-uplift-controls` label).**
      - R6.15 counts repetitions reporting a proven GAIN. That event is one-sided,
        with a null rate of about alpha / 2 = 0.025.
      - D6 justifies the 0.20 bound with two-sided arithmetic at 0.05: 4/20 sits
        near the 98th percentile there, but near the 99.7th at 0.025.
      - So the gate as worded is looser than D6 argues. An instrument that excludes
        zero on 40% of null repetitions, split evenly by sign, passes about 63% of
        the time.
      - Options: (a) count proven gains AND proven losses against 0.20 (matches D6's
        arithmetic; stricter); (b) keep R6.15's wording and restate D6's percentile.
      - The reading records both counts, so either option can be applied to one run.
        Not resolved here.
    - **FINDING 102 (inferred).**
      - At the measured half-width (0.031), the agreement rule reads
        `disagrees_with_comparator` only for a bias above about 0.044, i.e. about 18%
        of E - O = 0.246.
      - Estimates over twin-regret's seeds 0..199 would not be independent of it. The
        controls run on seed ranges disjoint from that set, or say they do not.
    - **RE-SCOPED 2026-09-29 (session-11 plan, operator-approved).**
      - Negative control: arm E against itself on DISJOINT seed sets paired by index (finding
        69), 20 repetitions (ADR-055 D6), proven-gain rate <= 0.20.
      - Positive control: O against E, interval entirely above 0.
      - Mis-measurement: the harness's measured O - E disagrees with the comparator's
        independently measured E - O (the interval on their difference excludes 0), or exceeds
        the ceiling E - D. Reported as the harness mis-measuring, never as the oracle
        under-performing.
    - **FINDING 69 (session-11 review, read not measured unless stated).** Two identical
      deterministic arms on identical seeds give byte-identical KPIs, so every paired difference
      is 0 and the interval is [0, 0]; the A/A as written cannot fail (derived).
    - Text below is retained as the record; where it conflicts with the re-scope above, the re-scope governs.
    - File: `uplift/controls.py` (new)
    - Negative control: the interval **contains** zero. Positive control: the interval **lies
      entirely above** zero — not "excludes zero", which an interval entirely *below* zero also
      satisfies (R6.2's own wording correction). Out-of-tolerance oracle effect: reported as the
      harness **mis-measuring**, and the Oracle_Arm is **not** reported as under-performing
      (R6.4).
    - Both controls are invoked with exactly one named comparator via task 15.5's `ControlSpec`
      (R6.14).
    - _Requirements: 6.1, 6.2, 6.4, 6.14, 6.15_

  - [x] 16.5 Write property test for control classification and the repetition rate
    - discharge: ci.yml::uplift-verify fast shard 1/4
    - **DISCHARGED: run 40086235858 (SYNAPSE CI, sha d8aafe6, 2026-10-24),
      fast shard 1/4 `success`; the aggregate `uplift-verify` `success`.**
      Read per test id, 0 failed:
      `test_control_classification_property.py` 33 PASSED (24 test functions).
    - previously: last-checked run 38298457507 (sha ecf517b) -- pre-change.
    - **AUTHORED, SESSION 12:** `tests/uplift/test_control_classification_property.py`,
      24 test functions. With Property 85: 80 passed at `HYPOTHESIS_PROFILE=ci` locally
      (measured).
    - **NOT slow-marked, a re-scope.** After the re-cut moved the controls' execution
      into `uplift.yml`, its subject is pure arithmetic; the slow locus below predates
      that.
    - `# Feature: decision-quality-proof, Property 84: Controls classify by interval position, and the repetition rate matches the committed alpha`
    - File: `tests/uplift/test_control_classification_property.py`
    - `@pytest.mark.slow`. Selected by **`ci.yml::uplift-verify`'s slow step**, whose path list
      already collects `tests/uplift` and whose selector is `-m "slow"` at
      `HYPOTHESIS_PROFILE=heavy`. A slow-marked test outside that step's four paths is selected
      by no job at all.
    - Budget inherited from the profile; no `max_examples` literal.
    - _Requirements: 6.1, 6.2, 6.15_

  - [x] 16.6 Write property test for the oracle tolerance verdict
    - discharge: ci.yml::uplift-verify fast shard 1/4
    - **DISCHARGED: run 40086235858 (SYNAPSE CI, sha d8aafe6, 2026-10-24),
      fast shard 1/4 `success`; the aggregate `uplift-verify` `success`.**
      Read per test id, 0 failed:
      `test_oracle_tolerance_property.py` 47 PASSED (18 test functions).
    - previously: last-checked run 38298457507 (sha ecf517b) -- pre-change.
    - **AUTHORED, SESSION 12:** `tests/uplift/test_oracle_tolerance_property.py`, 18 test
      functions.
    - `# Feature: decision-quality-proof, Property 85: An out-of-tolerance oracle effect is a mis-measurement, never under-performance`
    - File: `tests/uplift/test_oracle_tolerance_property.py`
    - Budget inherited from the root `conftest.py` profile.
    - Locus: `ci.yml::uplift-verify` fast step.
    - _Requirements: 6.3, 6.4_

  - [x] 16.7 Add the `uplift-controls` job and its declarations in one commit
    - discharge: truth-gates.yml::truth-gates (workflow shape, required-check
      resolution, gate surface) AND uplift.yml::uplift-controls (the labelled run
      that writes the negative, positive and agreement records and the
      Power_Report). Two subjects, and both must report.
    - **DISCHARGED: both subjects reported.** Truth Gates run 41268714944 (sha 209c6dc,
      2026-11-01) `success`, steps 9 to 11 (689 surface rows, 455 steps, 32 of 32 jobs). The
      labelled controls run 41268743674 (sha 209c6dc): 20 negative legs, the positive leg
      and verdict job 124745000898 all `success`; it wrote `negative.json` (`pass`),
      `positive.json` (`detected`), `agreement.json` (`harness_mis_measuring`, finding 117)
      and `power-report.json` (committed unedited at P5). The leaf asks that both subjects
      REPORT; what the controls concluded is recorded under parent 29's P4 block.
    - previously: last-checked run 40095429848 (sha b3a98a8) -- the first subject discharged,
      the second not yet run.
    - previously: last-checked run 40086235844 (sha d8aafe6) -- step 5 failed on C56 alone.
    - **SECOND SUBJECT AUTHORED, SESSION 12 (wave 2, agent B3): `uplift/controls_run.py`.**
      - Committed seed plan:
        - negative repetition K uses seeds `100000 + 2000K` (subject) and `101000 + 2000K`
          (comparator), 1000 each;
        - the positive control uses `140000` (1000 seeds, shared).
        - Every overlap is refused before any engine starts: with B-prime's seeds, with E5's
          derived seeds, and across repetitions.
      - The positive leg re-measures arms E, E' and O at B-prime's measurement seeds through
        `measure_bprime_reproduction`. `agreement.json` is `unavailable`, naming each arm, unless
        all three reproduce exactly.
      - `verdict` writes `negative.json`, `positive.json`, `agreement.json` and `power-report.json`.
        It exits 0 whatever the controls conclude, and refuses missing, extra or duplicate
        repetitions.
      - `tests/uplift/test_controls_run_property.py`: 56 fast tests (passed locally, 3 s at `ci`).
        No slow test: the only honest one is a full-n leg, which is the labelled run itself.
    - previously: last-checked run 38298457581 (sha ecf517b) -- pre-change.
    - **AUTHORED, SESSION 12.**
      - Three jobs on the label `measure-uplift-controls`:
        `uplift-controls-negative` (a 20-leg matrix), `uplift-controls-positive`, and
        `uplift-controls`.
      - `uplift-controls` needs both. A G5 arrival step re-reads
        `independent_seed_sets` and refuses a verdict unless exactly the declared
        repetitions arrived.
      - All steps are declared in `blocking-steps.yaml`; the jobs sit under
        `ineligible`; the gate surface is regenerated.
      - Local gates (measured): `gate_surface --check` pass after `--write`; actionlint
        clean.
    - The run needs wave 2's `uplift.controls_run`, so the second subject cannot
      report before that lands.
    - **CONFLICT U (surfaced; the true fact adopted; the operator may object).**
      - This body, 22.2 and R7.10 name `ineligible/post-merge`.
      - With the label trigger these jobs run BEFORE merge, so `post-merge` would be
        false.
      - They are filed as `conditioned-off-pull-request`, the closed enum's value
        whose definition fits.
    - **RE-SCOPED 2026-09-29 (session-11 plan, operator-approved).** The job is label-triggered
      (`measure-uplift-controls`), runs in the primary cell's world, and writes three artifacts:
      negative, positive and agreement.
    - Text below is retained as the record; where it conflicts with the re-scope above, the re-scope governs.
    - Files: `.github/workflows/uplift.yml`,
      `infrastructure/quality/blocking-steps.yaml`,
      `infrastructure/quality/required-checks.yaml`
    - Its own job, separate from `uplift-proof` (whose 350-minute budget sits against a
      ~360-minute ceiling for 4 scenarios x 5 arms x 1000 replicates). Runs the negative control,
      the positive control and the power sweep at `MIN_POWERED_REPLICATES` per arm, each with its
      own artifact, so the two contrasts are never classified under one contract instance.
    - **Never on the dev box (R6.12).** `cli.py::build_arms` returns five arms; this is a
      category-4 workload under I-0 and Linux CI is the only locus.
    - **Same-commit declaration coupling.** The steps go into `blocking-steps.yaml` and the job
      name goes into `required-checks.yaml` under `ineligible` with reason `post-merge` — the
      same treatment R7.10 requires of `uplift-proof`, and for the same reason: `uplift.yml`
      carries only `schedule` and `workflow_dispatch`, so the job is **structurally ineligible**
      for `required:` (that file's eligibility rule admits only checks produced by every pull
      request to `main`). The declaration, not branch protection, is what makes the gap visible.
      `required_checks_truth` resolves declared job names against the workflow tree, so either
      half alone is a red gate.
    - _Requirements: 6.1, 6.2, 6.11, 6.12, 6.15_

- [ ] 17. E3 — the Power_Report, the floor's admission shape, and the C60 operator
  - `MIN_POWERED_REPLICATES = 1000` is **assumed** adequate until R6.5 measures otherwise (A-1);
    R6.9 and R6.10 state what happens if it is not.

  - [x] 17.1 Implement the Power_Report as a generated, version-controlled artifact
    - discharge: ci.yml::uplift-verify fast shard 2/4 (Property 86)
    - **DISCHARGED: run 40086235858 (SYNAPSE CI, sha d8aafe6, 2026-10-24),
      fast shard 2/4 `success`; the aggregate `uplift-verify` `success`.**
      Read per test id, 0 failed:
      Property 86's file 40 PASSED (15 test functions).
    - previously: last-checked run 38298457507 (sha ecf517b) -- pre-change.
    - **AUTHORED, SESSION 12: `uplift/power.py`.**
      - `kind: power-report`, and every derived field is re-derived on read.
      - A comparator other than `tuned_static` is refused: D2.7, made mechanical.
      - `harness_revision` is a CRLF-normalised content digest over
        `POWER_SOURCE_SET`.
      - `describes_revision` is provided for 17.3. Committed path:
        `docs/state/uplift-power-report.json`.
    - Recorded limits (read or inferred):
      - The variance depends on the compared policy, whose code (`agents/`,
        `orchestrator/`) is outside the source set. So a policy-side change leaves
        `describes_revision` True.
      - Raising `MIN_POWERED_REPLICATES` makes a committed report fail to load as
        malformed rather than as stale.
      - `uplift/__init__` imports the consensus arm, so every `uplift.*` import loads
        the harness and the twin. The isolation claims this module and
        `uplift_floor` once made were not true.
    - File: `uplift/power.py` (new)
    - States, for the committed replicate count and the observed variance, the minimum effect
      size the harness detects at the declared detection probability (R6.5), and the detectable
      effect at the current `MIN_POWERED_REPLICATES` (R6.8). Its inputs name the run that
      produced it.
    - `kind` declares it **distinct from an uplift result artifact** (R6.6). This is not
      cosmetic: `artifact_is_version_controlled` refuses a committed result artifact, so without
      the distinction, committing the Power_Report trips that gate.
    - _Requirements: 6.5, 6.6, 6.8_

  - [x] 17.2 Make the replicate floor a floor, and move its pin in the same change
    - discharge: ci.yml::uplift-verify fast shard 2/4 (`test_uplift_floor_data_gate.py`,
      Property 86)
    - **DISCHARGED: run 40086235858 (SYNAPSE CI, sha d8aafe6, 2026-10-24),
      fast shard 2/4 `success`; the aggregate `uplift-verify` `success`.**
      Read per test id, 0 failed:
      `test_uplift_floor_data_gate.py` 20 PASSED and Property 86's file 40.
    - previously: last-checked run 38298457507 (sha ecf517b) -- pre-change.
    - **AUTHORED, SESSION 12.**
      - `powered_replicate_floor(report)` = max(the constant, the derived
        requirement).
      - The INV-TW-002 test now asserts `>=` (R6.10).
      - It is denominated against arm E only, because `PowerReport` refuses any other
        comparator.
      - Its pin: none exists, because no row of doc-number-pins.yaml pins
        `MIN_POWERED_REPLICATES` (read).
    - **FINDING 103 (read; repaired).**
      - ratchets.json's `uplift-floor.guard_constant.symbol` named
        `test_uplift_floor_is_pinned_at_zero`. No such symbol exists in the tree, and
        `git log -S` finds no commit that ever added it to that file.
      - The extractor returns None for any test function, so no gate could see the
        dangling name.
      - It is repointed at `test_declared_floor_is_zero_until_a_powered_proof_lands`.
    - **RE-SCOPED 2026-09-29 (session-11 plan, operator-approved).** Denominated against the
      re-derived tuned control E of the primary cell (R5.44 as re-cut) -- not the incumbent, and
      not the unmodified-twin instance `s=20, S=30`.
    - Text below is retained as the record; where it conflicts with the re-scope above, the re-scope governs.
    - Files: `uplift/uplift_floor.py`, `tests/uplift/test_uplift_floor_data_gate.py`
    - A derived requirement **greater than** `MIN_POWERED_REPLICATES` replaces that constant
      (R6.9). In the same change, convert
      `test_powered_replicate_floor_matches_inv_tw_002` from asserting
      `MIN_POWERED_REPLICATES == MIN_SCENARIOS` to asserting `>=`, so INV-TW-002 stays a floor
      rather than a fixed point (R6.10).
    - A derived requirement **below** `monte_carlo.py::MIN_SCENARIOS` records the INV-TW-002
      floor as **binding** rather than proposing a lower constant (R6.16) — a lower value breaks
      the hard guards at `uplift/harness.py:608-611` and `monte_carlo.py:123-127`.
    - **BINDING NOTE, 2026-09-12 -- NOT TO BE DENOMINATED AGAINST THE INCUMBENT ARM.** Task 28.5
      measures most of the regret as baseline mis-tuning, so the honest baseline is the **tuned
      control at `s=20, S=30`**. Authoring this leaf against the incumbent is now **forbidden**.
      Mark unchanged; ADR-055 **D2.7** carries the reasoning.
    - _Requirements: 6.9, 6.10, 6.16_

  - [x] 17.3 Refuse publication while no Power_Report describes the revision under measurement
    - discharge: ci.yml::uplift-verify fast shards 1/4 and 2/4 (the C60 files:
      `test_c60_three_way_exit_property.py`; `test_uplift_admissibility_property.py`,
      `test_uplift_truth_gate_property.py` and `test_preserved_baseline_regression.py`)
    - **DISCHARGED: run 41268715083 (SYNAPSE CI, sha 209c6dc, 2026-11-01), fast shards 1/4
      and 2/4 `success` (785 passed; 377 passed, 1 skipped); the aggregate `uplift-verify`
      `success`.** Read per test id, 0 failed: `test_c60_three_way_exit_property.py` 3,
      `test_uplift_admissibility_property.py` 20, `test_uplift_truth_gate_property.py` 6
      and `test_preserved_baseline_regression.py` 20 PASSED (1 skipped).
    - previously: last-checked run 41265189389 (sha af950f3) -- both shards `success`, the
      aggregate red on 29.6's slow test (finding 113).
    - **AUTHORED, SESSION 12 (wave 2, agent B3).**
      - In `admit`'s generating branch, an artifact that parses is admitted only beside a
        Power_Report at `RunContext.tree_root / POWER_REPORT_PATH` that meets three
        conditions: it loads, it describes the revision (`describes_revision` over
        `POWER_SOURCE_SET`), and the artifact meets its `powered_replicate_floor`.
      - Each failure is `unavailable` naming which (R6.7, R6.9), after the artifact's own
        reasons.
      - `tree_root` is REQUIRED, so no test reads the real tree by default.
      - Measured locally: the four C60 files, 29 passed at `dev`; the two property files at
        `ci`, 23 passed in 160 s.
    - File: `scripts/audit/uplift_truth.py`
    - An unpowered null is not evidence of absence, and a Power_Report describing a **superseded**
      revision does not license publication (R6.7). This is the constraint that makes E5's
      publication step conditional rather than scheduled.
    - _Requirements: 6.7_

  - [x] 17.4 Write property test for the Power_Report's contract
    - discharge: ci.yml::uplift-verify fast shard 2/4
    - **DISCHARGED: run 40086235858 (SYNAPSE CI, sha d8aafe6, 2026-10-24),
      fast shard 2/4 `success`; the aggregate `uplift-verify` `success`.**
      Read per test id, 0 failed:
      `test_power_report_property.py` 40 PASSED.
    - previously: last-checked run 38298457507 (sha ecf517b) -- pre-change.
    - **AUTHORED, SESSION 12:** `tests/uplift/test_power_report_property.py`.
      - With the data gate it is 60 tests, taking 316 s at `ci` locally (measured).
        That is the largest single addition to shard 2, which ran 12.9 of its 45
        minutes at `ecf517b`.
    - `# Feature: decision-quality-proof, Property 86: The Power_Report is monotone, distinct in kind, revision-bound and floor-respecting`
    - File: `tests/uplift/test_power_report_property.py`
    - Budget inherited from the root `conftest.py` profile.
    - Locus: `ci.yml::uplift-verify` fast step.
    - _Requirements: 6.5, 6.6, 6.7, 6.8, 6.9, 6.16_

  - [ ] 17.5 Make the ratchet read the interval's lower bound
    - deferred: only act when C60 can pass; C60 cannot reach proven in CI because fidelity is unknown by operator decision 1=a (finding 71, requirements R7)
    - Files: `uplift/uplift_floor.py`,
      `tests/uplift/test_uplift_floor_monotonic_ratchet_property.py`
    - `PoweredProof.from_payload` reads `headline_uplift`, `incomplete`, a top-level
      `replicates_per_arm` and `fidelity.within_fidelity_bound` today. Extend it to carry the
      interval and make `ratchet_to_measured` admit `interval.low`, **never the point estimate**
      — a floor ratcheted to a point estimate is a floor half the runs at that effect size will
      fail. AD-15 names this as the admission predicate's change of shape, so the ratchet
      property moves in the same commit.
    - `FloorRatchetError` on any lowering is **already enforced** and pinned; nothing here
      relaxes it (R7.13 is a regression pin, not work).
    - **BINDING NOTE, 2026-09-12 -- NOT TO BE DENOMINATED AGAINST THE INCUMBENT ARM.** Task 28.5
      measures most of the regret as baseline mis-tuning, so the honest baseline is the **tuned
      control at `s=20, S=30`**. Authoring this leaf against the incumbent is now **forbidden**.
      Mark unchanged; ADR-055 **D2.7** carries the reasoning.
    - _Requirements: 7.12_

  - [ ] 17.6 Write property test for the ratchet's source value
    - deferred: only act when C60 can pass; C60 cannot reach proven in CI because fidelity is unknown by operator decision 1=a (finding 71, requirements R7)
    - `# Feature: decision-quality-proof, Property 66: The floor ratchets to the interval's lower bound, never the point estimate`
    - File: `tests/uplift/test_ratchet_lower_bound_property.py`
    - Budget inherited from the root `conftest.py` profile.
    - Locus: `ci.yml::uplift-verify` fast step.
    - _Requirements: 7.12_

  - [ ] 17.7 Report a proof older than the code it measured, on the pull request that ages it
    - deferred: operator decision 3=d: the one published claim is regenerated in the job that judges it (--require-fresh-run)
    - Files: `scripts/audit/uplift_staleness_truth.py` (new),
      `scripts/audit/verify_claims.py` (`@register`), `.github/workflows/ci.yml`
    - A pull request touching `uplift/`, `scripts/audit/uplift_truth.py` or
      `.github/workflows/uplift.yml` reports whether the most recent recorded powered run
      **predates** the change, so a stale proof cannot silently outlive the code it measured.
    - The step goes in `ci.yml::uplift-verify` deliberately: that job is already declared
      **required** and its `pull_request` trigger carries no path filter, so the report reaches
      every pull request. `ci.yml`'s `on.push` `paths-ignore` does not matter here — the
      obligation is stated on the pull request.
    - _Requirements: 7.16_

  - [ ] 17.8 Write property test for staleness reporting
    - deferred: operator decision 3=d: the one published claim is regenerated in the job that judges it (--require-fresh-run)
    - `# Feature: decision-quality-proof, Property 67: A recorded proof older than the code it measured is reported stale`
    - File: `tests/verify/test_uplift_proof_staleness_property.py`
    - Budget inherited from the root `conftest.py` profile.
    - Locus: `ci.yml::uplift-verify` fast step.
    - _Requirements: 7.16_

  - [ ] 17.9 Declare the `is_proven_uplift` operator and probe it inside the generating job
    - deferred: only act when C60 can pass; C60 cannot reach proven in CI because fidelity is unknown by operator decision 1=a (finding 71, requirements R7)
    - Files: `infrastructure/quality/gate-mutations.yaml`,
      `.github/workflows/uplift.yml`,
      `infrastructure/quality/blocking-steps.yaml`
    - **The first half deliberately deferred this** (task 5.6's closing note). `gate-mutations.yaml::C60`
      declares exactly **one** operator, `untrack-the-evidence-path`; no `is_proven_uplift`
      mutation exists anywhere in the tree, so R7.8 is genuinely unmet.
    - Add the operator, and add a `python -m scripts.audit.gate_fault_injection --gate C60
      --check` step **inside `uplift.yml::uplift-proof`**, because `gate-mutations.yaml` records
      that C60's falsification "moves to the generating job" — the only context in which C60 can
      pass and therefore the only one in which it can be falsified. Declare the step in
      `blocking-steps.yaml` in the same commit.
    - **Read the outcome correctly before E5 lands.** R7.7's precondition is an *admitted,
      passing* artifact, and `False` is the realisable direction — stubbing to `True` cannot
      change an exit code that is already `EXIT_PASS`. Until task 22.1's powered run produces
      that artifact, this probe reports **`indeterminate` naming the non-passing baseline**, which
      is honest and non-passing. It flips to `falsified` in E5, and task 22.1 must not remove the
      step it inherits.
    - _Requirements: 7.8, 7.9_

### Phase 4 — E4: train, benchmark, publish (R8.5-R8.15, R8.18, R9)

E4 runs **in parallel with E3**, gated on E4a (task 7) and completing before E5. Dependency-order
item 4 binds inside it: **R8 precedes R9** — a checkpoint published before it is trained on real
data and scored against an external benchmark has no demonstrable value.

- [ ] 18. E4 — the held-out block, and the recompute that finally has an input
  - **BOTH PREMISES BELOW ARE NOW FALSE ON DISK -- session 9, commit `e0df6a8`. The finding is
    kept in the PAST tense rather than deleted, because it is the record of what 18.1-18.3
    bought.** `verify_claims.py`'s `@register("C46", ...)` now imports and calls
    `published_checkpoint_truth.assess`, not `evaluate`; and `train.py` now writes a `heldout`
    block, so the recompute has an input. Measured from CI run `34686422504`, sha `27a74a3`.
  - Implements **AD-19**. The sharpest finding in R9, as it stood: **the registered check returned
    PASS with no recompute.** C46 called `published_checkpoint_truth.evaluate`, not `assess`, and
    `evaluate` ends `if crps.outcome is Outcome.FAIL: return fail` then `return ok` -- so
    `Outcome.UNAVAILABLE` **fell through to `ok`**. `evaluate` also never calls `validate_entry`,
    so an entry with no `final_crps` yielded `recorded=None` -> `UNAVAILABLE` -> PASS.
  - `UNAVAILABLE` was the outcome for a sidecar carrying no `heldout` block -- **which was every
    artifact `train.py` produced before 18.1 landed**. The hole was not hypothetical; it was the
    live state, and 18.1 closed it.
  - **The fourth state is the whole fix.** `PublishProbe.status` is `"ok" | "fail" | "skip"`; a
    three-valued vocabulary cannot distinguish "nothing was recomputed" from "the subject is
    absent", and `evaluate` resolves that ambiguity in the direction I-7 forbids.

  - [x] 18.1 Write the held-out block into the published sidecar and declare its shape
    - Files: `agents/demand_prophet/training/train.py`,
      `infrastructure/quality/checkpoint-truth.yaml`
    - `train.py` writes a sidecar of exactly `version`, `smoke`, `arch`, `calibrator` — **no
      `heldout` block** — so *neither* recompute has an input. Add `HeldoutBlock`: per-horizon
      predictions, actuals, and the **conformal-adjusted** `lower_90`/`upper_90` bounds, plus the
      committed minimum row count in `checkpoint-truth.yaml`.
    - The adjustment matters: the declared `quantile_levels: [0.1, 0.5, 0.9]` describe an **80%**
      raw-quantile band, not the conformal-adjusted 90% band INV-DP-002 is about
      (`agents/demand_prophet/spec.yaml:25-27`, `empirical_coverage(...) >= 0.85`, severity
      critical).
    - _Requirements: 9.13_

  - [x] 18.2 Recompute coverage rather than reading it
    - File: `scripts/audit/published_checkpoint_truth.py`
    - `recompute_coverage_p90(sidecar, floor)` computes empirical coverage from the published
      held-out actuals against the published conformal-adjusted bounds over at least the
      committed minimum row count, returning `UNAVAILABLE` when the block is absent or shorter
      than that minimum. Below `0.85` exits non-zero reporting the measured value and the floor.
    - `compare_coverage`'s existing read of `calibrator.last_coverage_p90` via `_read_dotted` at
      `checkpoint-truth.yaml::floors.coverage_p90.sidecar_path` is **retained as a cross-check**;
      the recompute is the verdict. A recorded number nobody recomputed is not evidence.
    - _Requirements: 8.9, 8.10, 9.8, 9.14_

  - [x] 18.3 Re-point C46 at `assess`, and move its pinning test in the same commit
    - **DISCHARGED session 9, commit `e0df6a8`, and the decisive fact was READ rather than
      inferred: `verify_claims.py`'s `@register("C46", ...)` imports and calls
      `published_checkpoint_truth.assess`. `evaluate` no longer appears on C46's path.**
    - Files: `scripts/audit/verify_claims.py`,
      `tests/verify/test_published_checkpoint_gate_property.py`
    - `assess` returns a four-valued `Outcome` with findings that name their clause and
      requirement. Status map `{PASS: "pass", FAIL: "fail", SKIP: "skip", UNAVAILABLE:
      "unavailable"}` into `GATE_STATUS`, where `"unavailable"` maps to **SKIP** — non-passing,
      excluded from the published PASS count, never a pass (I-7).
    - **The cost, stated.** `assess` is strictly stricter: it refuses an `indeterminate`
      artifact, folds a smoke *version prefix* into the smoke rule where `evaluate` uses the
      sidecar flag alone, and adds the two policy-pin clauses (`source.zero_cost` true,
      `source.allow_local_substitution` false). The test that pins `evaluate` must be re-pointed
      in the same commit, and C46's row will read differently from its long-pinned form. That is
      intended: the current row is `DP_HF_REPO unset - no published model claimed (operator
      step)` and is a **SKIP**, so re-pointing cannot lose a real PASS.
    - **`evaluate` is retained, not deleted** — it is the legacy triad's surface and static
      reading did not enumerate its callers.
    - _Requirements: 9.14_

  - [x] 18.4 Write property test for recompute-or-unavailable
    - **DISCHARGED: Property 71 ran in fast shard 3/4 of the split `uplift-verify`, run
      `34686422504`, sha `27a74a3`, all four fast shards `success`.**
    - `# Feature: decision-quality-proof, Property 71: A recorded number is recomputed or reported unavailable, never ok`
    - File: `tests/verify/test_recompute_or_unavailable_property.py`
    - The load-bearing clause is the negative one: **no** observation reaches `ok` through an
      `UNAVAILABLE` outcome.
    - Budget inherited from the root `conftest.py` profile.
    - Locus: `ci.yml::uplift-verify` fast step.
    - _Requirements: 8.9, 8.10, 9.8, 9.13, 9.14_

  - [x] 18.5 Write property test for the smoke-versus-absent distinction
    - **DISCHARGED: Property 72 ran in fast shard 4/4 of the same run.**
    - `# Feature: decision-quality-proof, Property 72: A smoke artifact is distinguished from an absent one and never substituted locally`
    - File: `tests/verify/test_smoke_artifact_distinction_property.py`
    - Budget inherited from the root `conftest.py` profile.
    - Locus: `ci.yml::uplift-verify` fast step.
    - _Requirements: 9.2, 9.5, 9.7, 9.11_

  - [x] 18.6 Correct the runbook's gate identifier and add the publication step the recompute needs
    - Files: `docs/runbooks/train-and-publish-checkpoint.md`,
      `scripts/audit/published_checkpoint_truth.py` (docstring citations only)
    - The runbook calls this gate **C43** in five places (`:5`, `:58`, `:59`, `:62`, `:75`); it is
      **C46**. C43 is "All 8 agents expose POST /a2a for consensus". `verify_claims.py`'s C46
      docstring records a SKIP branch that previously mis-stamped itself `C43`, so an unavailable
      probe landed on another check's row — the runbook is the surviving copy of that error.
      **Correct the runbook, not the spec.**
    - Runbook step 5 currently reads only "Upload both files to HF Hub (checkpoint + serving
      sidecar)" and says nothing about a held-out block, while `checkpoint-truth.yaml:125-126`
      asserts that publishing the block *is* step 5. Add the step, so R9.13 stops being
      unavailable by construction.
    - Also correct the two docstring citations of `verify_claims.py:1151` (`:54`, `:1472`); the
      `@register("C46", ...)` call is at **`:1251`**.
    - _Requirements: 9.13_

- [ ] 19. E4 — the feed record reconciled, and the external benchmark made honest
  - **Path reconciliation, owed and stated.** Task 7 committed E4a's artifacts at paths derived
    from neighbouring naming convention, with an explicit note to "correct without ceremony if
    they differ". They differ. The design names `infrastructure/data/dataset-licences.yaml` (+
    schema), `data_fabric/licence.py::DatasetLicence`, `data_fabric/ingest/m5.py::M5IngestRecord`
    and `scripts/audit/dataset_licence_truth.py`. Properties 68 and 69 are authored against the
    design's names, so the reconciliation happens here, before them.
  - **SESSION 9 RECONCILIATION -- SEVEN OF EIGHT LEAVES DISCHARGED, ONE OPEN, SO THIS PARENT
    STAYS `[ ]`.** 19.1, 19.2, 19.5, 19.6, 19.7 and 19.8 landed in commit `4715de5`; 19.3 landed
    and every one of its tests PASSED in the slow selection of run `34686422504`, sha `27a74a3`.
    **19.4 is PARTIAL and holds this parent open** -- see its body.
  - **DISPOSITION, 2026-09-11 -- THE M5 HALF IS PERMANENTLY UNAVAILABLE BY OPERATOR DECISION, NOT
    PENDING.** The operator has declined to accept the Kaggle competition terms. Consequences,
    each stated so no later reader records a pass:
    - The `dataset-licences.yaml` M5 licence fields stay **null permanently**. They are not a
      missing term awaiting a read date; there will be no read date.
    - **C74 is non-passing BY DECISION rather than pending.** The distinction is load-bearing: a
      pending gate implies a future flip, and a reader who treats this one that way will wait
      forever and may eventually "unblock" it by accepting terms an agent must not accept.
    - The **M5 benchmark score** (19.4/19.5's subject) and 19.6's **ancestry row** are
      permanently `unavailable`, never a pass and never a rank. Absence of proof is not a pass
      (I-7).
    - **The published record MUST distinguish a published model from one scored against a
      published leaderboard.** Without that distinction the E4 gate flips over-claim -- the
      failure mode R8.18 exists to prevent in the benchmark's own reporting, arriving here
      through the publication record instead.

  - [x] 19.1 Reconcile E4a's artifacts onto the design's committed names
    - Files: `data_fabric/licence.py` (new, `DatasetLicence`),
      `infrastructure/data/dataset-licences.yaml` (+ `infrastructure/data/schemas/`),
      `data_fabric/ingest/m5.py` (new, `M5IngestRecord`),
      `scripts/audit/dataset_licence_truth.py` (new),
      `scripts/audit/verify_claims.py` (the `@register` entry moves with the module),
      and the task 7 originals (`infrastructure/quality/feed-licence.yaml`,
      `scripts/audit/feed_licence_truth.py`, `data_fabric/etl/m5_ingest.py`,
      `data_fabric/etl/m5_statistics.py`, `tests/verify/test_feed_licence_admission.py`)
    - One move, not two implementations. The licence artifact keeps every field task 7.1
      committed (dataset identity, licence identifier, licence-text URI, read date, permitted
      use, dataset revision) and stays schema-validated with **every absent field named rather
      than defaulted**, so a missing term cannot read as a permissive one.
    - The ingestion record keeps `M5IngestRecord`'s dataset identity, dataset revision and rows
      consumed (`rows` is already a required registry key), and keeps task 7.3's straddle note:
      the training-row path and the `ExternalFeedSource` world seam are **two unrelated ingestion
      paths**, and only the world seam carries `source_class`.
    - `source_class` reports `EXTERNAL` when the real feed drives the twin (R8.3). **Do not add a
      fourth `SourceProvenance` value** — the three are pinned by
      `orchestrator.audit.models.SOURCE_CLASSES` and a SQL `CHECK` in
      `0007_decision_data_provenance.sql` — and **do not** add a fourth
      `Provenance.feature_source`, which `scripts/audit/runtime_substance.py:172` pins to
      `FEAST`.
    - _Requirements: 8.1, 8.2, 8.3, 8.16, 8.17_

  - [x] 19.2 Write property test for licence schema totality
    - `# Feature: decision-quality-proof, Property 68: The licence artifact is schema-total and every absent field is named`
    - File: `tests/verify/test_dataset_licence_totality_property.py`
    - Closes the gap task 7.5 recorded deliberately: E4a shipped with unit tests and owed this
      property to E4's numbering block.
    - Budget inherited from the root `conftest.py` profile.
    - Locus: `ci.yml::uplift-verify` fast step.
    - _Requirements: 8.1, 8.2_

  - [x] 19.3 Write property test for provenanced ingestion
    - R8.17 CLAUSE WITHDRAWN 2026-10-01: M5 declined, module removed; the 3 training-row
      properties were deleted, the 3 R8.3 properties remain. The discharge below covers R8.3
      only.
    - **DISCHARGED by the SLOW selection of run `34686422504`, sha `27a74a3`: that step reports
      `1 failed, 65 passed`, and every test in this module PASSED. The single failure is the known
      finding-57 false positive in `test_preserved_baseline_regression.py`, another owner's and
      unrelated to this leaf -- read per test id, not from the summary line.**
    - `# Feature: decision-quality-proof, Property 69: Real-feed ingestion is provenanced and records what it consumed`
    - File: `tests/verify/test_real_feed_ingestion_provenance_property.py`
    - `@pytest.mark.slow`; selected by `ci.yml::uplift-verify`'s slow step (`-m "slow"`,
      `HYPOTHESIS_PROFILE=heavy`, `tests/verify` in that step's path list).
    - Budget inherited from the profile.
    - The predecessor's Property 29 currently passes **over a stub** —
      `ExternalFeedSource.poll_arrivals` returns `[]` — so this property must be authored against
      a source that actually yields rows, or it inherits the same vacuity.
    - _Requirements: 8.3, 8.17_

  - [x] 19.4 Record the benchmark score with its metric identity and a non-bare baseline
    - discharge: truth-gates.yml::truth-gates (the registry run executes C76) and
      regenerate-truth-docs.yml::regenerate (24.2 publishes it)
    - **DISCHARGED: run 40095429848 (SYNAPSE Truth Gates, sha b3a98a8, 2026-10-24),
      all 12 steps `success`.** Step 5 executed C76: SKIP on `baseline-unconfirmed,
      no-scored-run`, never on its import guard (read per row). For the second subject,
      regenerate run 40086253239 published the row, and step 8's `ledger_gen --check`
      confirmed it against step 5's own execution.
    - previously: last-checked run 40086235844 (sha d8aafe6) -- step 5 failed on C56 alone.
    - previously: last-checked run 38298457581 (sha ecf517b) -- pre-change.
    - **AUTHORED, SESSION 12.**
      - `@register("C76", ...)` is `check_benchmark_record`, returning
        `GATE_STATUS[assess().verdict]`.
      - Its workflow locus is the registry run that `truth-gates.yml` already
        executes on every push and pull request.
      - Predicted SKIP: no scored run exists, and M5 was declined.
    - **NOT TICKED IN SESSION 9 -- PARTIAL, AND IT IS A HALF-APPLIED COUPLING.** This leaf names
      **two** files and only one of them moved. `scripts/audit/benchmark_truth.py` is complete and
      strong. `scripts/audit/verify_claims.py` carries **no `@register` for it**: the highest
      registered id is C75 and the string `benchmark_truth` appears nowhere in that file.
    - **Worse, and this is the part that decides the mark: no workflow invokes `benchmark_truth`
      or `benchmark_gen` at all.** By this repo's own standard a mechanism that no job runs cannot
      bite, so ticking here would record a gate that exists as a gate that gates.
    - **Remaining work, named so it is not re-derived:** the `@register` entry in
      `verify_claims.py`, and a **workflow locus** that actually invokes it -- with the
      `blocking-steps.yaml` and `required-checks.yaml` declarations in the same commit, per this
      file's own same-commit coupling rule. Task 24.1 already lists `benchmark_truth` as one of
      the two registrations that half owes; this is the same obligation, seen from its subject.
    - Files: `scripts/audit/benchmark_truth.py` (new, `BenchmarkRecord`),
      `scripts/audit/verify_claims.py` (`@register`)
    - The record carries the score, **the identifier of the metric scored**, and **the identifier
      of the published document that defines that metric** — "the Uncertainty-track metric" names
      no single computable quantity on its own; that track scores quantiles, which maps onto this
      agent's pinball/CRPS objective and its conformal intervals (R8.5).
    - The published baseline is either a **confirmed value with its source and read date** or an
      **explicitly unconfirmed entry**. A bare number satisfies R8.6 while violating R8.8, so the
      schema admits no bare number (R8.6, R8.7).
    - A differing split, aggregation level or metric definition makes the result **not
      leaderboard-comparable** rather than a rank (R8.18).
    - _Requirements: 8.5, 8.6, 8.7, 8.18_

  - [x] 19.5 Generate the benchmark document rather than transcribing it
    - Files: `scripts/audit/benchmark_gen.py` (new),
      `docs/benchmarks/m5-uncertainty.md` (new, with one generated region)
    - Renders the region from `BenchmarkRecord`, reusing task 4.2's marker helpers
      (`GENERATED_BEGIN`/`GENERATED_END` and `generated_region_bounds`) — one mechanism, not a
      second. `--check` is the default and diffs at exit 1; `--write` never creates the document;
      every byte outside the region survives.
    - An **unconfirmed** baseline is never rendered as fact (R8.8), the domain gap between daily
      retail demand and 10-minute quick-commerce demand accompanies every feed-derived claim
      (R8.12), and the two are described as **distinct domains** in every document reporting a
      feed-derived score (R8.13).
    - _Requirements: 8.8, 8.12, 8.13_

  - [x] 19.6 Commit the expected-outcome record at an ancestor revision, and check the ancestry
    - Files: `infrastructure/quality/benchmark-expectations.yaml` (new),
      `scripts/audit/benchmark_truth.py`
    - States that a sophisticated model is expected to be **competitive rather than dominant on
      point accuracy**, and the check confirms the record's revision is an **ancestor** of the
      scoring run's revision. Both halves matter: the ancestry stops the result being
      rationalised after the fact, and requiring the record at all stops the criterion being
      satisfied by never recording a prediction.
    - _Requirements: 8.14_

  - [x] 19.7 Commit the execution-environment run record and pin the zero-cost claim
    - Files: `infrastructure/ml/training_runs.json` (new, beside `published_checkpoints.json`),
      `scripts/audit/benchmark_truth.py`
    - Records where training and scoring executed: either the CI pipeline or external GPU
      capacity requiring **no billable account, no trial linked to a billing account, and no
      purchased or granted credits** — "free" without those exclusions admits a paid tier
      (R8.15). Model training is a category-4 workload under I-0 and never runs on the dev box.
    - The I-1 clause (R8.11) is checked where it is already enforced: no paid API, SDK,
      dependency or host is introduced, and CI already blocks the named packages. This task adds
      no new dependency; it asserts and records that.
    - _Requirements: 8.11, 8.15_

  - [x] 19.8 Write property test for benchmark-record honesty
    - `# Feature: decision-quality-proof, Property 73: An unconfirmed external value is never rendered as fact, and a differing definition is not comparable`
    - File: `tests/verify/test_benchmark_record_honesty_property.py`
    - Budget inherited from the root `conftest.py` profile.
    - Locus: `ci.yml::uplift-verify` fast step.
    - _Requirements: 8.5, 8.6, 8.7, 8.8, 8.12, 8.13, 8.15, 8.18_

- [ ] 20. E4 — publication, the confidence contract, and the gates it actually flips
  - **SESSION 9 RECONCILIATION -- FIVE LEAVES DISCHARGED, ONE NOT STARTED, TWO AUTHORED-NOT-
    DISCHARGED, SO THIS PARENT STAYS `[ ]`.** 20.1, 20.2, 20.4, 20.5 and 20.6 landed in commit
    `4fe1dad` and are measured from run `34686422504`, sha `27a74a3`; 20.4's own job
    `E4 published-artifact materialisation (C38/C40/C45)` reports `success` in that run. **20.3 is
    not started** and **20.7/20.8 are `[~]`** -- see their bodies.
  - **The count correction that prevents a wasted pass.** Finding 2's "five gates" is the number
    the *absent* artifact collapses, not the number publication repairs. C38
    (`checkpoint_truth.ARTIFACTS_DIR = artifacts/training`), C40 (`calibration_truth.ARTIFACTS_DIR`,
    same path) and C45 (`runtime_substance.CHECKPOINT_DIR = artifacts/checkpoints`) all read
    **local** files, and C45's per-agent probe tests `ckpt.is_file()` (`:129`) **before**
    importing or constructing `ModelRegistry` (`:132`, `:154`), so it skips before any download
    could occur. Publishing to the remote source flips only **C46** and **C69**. R9.15 carries
    the difference and task 20.4 discharges it.

  - [x] 20.1 Make degradation the exact three-term disjunction, and make confidence move
    - Files: `agents/demand_prophet/inference/pipeline.py`,
      `scripts/audit/runtime_substance.py`
    - The live expression is
      `degraded = self._model_degraded or self._feature_source == FeatureSource.FALLBACK or not
      has_intervals` (`pipeline.py:282-285`), pinned by
      `agents/demand_prophet/tests/test_pipeline_contract.py:80-85`. A resolved checkpoint alone
      is **not** sufficient for `degraded` false, and `degraded` must be **true** whenever any of
      the three terms holds (R9.9 is a tightening in the I-7-safe direction).
    - `runtime_substance.py:177` fails only when `all(c == FALLBACK_CONFIDENCE for c in confs)`,
      so three SKUs all returning the same `0.7231` pass it. Strengthen it to require **at least
      two distinct confidence values at the four decimal places served, over at least three SKUs
      carrying distinct feature vectors** — a confidence that does not move across SKUs disables
      the I-5 HITL gate entirely.
    - `confidence_basis` stays a real derivation and **never `constant`**
      (`packages/synapse_common/provenance.py:14-15`). Nothing here relaxes it.
    - _Requirements: 8.4, 9.3, 9.4, 9.9_

  - [x] 20.2 Write property test for the degradation disjunction and confidence spread
    - `# Feature: decision-quality-proof, Property 70: Degradation is exactly the three-term disjunction, and confidence moves across SKUs`
    - File: `tests/verify/test_degradation_disjunction_property.py`
    - "Exactly" is both directions: no term is dropped, and no fourth condition is smuggled in.
    - Budget inherited from the root `conftest.py` profile.
    - Locus: `ci.yml::uplift-verify` fast step.
    - _Requirements: 8.4, 9.3, 9.4, 9.9_

  - [ ] 20.3 Land the registry entry, and keep both substitution pins where they are
    - deferred: operator decision 3=c: deferred to named follow-on spec .kiro/specs/forecaster-publication/ (named, not created)
    - **NOT TICKED IN SESSION 9 -- NOT STARTED, AND ITS REMAINING WORK IS AN OPERATOR ACTION
      RATHER THAN AUTHORING.** `infrastructure/ml/published_checkpoints.json` still holds exactly
      one key, `__placeholder__`, with `status: unpublished`. Nothing an authoring session can
      write makes that a published checkpoint: the entry records the sha of a **trained and
      published** model, so the work is train-then-publish, per the 18.6 runbook.
    - **Ticking it would be caught, and by design.** `task_claim_truth`'s `lands-registry-entry`
      pattern matches this leaf's title and its body names the registry file, so an `[x]` here
      with a placeholder registry fails that gate naming this task record. That is the mechanism
      the Notes section already predicts would bite at 20.3, doing exactly its job.
    - Files: `infrastructure/ml/published_checkpoints.json`,
      `infrastructure/quality/checkpoint-truth.yaml`
    - The entry records the sha the resolved version string must contain (R9.2) and the
      `final_crps` the recompute checks (R9.8). A recorded sha that cannot be fetched from the
      declared zero-cost serving source exits non-zero and **does not resolve a locally built
      checkpoint in its place** (R9.7) — `ModelRegistry._resolve_checkpoint_path` prefers the
      local file over the remote (`checkpoint-truth.yaml:38-39`) and the CI smoke job writes one
      into `local_candidate_dir: artifacts/checkpoints` (`:57`), so a gate resolving through
      `ModelRegistry` would certify a **smoke** artifact as the published model.
    - `allow_local_substitution` stays `false` (R9.6) — its own comment says the flag "exists to
      be pinned, not to be flipped". A smoke artifact's detail is distinguished from an absent
      one's (R9.5).
    - _Requirements: 9.1, 9.2, 9.5, 9.6, 9.7, 9.11_

  - [x] 20.4 Materialise the published artifact for the three local-reading gates
    - Files: `.github/workflows/ci.yml`,
      `infrastructure/quality/blocking-steps.yaml`,
      `infrastructure/quality/required-checks.yaml`
    - A job required to report C38, C40 or C45 against a published checkpoint **first
      materialises** the published checkpoint and its sidecar at the serving checkpoint path
      those checks read. Without this step the three stay SKIPped after publication, and a SKIP
      read as a flip would over-claim.
    - Same-commit declaration coupling: steps into `blocking-steps.yaml`, job name into
      `required-checks.yaml`, in the same commit as the job.
    - _Requirements: 9.15_

  - [x] 20.5 Make the task-completion check read the registry it is told about
    - File: `scripts/audit/task_claim_truth.py`
    - A task record asserting a landed Published_Checkpoint_Registry entry causes the check to
      read `infrastructure/ml/published_checkpoints.json`; if that file holds no validated
      non-placeholder entry, the check **fails naming the task record**. A task record is a claim,
      and an unchecked claim is how this project acquired the findings this spec exists to fix.
    - _Requirements: 9.10_

  - [x] 20.6 Write property test for task-record claims against the registry
    - `# Feature: decision-quality-proof, Property 74: A task record asserting a landed registry entry fails when the registry holds none`
    - File: `tests/verify/test_task_claim_registry_property.py`
    - Budget inherited from the root `conftest.py` profile.
    - Locus: `ci.yml::uplift-verify` fast step.
    - _Requirements: 9.10_

  - [x] 20.7 Render degradation on every surface that shows the agent's output
    - discharge: frontend.yml::quality step 8 (Vitest unit + property tests)
    - **DISCHARGED: run 36860316580 (SYNAPSE Frontend CI, sha ec0eb91, 2026-10-01), job `Lint • Typecheck • Unit` `success`; step 8: 128/128 files,
      727/727 tests** -- Property 75's file (`degradation-rendering.property.test.ts`) 16/16 and
      Property 42's file 10/10 (the previous run's one failure). Read per test file.
    - previously: run 36827018596 (sha 1ebb93e) -- step 6 `Biome lint` passed and step 8
      executed for the first time: 726 passed, 1 failed (Property 42, counterexample
      `"valueOf"`, repaired in `a985d04`).
    - previously: run 34686422478 (sha 27a74a3) -- step 6 failed, step 8 skipped.
    - **AUTHORED, NOT DISCHARGED, AND THE REASON IS MEASURED RATHER THAN ASSUMED.** The job that
      owns this leaf never ran the step that judges it. A skipped step is not a pass (I-7), so the
      mark stays `[~]` until step 8 executes and reports.
    - Files: `frontend/src/surfaces/` (the surfaces displaying Demand_Forecaster output)
    - What the console draws is a different subject from what the agent reports, which is why
      R9.16 is separate from R9.9 and separately testable. Every surface, not the primary one.
    - _Requirements: 9.16_

  - [x] 20.8 Extend the console degradation property to every surface
    - discharge: frontend.yml::quality step 8 (Vitest unit + property tests)
    - **DISCHARGED: run 36860316580 (SYNAPSE Frontend CI, sha ec0eb91, 2026-10-01), job `Lint • Typecheck • Unit` `success`; step 8: 128/128 files,
      727/727 tests** -- Property 75's file 16/16, Property 42's file 10/10. Read per test file.
    - previously: run 36827018596 (sha 1ebb93e) -- step 8 executed; Property 75's file 16 of 16,
      step red on Property 42 (repaired in `a985d04`).
    - previously: run 34686422478 (sha 27a74a3) -- step 8 skipped behind step 6.
    - `# Feature: decision-quality-proof, Property 75: The console renders degradation on every surface displaying the agent's output`
    - File: `frontend/src/surfaces/__tests__/degradation-rendering.property.test.ts` (extended,
      not new — task 1.1 commits this file and task 1.3 strips its per-call `numRuns`)
    - Budget inherited from `fc.configureGlobal` in `frontend/src/test/setup.ts` (task 1.2).
      **No per-call `numRuns` may be reintroduced here** — that would silently override the
      global for the whole file and undo 1.3.
    - Locus: `frontend.yml::quality`.
    - _Requirements: 9.16_

- [ ] 21. Checkpoint — is the confidence contract actually live?
  - deferred: operator decision 3=c: deferred to named follow-on spec .kiro/specs/forecaster-publication/ (named, not created)
  - formerly CI-gated on the E4 materialisation job named at task 20.4; now deferred (see the deferral line above)
  - Ensure all tests pass, ask the user if questions arise.
  - **This is a state check with three observable conditions, not a status report.** E4 is
    complete only when all three hold on a CI run, each read from the run's own output:
    1. **A real checkpoint resolves through the production serving path**, and the returned
       version string contains the sha recorded in `infrastructure/ml/published_checkpoints.json`
       (R9.1, R9.2). Resolved through the serving path, not located on disk.
    2. **`degraded` is false** on a forecast produced from Real_Data_Feed features, with the
       feature source not `FALLBACK` and conformal intervals present (R8.4, R9.3). All three
       terms, because that is what the expression says.
    3. **Confidence varies across SKUs** — at least two distinct values at four decimal places
       over at least three SKUs with distinct feature vectors (R9.4). A constant confidence above
       the HITL threshold makes I-5 inoperative, so this is the condition that decides whether
       the confidence contract means anything.
  - Also confirm before proceeding: C46 reports a status **derived from the fetched artifact and
    the committed record**, not the `DP_HF_REPO unset` SKIP (R9.11); the coverage recompute ran
    and did not report `unavailable` (R9.14); C38, C40 and C45 read a materialised artifact
    rather than skipping (R9.15); and the benchmark document carries no unconfirmed value
    rendered as fact (R8.8).
  - **A `SKIP` here is not a pass.** If the recompute is unavailable, or the checkpoint resolves
    but confidence is flat, report that plainly and repair it before E5. E5's headline number is
    only as good as the model behind it.

### Phase 5 — E5: measured uplift, the ratchet, and the external anchor (R7, R10)

- [ ] 22. E5 — run the powered experiment in the evaluating job, then ratchet the floor
  - `uplift_truth.py:494` already derives `EXIT_PASS` from `is_proven_uplift`, `:566` already
    routes a floor raise through `ratchet_to_measured`, `admit()` (`:382`) already rejects an
    inadmissible artifact, and `artifact_is_version_controlled` (`:187`) exists with `artifacts/`
    absent from both the tree and `git ls-files`. **The predicate is reachable and the
    measurement has never been taken.** C60's ledger row reads `SKIP — no uplift run was
    performed in this job`.
  - **Eight of R7's criteria are regression pins, not work,** and are named here so nobody
    implements them twice: R7.3-R7.6 are covered by the `_inadmissible` strategy in
    `tests/uplift/test_uplift_admissibility_property.py`; R7.7 by
    `test_substituting_the_proven_uplift_predicate_changes_the_exit_code`; R7.11 by predecessor
    Property 13; R7.13 by `test_uplift_floor_is_a_monotonic_data_gated_ratchet` and
    `test_declared_floor_holds_under_the_data_gate`; R7.18 by
    `tests/uplift/test_headline_fidelity_colocation_property.py`. Every one must still pass.

  - [x] 22.1 Regenerate the artifact in the generating job and co-locate the interval
    - discharge: uplift.yml::uplift-proof (the labelled `measure-uplift-proof` run, task 25)
      AND ci.yml::uplift-verify fast shard 1/4 plus the slow selection (Property 97, the E5
      suite's code half). Two subjects; both must report.
    - **DISCHARGED: both subjects reported at P5.** The labelled subject: run 41289052859
      (SYNAPSE Uplift Proof, sha 732ecd9, 2026-11-01), job 124796295692 `success`; the
      supervisor read `completed` after 3646.5 s, and `result.json` was regenerated in that job
      with its interval beside the headline (`paired_percentile_bootstrap`, [-4.4218,
      -4.3843]), C60 reported from the same run. The CI subject: run 41289022422 (SYNAPSE CI,
      sha 732ecd9), fast shard 1/4 785 passed and the slow selection 99 passed;
      `test_e5_suite_property.py` 165 PASSED per test id, clause (f) included; the aggregate
      `uplift-verify` `success`.
    - previously: last-checked run 41268752414 (sha 209c6dc) -- the labelled subject exceeded
      its bound (finding 116); the CI subject reported green at run 41268715083.
    - previously: last-checked run 36860454801 (sha ec0eb91) -- pre-change.
    - **AUTHORED, SESSION 12, with this re-scope recorded.**
      - ONE job of 240 minutes, on the primary cell unshocked, under
        `uplift.proof_supervisor`. The supervisor names exactly one of five states
        (Property 98) and refuses an artifact that already exists.
      - C60 is reported in report mode.
      - No replicate-block matrix:
        - unshocked E5 costs about 0.4 to 2 core-hours (inferred);
        - each per-shard run would be refused by INV-TW-002 (n >= 1000 per run).
      - `uplift.yml` drops `schedule` and `workflow_dispatch`: D12.2=a, and a
        dispatch 404s from a branch.
      - **The workflow half only.** The job's command names `--suite e5-primary`, which
        wave 2 adds. Until it lands, a labelled run fails at argument parsing, so the
        label is not applied before then.
    - Property 98 is `tests/uplift/test_proof_supervisor_property.py`: 19 fast tests
      (passed locally) and 6 slow tests (CI only).
    - **CODE HALF AUTHORED, SESSION 12 (wave 2, agent B1). Two subjects now discharge it.**
      - `uplift/e5_suite.py`: the primary cell unshocked, base seed 5001, and `E5_LOOP` at
        regret's cadence (`_cadence(24.0)` = 24 steps of 1 h) with `levers="reorders_only"`.
        Arms are `consensus`, E and E' (`tuned_static_in_sample`, a `NamedPolicy`).
        `e5_replicate_seeds` refuses any seed shared with B-prime's tuning or measurement seeds.
      - `uplift/bprime_record.py`: reads B-prime's committed record and refuses it by name, never
        defaulting, when a file is missing, a digest moved, or the cell, the replicates or the
        convergence are wrong. It carries B-prime's three arm means.
      - The record is committed byte-exact:
        - `docs/state/bprime/twin-regret-primary.json` is uplift.yml run 36860454801's
          `twin-regret-primary` artifact, re-downloaded, sha256 `d176e735...`;
        - `provenance.json` beside it carries the physics digest `dbedae9d...`;
        - `.gitattributes` exempts both from line-ending conversion, so the digest holds on
          every checkout.
      - The harness: `Scenario.world` reaches the engine; `LoopConfig.levers`; `RunScoped` tallies
        attached to each `ScenarioRun`; `run_arm_on_seeds` with seeds as given. Persistence is
        schema 3.
      - `python -m uplift.cli --suite e5-primary` refuses every flag the suite forbids before any
        replicate runs. It then re-measures arms E and E' at B-prime's seeds and writes
        `reproduction.json`, exact and never refused. Next it runs the harness, and it writes
        `result.json` and `dispatch.json` (R7.20, "recommendations, if executed").
        `uplift.yml` uploads all three.
      - Property 97 is `tests/uplift/test_e5_suite_property.py`: 150 fast tests (passed locally;
        30 s at `ci`) and 5 slow (CI only).
    - **WAVE 3, SESSION 12 (agent B4): the pathway probe runs in the E5 job (finding 109).**
      - Before the reproduction, the e5 suite probes a FRESH consensus arm over three states of
        the primary cell's twin. The one sampler, `e5_probe_observations`, moved out of the test.
      - It writes `pathway-probe.json`, or `pathway-probe-refused.json` naming why, and never
        refuses the E5 run.
      - It prints, beside the headline, each input's `changed/pairs` and the unresponsive inputs.
      - `uplift.yml` uploads both files. Property 97: 159 fast tests (passed locally; 33 s at `ci`).
    - **FINDING 110 (measured locally; the cost inferred).** Neither arm E nor E' pickles:
      `GroupParLevelReorder` holds a `mappingproxy`. Nor does the consensus arm (a local
      session-factory closure). Arm O and the scenario do. So `_run_arm_runs` logs
      `uplift_parallel_fallback` and E5 and the controls run sequentially.
      - Projected E5 is about 30 minutes:
        - the consensus arm at 1000 x 1.39 s, the Tier-2 replicate of cost-probe run 36860581054
          (sha ec0eb91; CORRECTED at P4 from 36860581040, that sha's skipped Uplift Proof run);
        - E and E' at 2 x 1000 x 0.116 s;
        - the reproduction, about 46 s.
      - The supervisor's bound is 225 minutes. The risk is a 1 s HITL wait per withheld decision:
        withholding all 24 decisions in every replicate would cost 6.7 hours. That cost-probe
        replicate withheld none. Not repaired; recorded so that an `exceeded_wall_clock` can be
        attributed.
    - **FINDING 111 (measured).** B-prime ran in `twin-regret`'s thin closure on numpy 2.4.6 (job
      110363093430). The E5 job's full closure installs numpy 1.26.4 last (slow-selection job
      120876556968's log), and numpy promises no Generator stream across versions. So the record's
      physics digest names a tree and does not show that the tree reproduces B-prime. The
      behavioural check is `reproduction.json`, exact per arm in the E5 job, and `positive.json` in
      the controls' thin closure. A non-reproduction is printed beside the headline, not hidden.
    - **FINDING 104 (read).**
      - In report mode, `uplift-truth.json` carries `registry_status: FAIL` beside
        `exit_code: 2` and `outcome: unavailable`.
      - The reason: in the generating job, an unavailable measurement is a FAIL.
      - Task 25 cites `outcome`, never `registry_status`, so decision 1=a is not
        misread as a regression.
    - **RE-SCOPED 2026-09-29 (session-11 plan, operator-approved).** Reachable, attributable and
      affordable (finding 70):
      - label trigger `measure-uplift-proof`; checkout `github.event.pull_request.head.sha`;
        export `SYNAPSE_REVISION` (`harness.py` and `uplift_truth.py` read it before
        `GITHUB_SHA`);
      - a matrix over scenario x replicate block with parallel workers per job, and an aggregator
        proving in-run that the shards cover every replicate exactly once (G5);
      - `--duration-hours 24`, and the four named failure states (R7.2);
      - sized from 13.7's cost probe; escalate to the GCP window (ADR-036) rather than cut
        replicates below INV-TW-002;
      - C60 records `unavailable` by decision (finding 71), and consensus recommendations are
        applied per decision Q2=a.
    - **FINDING 70 (session-11 review, read not measured unless stated).** `uplift-proof` runs
      only on schedule/dispatch, and dispatch 404s from this branch; its cost is unmeasured -- a
      test docstring's ~20 s per Tier-4 decision implies ~400 core-hours at 1000 x 3 shocked
      scenarios x 24 decisions, and `LoopConfig` defaults to a 4 h horizon.
    - **FINDING 74 (session-11 review, read not measured unless stated).** `uplift.yml` checks
      out with no `ref:` (`:188`, `:316`), so a labelled run measures the synthetic MERGE commit
      while its disclosure step (`:336`) reports `pull_request.head.sha`; the two trees are
      identical only while `origin/main` is an ancestor of the head (verified true in session 11
      at `da46ec5`). Repair: every labelled job checks out
      `ref: ${{ github.event.pull_request.head.sha }}` (wave 3 lands it for `twin-regret`;
      `regenerate-truth-docs.yml:163` has the same shape).
    - Text below is retained as the record; where it conflicts with the re-scope above, the re-scope governs.
    - File: `.github/workflows/uplift.yml`
    - `uplift-proof` runs the harness to regenerate the artifact in the **same** job that
      evaluates the gate (R7.1). The reason the obligation is scoped to that job and not to every
      pull request: C60 is also evaluated by `verify_claims` with `generating_job=False`, and
      obliging that path to run the harness would make every pull request a category-4 workload,
      contradicting I-0 and AD-9.
    - The reported headline carries its **interval at `1 - alpha`** (R7.14) alongside its
      replicate count per arm and its Fidelity_Report (R7.18) in the same output.
    - A harness that **fails to start, exits non-zero, exceeds the job's wall-clock bound, or
      produces no artifact at the declared path** records a non-passing result **naming which of
      those four states occurred** (R7.2). Four states, four distinct messages — "the run failed"
      is not one of them.
    - Preserve task 17.9's `--gate C60` step. With an admitted passing artifact present, its
      outcome moves from `indeterminate` to `falsified`; that transition is the evidence R7.9
      asks for.
    - _Requirements: 7.1, 7.2, 7.14, 7.18_

  - [x] 22.2 Declare the job that is the only place C60 can pass
    - discharge: truth-gates.yml::truth-gates ("Required-check declaration resolves to
      real jobs" and "Declared-blocking steps propagate their exit status")
    - **DISCHARGED: run 40095429848 (SYNAPSE Truth Gates, sha b3a98a8, 2026-10-24),
      steps 10 and 11 `success`.** "Declared-blocking steps propagate their exit status"
      read 455 steps, and "Required-check declaration resolves to real jobs" read 32
      declared jobs.
    - previously: last-checked run 40086235844 (sha d8aafe6) -- step 5 failed on C56 alone.
    - previously: last-checked run 38298457581 (sha ecf517b) -- pre-change.
    - **AUTHORED, SESSION 12.** `uplift-proof` is declared `all_steps` and filed as
      `ineligible/conditioned-off-pull-request` (conflict U).
    - Local reads (measured):
      - `workflow_shape_truth` pass (455 steps);
      - `required_checks_truth` pass (32 jobs);
      - `command_path_truth` pass (41 commands).
    - Predicted for P1: both steps are SKIPPED behind the C56 failure that 24.1's
      README counts cause. So this leaf discharges at P2.
    - Files: `infrastructure/quality/blocking-steps.yaml`,
      `infrastructure/quality/required-checks.yaml`
    - `uplift.yml` appears in **neither** file today, and the omission is **invisible**:
      `required_checks_truth.RULES` has no completeness rule, so nothing fails for an unmentioned
      workflow. The workflow's header promises "No `|| true`, no `|| echo`, no `; exit 0`, no
      `continue-on-error`" as prose no gate reads, and `blocking-steps.yaml`'s own note records
      that the advisory-name rule "is evadable by renaming the step" while a declaration is not
      (R7.15).
    - The `required-checks.yaml` entry goes under `ineligible` with reason **`post-merge`** —
      `uplift-proof` is structurally ineligible for `required:`, not merely undeclared, because
      that file's eligibility rule admits only checks produced by every pull request to `main`
      while `uplift.yml` carries only `schedule` and `workflow_dispatch`. `ineligible[].reason` is
      a closed six-value enum and `post-merge` already fits it (the `deploy-to-vm` precedent), so
      no schema change is needed. **R7.10's stated purpose is unreachable via branch protection;
      the declaration is what makes the gap visible** (R7.10).
    - Same commit as any step name it declares — `required_checks_truth` resolves declared names
      against the workflow tree, and either half alone is a red gate.
    - _Requirements: 7.10, 7.15_

  - [ ] 22.3 Ratchet `UPLIFT_FLOOR` to the measured lower bound, and move its pin with it
    - deferred: only act when C60 can pass; C60 cannot reach proven in CI because fidelity is unknown by operator decision 1=a (finding 71, requirements R7)
    - **FINDING 71 (session-11 review, read not measured unless stated).** `is_proven_uplift`
      requires `within_fidelity_bound is True` (`uplift/uplift_floor.py:140`), which only
      `digital_twin/sync/divergence_monitor.py:118` can set and which never runs in CI, so C60
      cannot reach proven there.
    - formerly CI-gated on uplift.yml::uplift-proof; now deferred (see the deferral line above)
    - Files: `uplift/uplift_floor.py`,
      `infrastructure/quality/ratchets.json`,
      `infrastructure/quality/doc-number-pins.yaml`
    - `uplift/uplift_floor.py:47` is `UPLIFT_FLOOR: float = 0.0`, and its docstring is honest
      about why: "before the harness has produced and committed a verified positive result, the
      honest floor is 'no proven uplift yet'". `gate-mutations.yaml` records that a complete
      powered in-bound run measuring `0.0` against a floor of `0.0` is **exit 2, not a pass**.
    - The raise is admitted **only** through `ratchet_to_measured` against a `PoweredProof` built
      from an artifact regenerated in the same job (R7.12), and takes `interval.low` per task
      17.5 — never the point estimate. Any proposed value below the committed one is rejected;
      the floor is a monotonic ratchet (R7.13, already enforced).
    - The `ratchets.json` entry and the `doc-number-pins.yaml` pin move **with the value or not
      at all**, and the pin's extractor is verified by running it (task 8.3).
    - **This sub-task runs only if the measurement supports it.** A null or negative headline
      leaves the floor at `0.0` and is reported as such. See task 25.
    - _Requirements: 7.12, 7.13_

- [ ] 23. E5 — ADR-056, the log coordinate, the export, and the same-run publication
  - **DISPOSITION, 2026-09-11 -- ALL ELEVEN LEAVES DEFERRED TO A FOLLOW-ON SPEC BY OPERATOR
    DECISION. THEY STAY `[ ]`, AND NO NEW FILE IS CREATED HERE.**
    - **The reason, recorded rather than implied.** R10 is **tamper-evident publication
      infrastructure**, and that is orthogonal to whether consensus produces better decisions --
      the question every other element of this spec measures. It is also **blocked on OQ-4**, the
      un-superseded ADR whose three named mechanisms disagree (23.1).
    - **Deferred, not dropped, and not silently re-scoped (I-7).** The deferral sits at the parent
      so the census reads eleven open leaves with a stated reason. The follow-on spec is named by
      the operator when it is created; this body invents no name for it.
    - Task 25's claim clause -- "the audit chain independently verifiable by a party holding no
      credential from this project" -- moves with this deferral and must not be read as satisfied.
  - Implements **AD-20**. C67's ledger row: `SKIP — chain=unverifiable, 0 anchor file(s)`.
    `infrastructure/audit_anchors` does not exist anywhere in the tree, and **it will read SKIP on
    Linux CI too** — this is not another C44 (A-3). Do not spend a debugging pass expecting it to
    flip by changing platform.
  - **R10 carries a deploy precondition no other requirement has.** `anchor_today` returns
    `EXIT_UNAVAILABLE` when the chain holds no row with a non-null `current_hash`, and
    `publish-audit-anchor.yml` skips the anchor step entirely when `SYNAPSE_AUDIT_DSN` is unset
    (`:80-84`). R10 needs a reachable audit database holding at least one hashed consensus row;
    it cannot be validated by landing it in CI the way R1-R4 can.
  - **Three non-goals bind this task.** Do not build or operate a transparency log — a log this
    project runs is a log this project can rewrite. Do not introduce key material; the precedent
    is keyless workflow-identity signing (`cd.yml:86-94`, `id-token: write` plus GitHub OIDC). Do
    not extend the guarantee past the anchored head; `scope_to_anchor` excludes later appends
    deliberately.

  - [ ] 23.1 Write ADR-056 superseding ADR-033, before any anchor is published
    - deferred: deferred to named follow-on spec .kiro/specs/external-audit-anchor/ (named, not created); open obligation is ADR-056 superseding ADR-033
    - Files: `docs/adr/ADR-056-external-audit-anchor.md` (new),
      `docs/adr/ADR-033-audit-chain.md` (superseded header only)
    - **OQ-4 is an ADR-level conflict, not a naming slip.** The mechanism is named three times
      and the three disagree: ADR-033 (`:38-42`) decides on a public **GitHub Releases** artifact;
      `publish-audit-anchor.yml` is titled and built for **Rekor** (keyless `cosign sign-blob`
      against public Sigstore); `docs/state/CURRENT.md:167` (C25) records **Rekor and
      OpenTimestamps as unimplemented candidates** with the row **PARTIAL**.
    - **I-1 is not the unresolved point.** Rekor introduces no paid dependency and no new
      dependency class — ADR-033's rejection is of a *notary timestamping service* that "costs
      money", which does not reach a free transparency log, and this repository already depends on
      public Sigstore for image signing (`cd.yml:86-94`, `cd-gcp.yml:200-207`). The unresolved
      point is the **un-superseded ADR**.
    - **The field is narrower than OQ-4's three candidates.** GitHub Releases fails R10.1's
      independent-timestamp clause: a release asset carries no timestamp the log itself asserts,
      and it can be deleted or replaced, so it satisfies neither "appends entries without
      permitting their removal or modification" nor "returns an entry timestamp the log itself
      asserts rather than one the publisher supplies". That leaves **Rekor or OpenTimestamps**.
      ADR-056 records the choice, the R10.6 zero-cost argument at one anchor per UTC day, and the
      supersession — **before the first publication**, which is task 23.10.
    - ADR-054 is the highest committed and ADR-055 is claimed by the Decision_Relevance_Record, so
      056 is the next free identifier.
    - _Requirements: 10.1, 10.6_

  - [ ] 23.2 Record the log coordinate on `AnchorRecord`, nullably
    - deferred: deferred to named follow-on spec .kiro/specs/external-audit-anchor/ (named, not created); open obligation is ADR-056 superseding ADR-033
    - File: `orchestrator/audit/anchorer.py`
    - Add `log_entry_id: str | None` and `log_inclusion_proof: str | None`. **Both nullable, and
      the nullability is a requirement rather than a convenience:** `AnchorRecord.from_payload`
      must keep reading anchors published before the fields existed, because refusing to read an
      older anchor would destroy evidence.
    - The anchor commits to the `current_hash` of the last row with a **non-null** `current_hash`
      in canonical walk order, and records the instant (R10.2). That definition is pinned in three
      places that already agree — `anchorer.py:24`, `anchorer.select_head` (`:355`) and
      `packages/tests/strategies_audit.py::head_hash` (`:279-280`) — so a trailing run of legacy
      null-hash rows (E-S9-01) does not move it. **Do not redefine the head as "final position":**
      `scope_to_anchor` would then report `reachable=True` on a truncated presentation, R10.3
      would be voided, and nothing would fail (`chain_walk.py` convention 5).
    - `make_canonical_row` is **untouched** and its literal-digest test
      (`packages/tests/test_audit_chain.py`) is unchanged — the anchor commits to `head_hash` only
      and is a file, not a row, so the anchoring path needs no row change at all (I-4, E-S9-02,
      R10.7). E-S9-03's compact canonical bytes with no trailing newline
      (`anchorer.py:219-220`) are preserved, because that is what makes two anchors of the same
      head byte-identical and a signature cover a deterministic blob.
    - **Unverified, and stated as such:** whether `cosign sign-blob` as invoked
      (`--yes --output-signature --output-certificate`, cosign v2.4.0) already uploads to Rekor,
      and whether a `--bundle` output is required to capture the inclusion proof, are properties
      of an external tool. Confirm against the pinned cosign release; do not assume either way.
    - _Requirements: 10.2, 10.7, 10.8_

  - [ ] 23.3 Add the external-entry freshness rule, preserving the fail-versus-unavailable split
    - deferred: deferred to named follow-on spec .kiro/specs/external-audit-anchor/ (named, not created); open obligation is ADR-056 superseding ADR-033
    - File: `scripts/audit/anchor_truth.py`
    - No entry identifier and no inclusion proof after the publisher's declared retry budget is
      exhausted -> **unavailable naming the log and the failure reason**, never a pass (R10.4).
      Retries come from `synapse_common.retry` (jittered), not a hand-rolled loop.
    - Newest external entry older than
      `audit-chain-bounds.yaml::anchor_freshness.max_age_hours` (a committed `48`) ->
      **unavailable naming the entry age and the bound** (R10.5). The bound is **read**, not
      inlined: `load_anchor_settings` raises `SettingsUnavailableError` rather than defaulting.
    - **The rule split is deliberate and "exit non-zero" is too loose:** `no-anchor` and
      `stale-anchor` map to exit 2 (`unavailable`); `unreadable-anchor`, `non-canonical-anchor`
      and `anchor-dir-drift` map to exit 1 (`fail`) — the module's own table (`:25-29`) and
      `_EXIT_CODES` (`:91`) agree, and `:35` gives the reason: "we are not anchored" and "the
      anchor we have is broken" are two different repairs.
    - This scope is the **external** entry only; the local half is `purpose-achievement-audit`
      R6.11. Also drop the stale docstring line at `:6` claiming the daily anchor "had no
      scheduled caller" — that caller landed in `publish-audit-anchor.yml`.
    - **Preserve the reporting vocabulary.** `AnchorTruthReport.chain_status` is
      `Literal["anchored", "unverifiable"]` and **neither value is `verified`** (`:204`); a PASS
      means a fresh commitment exists to walk against, never that the chain is intact.
    - _Requirements: 10.4, 10.5_

  - [ ] 23.4 Write property test for external anchor freshness
    - deferred: deferred to named follow-on spec .kiro/specs/external-audit-anchor/ (named, not created); open obligation is ADR-056 superseding ADR-033
    - `# Feature: decision-quality-proof, Property 78: External anchor freshness is unavailable on absence and on staleness, and a back-dated anchor is non-passing`
    - File: `tests/verify/test_external_anchor_freshness_property.py`
    - Budget inherited from the root `conftest.py` profile.
    - Locus: `ci.yml::uplift-verify` fast step.
    - _Requirements: 10.4, 10.5, 10.10_

  - [ ] 23.5 Add the chain presentation a third party can actually be handed
    - deferred: deferred to named follow-on spec .kiro/specs/external-audit-anchor/ (named, not created); open obligation is ADR-056 superseding ADR-033
    - File: `orchestrator/audit/presentation.py` (new)
    - `ChainPresentation` carries the exported snapshot in canonical walk order with the linkage
      hashes **and** the hashed content fields, plus the committed migration boundary
      (`audit-chain-bounds.yaml`, `2026-05-24T11:32:51Z`, `:31`), the walk bounds
      (`max_rows: 5000000`, `max_wall_clock_seconds: 900`, `:70-71`) and the hash-construction
      rule including the canonical-JSON settings and the genesis prev-hash convention.
      `ExternalLogEntry` carries the log's own entry id, timestamp and inclusion proof — **the
      timestamp the log asserts, not the publisher's**, because `AnchorRecord.anchored_at` is
      written by the publisher (`:207`) and a self-asserted timestamp does not support the
      freshness half of the claim.
    - **Why content fields and not just hashes:** a presentation carrying only
      `prev_hash`/`current_hash` lets a verifier check `LINKAGE` and `HEAD_UNREACHABLE` and
      **not** whether a row's content was altered, which is most of what R10 is for.
    - **One disclosure consequence, recorded not resolved:** exporting the canonical rows exports
      operational decision content (`decision_id`, `tier`, `selected_action`, `pareto_weights`,
      `confidence`, `proposals`, `audit_trace`). The export is produced as a workflow artifact
      with a retention period; whether it is attached to a public release is an **operator
      decision**, recorded alongside OQ-4. Whether these rows contain anything a policy would
      classify as restricted **could not be established statically and must not be assumed either
      way.**
    - _Requirements: 10.3_

  - [ ] 23.6 Add `verify-export`, calling the same walker the DSN path calls
    - deferred: deferred to named follow-on spec .kiro/specs/external-audit-anchor/ (named, not created); open obligation is ADR-056 superseding ADR-033
    - File: `orchestrator/audit/cli.py`
    - `verify-export --presentation PATH --anchor PATH --log-proof PATH --bounds PATH` constructs
      `ChainRow` values from the export and calls the **same** `chain_walk.walk` — one walker,
      "never reimplemented and never modified", as that module's own docstring insists. Verdict
      vocabulary is the committed three values: `chain-intact`, `chain-rewritten`,
      `chain-unverifiable`.
    - Today `verify` accepts only `--dsn`, `--since`, `--max-rows`, `--timeout` and `--head`
      (`:540-568`), so an external verifier would need **live credentials to this project's
      Postgres** — worse than the trust assumption R10 exists to remove. The offline path takes
      no credential and reads no version-control history.
    - A presentation larger than the committed bound is reported `not_verified` **naming the
      bound**, not silently truncated.
    - _Requirements: 10.3_

  - [ ] 23.7 Write property test for the export round-trip and truncation detection
    - deferred: deferred to named follow-on spec .kiro/specs/external-audit-anchor/ (named, not created); open obligation is ADR-056 superseding ADR-033
    - `# Feature: decision-quality-proof, Property 76: The anchor commits to the head, and the export round-trips with truncation detectable`
    - File: `tests/verify/test_chain_presentation_export_property.py`
    - Budget inherited from the root `conftest.py` profile.
    - Locus: `ci.yml::uplift-verify` fast step.
    - _Requirements: 10.2, 10.8_

  - [ ] 23.8 Write property test for offline verification totality
    - deferred: deferred to named follow-on spec .kiro/specs/external-audit-anchor/ (named, not created); open obligation is ADR-056 superseding ADR-033
    - `# Feature: decision-quality-proof, Property 77: Offline verification is a total three-valued function of the public inputs alone`
    - File: `tests/verify/test_offline_verification_totality_property.py`
    - "Of the public inputs alone" is the load-bearing clause: the function must be total over
      anchor bytes, log timestamp and inclusion proof, presentation, boundary and bounds — with no
      database reachable and no repository history read.
    - Budget inherited from the root `conftest.py` profile.
    - Locus: `ci.yml::uplift-verify` fast step.
    - _Requirements: 10.3_

  - [ ] 23.9 Add the `chain-export` job where a database exists
    - deferred: deferred to named follow-on spec .kiro/specs/external-audit-anchor/ (named, not created); open obligation is ADR-056 superseding ADR-033
    - Files: `.github/workflows/integration.yml`,
      `infrastructure/quality/blocking-steps.yaml`,
      `infrastructure/quality/required-checks.yaml`
    - `integration.yml` is the workflow that has Postgres (its `audit-chain-tamper` job is the
      precedent). The job reads the ordered snapshot, scopes it to the anchored head with
      `scope_to_anchor`, and writes the canonical presentation as a retained workflow artifact.
    - Same-commit declaration coupling: step names into `blocking-steps.yaml`, job name into
      `required-checks.yaml` with its eligibility reason recorded.
    - _Requirements: 10.3_

  - [ ] 23.10 Make publication reachable, and prove the freshness check can fail
    - deferred: deferred to named follow-on spec .kiro/specs/external-audit-anchor/ (named, not created); open obligation is ADR-056 superseding ADR-033
    - Files: `.github/workflows/publish-audit-anchor.yml`,
      `infrastructure/quality/blocking-steps.yaml`
    - **Two independent defects, one fix.** `anchor` runs on `schedule`/`workflow_dispatch`,
      `publish` runs on `push`/`workflow_dispatch`, and there is **no `needs:` anywhere in the
      file** — so on `workflow_dispatch` both run concurrently and `publish`'s
      `git diff --name-only HEAD~1 HEAD` (`:147`) cannot see an anchor `anchor` has not committed
      yet, `files=` is emitted empty (`:150`), and **every signing step is skipped on a job that
      reports green**. The file discloses the other half itself (`:127-134`): the `anchor` job
      pushes with `GITHUB_TOKEN` and GitHub does not trigger workflows from such a push. Only a
      human hand-commit reaches the signing steps today.
    - `publish` gains `needs: anchor` and an `if:` admitting the dispatch and schedule paths;
      `anchor` emits the written anchor's path as a **job output** and `publish` signs exactly
      that. The `push` trigger is retained for hand-landed anchors, and on that event `anchor` is
      skipped and the diff path is used — so the two modes become explicit rather than accidental
      (R10.9).
    - Add the **falsifying** probe: an anchor back-dated beyond the committed freshness bound
      drives the anchor-freshness check to a **non-passing** result (R10.10). This discharges an
      obligation `gate-mutations.yaml` assigns to this workflow and nobody owns — its C67 entry
      classifies the check `reporting_tools` (`:373-374`), excludes it from `declared_gates: 14`,
      and records that the real proof of C67 "is empirical and belongs to the publishing
      workflow". The Falsification_Sweep **structurally cannot probe C67**, which is why R10.10
      exists rather than a `gates:` declaration. A probe that only confirms green proves nothing
      (I-7).
    - Declare the producing-and-publishing job in `blocking-steps.yaml` **in the same commit as
      the steps** (R10.11). The workflow's header asserts that "The freshness step propagates its
      exit status deliberately" (`:26`) — unpoliced prose, the same defect shape R7.15 fixes for
      `uplift.yml`. Adding steps here without the declaration **widens C64's blind spot**.
    - _Requirements: 10.9, 10.10, 10.11_

  - [ ] 23.11 Write property test for same-run publication
    - deferred: deferred to named follow-on spec .kiro/specs/external-audit-anchor/ (named, not created); open obligation is ADR-056 superseding ADR-033
    - `# Feature: decision-quality-proof, Property 79: The anchor is published in the run that produced it`
    - File: `tests/verify/test_anchor_same_run_publication_property.py`
    - Budget inherited from the root `conftest.py` profile.
    - Locus: `ci.yml::uplift-verify` fast step.
    - _Requirements: 10.9_

- [ ] 24. Register every new check, then generate the documents that report them
  - **Order is the whole point of this task.** A generated ledger written before the last
    registration lands is a projection of a registry that no longer exists, and the next
    execution diffs against it. Generation is therefore last, after every `@register` in both
    halves.

  - [x] 24.1 Assign identifiers and complete the registrations
    - discharge: truth-gates.yml::truth-gates (the registry executes C76)
    - **DISCHARGED: run 40095429848 (SYNAPSE Truth Gates, sha b3a98a8, 2026-10-24),
      all 12 steps `success`.** Step 5 executed C76 with `TOTAL=68 REGISTERED=68`. Steps 7
      and 8 confirmed the README and CURRENT.md counts that the one added check moves.
    - previously: last-checked run 40086235844 (sha d8aafe6) -- step 5 failed on C56 alone.
    - previously: last-checked run 38298457581 (sha ecf517b) -- pre-change.
    - **AUTHORED, SESSION 12.**
      - C76 is registered; the identifier was re-derived (the highest was C75).
      - The README and CURRENT.md counts move: one more check and one more SKIP.
      - C56 reads red until 24.2 lands, as finding 73 predicts.
    - **RE-SCOPED 2026-09-29 (session-11 plan, operator-approved).** Registers C76
      `benchmark_truth` only, which reports `unavailable` (M5 declined); `uplift_staleness_truth`
      is deferred with 17.7. Lands in the SAME session as 24.2 (finding 73).
    - **FINDING 73 (session-11 review, read not measured unless stated).** Registering a check
      moves the README headline counts C56 pins, so a registration landed sessions before its
      regeneration keeps `quality-gates` red in between.
    - Text below is retained as the record; where it conflicts with the re-scope above, the re-scope governs.
    - Files: `scripts/audit/verify_claims.py`,
      `infrastructure/quality/required-checks.yaml`
    - **C75 is the highest registered identifier, so the next free one is C76.** Verified by
      reading `verify_claims.py`'s `@register` calls: C73 `check_sweep_budget` (5.3), C74
      `check_dataset_licence` (7.2), C75 `check_pin_extractors` (8.3). The first half therefore
      registered **three** new checks, not one — the dataset-licence check and
      `pin_extractor_truth` are **no longer owed**, and attempting to register them again would
      collide. This half registers `benchmark_truth` (19.4) and `uplift_staleness_truth` (17.7).
      This count has now been stale twice (first "C72 is highest", then "C73 is highest"), so
      **re-derive it against the `@register` calls at implementation time** rather than trusting
      this paragraph either.
    - `scripts/audit/spec_ledger_census.py` is deliberately **not** registered. It is local
      session hygiene, and registration precedes generation (this task's own rule); if it should
      become a check, it takes an identifier here, in landing order, with the
      `blocking-steps.yaml` and `required-checks.yaml` entries in the same commit.
    - Do **not** declare falsification mutations for the new checks in this task. The 49
      undeclared operators stay undeclared: forty-nine unverified declarations convert a visible
      gap into false assurance, which is the trade I-7 forbids (R1.9, R1.10, and the spec's own
      non-goal).
    - _Requirements: 9.12_

  - [x] 24.2 Regenerate the ledger, the gate surface and the README from one execution
    - discharge: regenerate-truth-docs.yml::regenerate (labelled, on the head carrying C76)
      -- its artifact committed unedited
    - **DISCHARGED: regenerate-truth-docs run 40086253239 (sha d8aafe6) `success`, its
      artifact committed unedited at `b3a98a8`, and steps 7 and 8 of
      run 40095429848 (SYNAPSE Truth Gates, sha b3a98a8, 2026-10-24) `success`.**
      They read `readme-gen: OK` at 56 PASS / 0 FAIL / 0 PARTIAL / 12 SKIP / 68 TOTAL, with
      C56 SKIP in that nested execution, and `ledger-gen: OK` at 68 rows. Step 9 matched
      GATE_SURFACE.md at 689 rows.
    - previously: last-checked run 40086253239 (sha d8aafe6) -- the regeneration itself,
      before its artifact was committed.
    - Session 12: `docs/state/GATE_SURFACE.md` was rewritten LOCALLY with
      `gate_surface --write`, a LOCAL gate. The ledger and the README cannot be,
      because `ledger_gen` and `readme_gen` are never run locally.
    - Files: `docs/state/CURRENT.md`, `docs/state/GATE_SURFACE.md`, `README.md`
    - Run `python -m scripts.audit.ledger_gen --write`, then
      `python -m scripts.audit.gate_surface --write`, then `readme_gen --write` (task 4.2),
      passing the single nested `--counts-json` payload so one registry pass serves every consumer
      and the documents cannot state different numbers for one execution.
    - The commit that publishes a checkpoint **includes** the ledger's generated region as
      projected by one Check_Registry execution at that revision, so every changed check status is
      **generated rather than transcribed** (R9.12). Nothing inside the markers is hand-edited,
      and every byte outside them survives.
    - _Requirements: 9.12_

- [x] 25. Final checkpoint — state the claim, and state it honestly
  - discharge: uplift.yml::uplift-proof
  - **DISCHARGED: run 41289052859 (SYNAPSE Uplift Proof, sha 732ecd9, 2026-11-01), job
    124796295692 `success`.** The supervisor read `completed` after 3646.5 s, the artifact was
    regenerated in the job that evaluated it, and every number below is read from that run's
    `uplift-proof` artifact unless it names another run. The claim is stated once, here;
    `HANDOFF.md` points to it.
  - **THE CLAIM (2026-11-01), as the re-scope below requires. Recommendations, if executed.**
    - **On the declared twin's primary cell, unshocked, the consensus arm's recommendations, if
      executed, cost 4.40 objective units MORE per 24-hour replicate than the tuned control E:
      headline -4.4026, 95% interval [-4.4218, -4.3843] (paired percentile bootstrap, 2000
      resamples), verdict `baseline_wins`.** The run is complete: 1000 replicates per arm, 0
      failed, `incomplete: false`. Arm means: consensus 6.883 (sd 0.266), E 2.480 (sd 0.307),
      E' 2.480 (sd 0.306). E' - E is -0.0008, so the winner's-curse guard finds nothing.
    - **The cause, stated beside the number and never in place of it (the pre-commitment).**
      The consensus arm applied NONE of its 24000 binding decisions: `dispatch.json` records
      24000 `untranslatable` and a dispatch rate of 0.0. Its pathway probe found all three
      world inputs unresponsive, 0 of 3 pairs changed for each. Finding 112 is why: every agent
      reads its request one level too shallow, so the Inventory Sentinel always reorders
      `SKU001`, which the primary world does not stock (finding 113). The arm therefore ran the
      do-nothing physics, and its 6.883 sits beside B-prime's no-op mean of 6.870. This measures
      the system as wired today. It says nothing about consensus whose agents read the request.
    - **The instrument.** The Power_Report (`docs/state/uplift-power-report.json`, committed at
      P5) describes this revision: harness revision `0dd399e2...`, equal to the tree's digest.
      It states a minimum detectable effect of 0.0235 at n = 1000 (alpha 0.05, detection 0.8),
      far below 4.40. The controls (run 41268743674): negative `pass` (0 of 20 proven gains),
      positive `detected` (E - O [0.1875, 0.2200]), and agreement `harness_mis_measuring`
      under R6.4. That verdict stands as recorded; its cause, measured at P5, is the seed sets,
      because clause (f) shows the harness prices arm O exactly as B-prime's path does
      (finding 117).
    - **B-prime.** Arms E and E' reproduced B-prime's means exactly in this job (seeds 0..199),
      and arm O did in the controls' job. B-prime's split and its ceiling are ADR-055 D2.9's.
    - **Unavailable by decision, and not claimed:** fidelity and C60 (decision 1=a; this run's
      C60 report reads `unavailable`, exit 2, with no `kl_divergence` recorded); M5 (C74,
      declined); the audit anchor (task 23, deferred); the published model (20.3 and 21,
      deferred). So this is a TWIN result in objective units, bounded by a fidelity that is
      `unknown`.
    - **The retained conditions below, each answered:** the `--gate C60` probe reads
      `falsified` in every sweep since P2 (operator `untrack-the-evidence-path`); `uplift.yml`'s
      steps are declared in `blocking-steps.yaml` and its jobs filed `ineligible` (conflict U);
      the publish-audit-anchor half went with task 23; `ratchets.json` carries 16.2's three
      thresholds and 10.4's margin, and `ratchet_truth` finds every clause holding while 23 of
      its 27 entries read SKIP for want of a measurement, which is not a pass. This session did
      not re-audit 8.2's, 12.x's or 13.x's thresholds against `ratchets.json`. The ledger, the
      gate surface and the README are projections of one execution (task 26; `ledger_gen` and
      `readme_gen` `[OK]` at P5).
  - Narrowed 2026-09-29: the publish-audit-anchor.yml half is dropped because task 23 is deferred.
  - **RE-SCOPED 2026-09-29 (session-11 plan, operator-approved).** The claim is a measured TWIN
    result in objective units against the named tuned control E of the primary cell, with its
    interval, the controls, the Power_Report, the B-prime split, and the pathway and dispatch
    facts, worded "recommendations, if executed" (Q2=a). It lists every item unavailable by
    decision: fidelity/C60, M5, the audit anchor, the published model.
  - Text below is retained as the record; where it conflicts with the re-scope above, the re-scope governs.
  - Ensure all tests pass, ask the user if questions arise.
  - **The claim this spec exists to support**, and the conditions under which it may be stated:
    a headline uplift with its interval at `1 - alpha`, from a **complete** run at
    `MIN_POWERED_REPLICATES` per arm, **within** the fidelity bound, regenerated in the job that
    evaluated it, on a twin whose KPIs are demonstrably sensitive to the decisions under test
    (E2a/E2c), measured by an instrument shown able to see an effect of that size (E3), over a
    model trained on non-synthetic data and scored against an external benchmark (E4), with the
    audit chain independently verifiable by a party holding no credential from this project (E5).
    Every one of those clauses is a task above. None may be assumed.
  - **BINDING NOTE, 2026-09-12 -- THIS CLAIM MAY NOT BE DENOMINATED AGAINST THE INCUMBENT ARM.**
    Task 28.5 measures most of the regret as baseline mis-tuning, so the honest baseline is the
    **tuned control at `s=20, S=30`**. Stating this claim against the incumbent is now
    **forbidden**. Mark unchanged; ADR-055 **D2.7** carries the reasoning.
  - **Pre-commitment, made here and binding before the number is known.** If the measured uplift
    is null or negative, **it is reported as null or negative.** The floor stays at `0.0`, no
    headline is published as a gain, and the result is written up as a finding rather than
    reframed, re-run at a different replicate count until it moves, or held back pending a
    "better" configuration. A null from a **validated** instrument on a **decision-relevant**
    world is a real finding, and it is worth more than the tautological PASS it replaces: before
    this spec, C60 could only ever report `SKIP`, and `uplift/uplift_floor.py:47`'s `0.0` floor
    meant a measured zero compared against zero was exit 2 — a number that could not fail because
    nothing had ever been measured.
  - **Two guards on reading the number, both already implemented above.** A null while any KPI in
    the R5.33 objective is recorded under R5.34 as not observably sensitive is **inconclusive**,
    not confirmation (task 10.5). And no headline may be published at all while no Power_Report
    describes the harness revision under measurement (task 17.3) — an unpowered null is not
    evidence of absence, and a Power_Report describing a superseded revision does not license
    publication.
  - Also confirm: the `--gate C60` probe reports **`falsified`**, not `indeterminate` (task 17.9
    plus 22.1); `uplift.yml` and `publish-audit-anchor.yml` both appear in
    `blocking-steps.yaml`, and `uplift.yml`'s job appears in `required-checks.yaml` under
    `ineligible`/`post-merge`; every threshold committed in tasks 16.2, 22.3 and the first
    half's 8.2/10.4/12.x/13.x has a `ratchets.json` entry whose extractor was verified **by
    running it**; and the ledger, the gate surface and the README are projections of one
    execution rather than three transcriptions.

### Phase 6 — adopted debt. Registered in session 2q, sequenced BEFORE session 2.

> **Both parents carry work this spec did not author and has now adopted, with the operator's
> explicit decision on each.** Their identifiers are last because renumbering would break
> `task_claim_truth`, this file's own cross-references and other specs' citations. **Their
> execution order is not their id order** — precedent is checkpoints A–D, which fire before the
> work they gate. `SESSION_PROTOCOL.md`'s batch table places **session 2r** before session 2 and
> states why.

- [ ] 26. Regenerate the projected documents — the repair half of the three generators
  - **Adopted by operator decision in session 2q**, from the two options put to them: run the
    generators locally (~30 minutes of full-core CPU, category 3/4 under I-0) or add a CI job that
    runs them on a runner and uploads the result. The second was chosen.
  - **The drift is NOT this spec's authorship.** `README.md`'s generated headline claims
    `PASS 51 / FAIL 3 / SKIP 10 / TOTAL 64` while the suite reported `54 / 2 / 11 / 67` at sha
    `77df3ef`. That gap is session 1's three registrations (C73, C74, C75) never regenerated into
    the README. It is nevertheless **measured as owed rather than predicted**, and the argument is
    not the red tick: C56's red baseline made C56 itself unprobeable, so the falsification sweep
    probed **7** checks instead of 8. **Doc drift removed a gate from the measurement.**
  - **Why CI could not already fix this, verified by reading `truth-gates.yml`.** That workflow
    runs `readme_gen --check`, `ledger_gen --check` and `gate_surface --check`. All three DETECT;
    none REPAIRS. So "let CI answer it" — which was the right call for C63 in session 2p — is
    structurally unavailable here, and the only `--write` path was a developer's machine.
  - **Repair order, as originally committed and as `truth-gates.yml`'s header stated it:**
    `gate_surface --write` (landed session 2p, re-run session 2q for the new job) →
    `ledger_gen --write` → `readme_gen --write`. Registration and wiring first, generation last.
    **SUPERSEDED by task 26.4 (`df0f3ff`): the last two are now swapped, for the reason below.**
  - **CORRECTED SESSION 4 — THAT ORDER IS BACKWARDS FOR EXACTLY THE CASE THIS PARENT EXISTS TO
    REPAIR, and the first real execution proved it.** `ledger_gen` projects a **top-level**
    registry execution, in which C56 **is** evaluated, and C56 reads the README headline that
    `readme_gen` rewrites **afterwards**. The true dependency is
    `readme_gen` → `README.md` → C56 → `ledger_gen`, so the committed order inverts it: run
    `34372152090` generated `CURRENT.md` against the pre-repair README and recorded
    `C56 | FAIL`, which became false the moment step 7 rewrote the README. Measured, not
    predicted: the registry verdict in the artifact reads `C44=FAIL, C56=FAIL, C69=FAIL`, while
    `truth-gates.yml` on the very next commit reads `C44=FAIL, C69=FAIL`.
    - **The README headline is NOT affected**, and the reason is the recursion guard working as
      designed: it projects the **nested** execution, in which C56 self-excludes and counts as a
      SKIP. Only the top-level ledger is exposed.
    - **Consequence: a SECOND regeneration is owed, and it is owed by this job's own step order
      rather than by any external pin.** `CURRENT.md`'s `C56` row and its registry-verdict line
      reach their fixed point only on a dispatch made *after* `2be5a96`. This is a different
      obligation from the one decision 1 weighed — that one was about task 10.4's pin
      invalidating a regeneration; this one is internal to the generator sequence and would
      recur on every future repair of a README-sourced claim.
    - **The durable repair is to swap the two `--write` steps** so `readme_gen` precedes
      `ledger_gen`, which makes the ledger a projection of the tree the README already describes.
      **TAKEN IN SESSION 9 at task 26.4, commit `df0f3ff`, by operator decision** -- the clause
      that previously read "not taken here" is superseded. It edits the declared repair order of
      the enforcement spine, which is a registered-surface change and is why it needed one.
  - **A LOCAL-GENERATION ARTIFACT WAS MASKING THREE REAL FINDINGS, and this was the first
    projection of `CURRENT.md` ever taken on a Linux runner.** The committed ledger recorded
    C44's detail as `check raised FileNotFoundError: [WinError 3] ... The system cannot find the
    path specified: 'C:\Users\<user>\Projects\synapse\frontend\node_modules\.pnpm\...'` — a
    Windows dev-box path error standing in for a check's finding. The runner's projection reports
    what C44 actually finds: **three liveness violations** — two dead modules
    (`data_fabric/ingest/__init__.py`, `data_fabric/ingest/m5.py`) against a named baseline of
    `0`, and `synapse_common.contracts.validate_audit_insertion`, which encodes a `[deal.post]`
    invariant and is invoked **only** from `packages/tests/test_contracts.py`. **This is the
    strongest available justification for I-0's never-run-locally rule on the generators and for
    task 26 choosing a CI job over a local `--write`: a document generated on the wrong machine
    does not merely go stale, it can record an environment error as a finding and hide the real
    ones behind it.** C44's repair belongs to its own owner and is not adopted here.
  - **Never repair a count by hand (I-7).** `blocking-steps.yaml` says so in those words. The job
    exists so the number is projected, and the human step is *review*, not transcription.
  - _Requirements: 4.4, 4.5, 4.8, 4.11, 10.1, 10.7, 11.7_

  - [x] 26.1 Author the dispatch-only regeneration job and land its couplings
    - discharge: regenerate-truth-docs.yml::regenerate (first dispatch, 26.2) for the job itself;
      ci.yml::uplift-verify fast step for the closure-parity property
    - **DISCHARGED SESSION 7, and it had been earned for two sessions without being claimed.**
      This leaf's `discharge:` line names TWO subjects and BOTH have now reported, which is the
      whole reason that clause is written in two halves:
      - the job itself: `regenerate-truth-docs.yml::regenerate` run `34372152090` (sha `0c0e971`),
        all nine steps green, recorded under 26.2 in session 4;
      - the closure-parity property: `ci.yml::uplift-verify`'s **fast** step at HEAD `5f55d3a`,
        run `34505290388`, `850 passed, 1 skipped, 28 deselected, 2 xpassed`, **0 failed** -- and
        the four test ids were read from the log individually rather than inferred from the
        count, because that step also reports 28 deselected and a deselected test is not a pass:
        `test_the_two_install_closures_are_identical`, `test_neither_closure_is_vacuous`,
        `test_a_missing_job_is_refused_rather_than_read_as_agreement` and
        `test_a_drifted_closure_is_reported_as_inequality`, all `PASSED`.
    - **Why it went unclaimed, recorded because it is the transferable part.** Session 6's sweep
      was scoped to what its waves changed, and this leaf's second subject is a property no wave
      touched. That is finding 42's lesson in a new place: **verify what you already had, not only
      what you touched.** A `[~]` whose discharge has silently arrived is indistinguishable, from
      the ledger alone, from a `[~]` still waiting -- so the mark has to be re-read against the
      newest run at session start, which is what STEP 0 is for.
    - **Landed and locally verified in session 2q. `[~]` and not `[x]` because the workflow has
      never executed** — a job that has never run is exactly the shape I-7 names, where reporting
      nothing is indistinguishable from passing.
    - Files: `.github/workflows/regenerate-truth-docs.yml` (new),
      `infrastructure/quality/blocking-steps.yaml`, `docs/state/GATE_SURFACE.md`,
      `tests/verify/test_regeneration_closure_parity.py` (new)
    - `workflow_dispatch` only, `permissions: contents: read`, `timeout-minutes: 45` derived from
      `truth-gates`' own 25 rather than picked. It **commits nothing**: it writes the documents,
      prints the diff to its log and uploads them for a human to commit. An auto-commit variant was
      rejected — it would let a machine write generated counts into the tree with no reviewer, and
      hand-maintained counts drifting is the entire reason these documents are generated.
    - **The install closure is copied verbatim from `truth-gates.yml::truth-gates` and pinned by a
      test rather than extracted into a shared script.** Extracting it would edit the steps of a
      **required** status-check workflow to save a copy. The closure is load-bearing: several
      registered checks report SKIP when an optional import is missing, so a thinner environment
      turns a PASS into a SKIP, moves the counts, and the job would then **write the wrong numbers
      into the documents it exists to correct** — a failure that looks like a success.
    - **`readme_gen --write` runs without `--counts-json`, deliberately.** The flag does not change
      *which* counts are used: without it `readme_gen` calls `doc_truth.nested_suite_counts`
      itself, through the same function the gate calls, so the nested-execution semantics that make
      C56 self-exclude hold either way. It is purely a cost saving, and earning it here would mean
      pairing with `doc_truth --check` — a step **expected** to exit non-zero while C44 and C69 are
      red — so the only way through would be a `continue-on-error` inside a truth-gates-adjacent
      workflow. One extra registry execution is the accepted cost; a discarding construct is not.
    - **`gate_surface --check` is the job's first step and a hard gate**, not a courtesy:
      regenerating on top of a stale gate surface produces an artifact that is stale the moment it
      is written, because C63's status sits inside the counts `doc_truth` and `readme_gen` pin.
    - **Both halves of the fourth same-commit coupling landed together**, and the coupling was
      observed firing rather than assumed: `gate_surface --check` went non-zero on the new job
      (17→18 workflow files, 54→55 jobs, 370→378 steps) and back to 0 after `--write` (536 surface
      rows). `workflow_shape_truth --check` resolves the new declaration and reports 11 blocking
      entries, up from 10.
    - **No `required-checks.yaml` entry is owed, and this was checked rather than assumed.**
      `required_checks_truth` validates that *declared* jobs resolve, not that the file is
      complete; `required-checks.schema.json::ineligibleEntry` constrains `reason` to a closed
      six-value enum with `additionalProperties: false` and none of the six describes
      "dispatch-only". Declaring it would mean amending a schema enum — the third same-commit
      coupling — for a job that produces no status check on any pull request. Eight existing
      workflows carry no entry either.
    - _Requirements: 4.4, 4.5, 4.8, 4.11, 10.1, 10.7, 11.7_

  - [x] 26.2 Dispatch the job and review the regenerated diff
    - discharge: regenerate-truth-docs.yml::regenerate
    - **DISCHARGED session 4. `regenerate-truth-docs.yml::regenerate` run `34372152090`, sha
      `0c0e971`, reached by the `regenerate-truth-docs` label — the workflow's FIRST EXECUTION
      EVER. All nine steps green, including step 5's `gate_surface --check` hard gate, so the
      dispatching commit had not missed the fourth coupling.** The artifact's
      `GATE_SURFACE.md` is byte-identical to the committed copy, which is the independent
      confirmation that C63's PASS was real rather than asserted. The diff reproduces the job's
      own `--stat` exactly: README 1 line, `CURRENT.md` 27, 16 insertions / 13 deletions.
      Committed in `2be5a96`. **Nothing was hand-edited (I-7).**
    - **RUN IT BY LABEL, NOT BY DISPATCH. This sub-task's instruction was wrong and is
      corrected here rather than left for the next reader to discover.** It said
      `gh workflow run regenerate-truth-docs.yml --ref feat/decision-quality-proof`; finding 23
      proves that returns **HTTP 404**, because GitHub requires a workflow file on the DEFAULT
      branch before it can be dispatched and `origin/main` does not carry this one. Session 3
      landed route 1 (`bbe4278`): add the **`regenerate-truth-docs`** label to PR #84, then
      remove it. Then download the `regenerated-truth-docs` artifact and read the diff the run
      printed.
    - **Operator action.** The review is the point: the artifact is a proposal, and a reader must
      confirm the counts moved for the reason expected before any of it is committed.
    - Confirm the job's own first step passed — a red `gate_surface --check` means the dispatching
      commit missed the fourth coupling and the artifact must not be used.
    - **STILL BLOCKED, and no longer by its own mechanism.** Route 1 removed the structural
      blocker; what remains is the account-level CI block (session 3, run `34319298166` at
      `fe8ddeb` started no jobs). A labelled run today would fail before its first step.
    - **UNBLOCKED SESSION 4 — the repository went public and CI runs again. AND DECISION 1's
      ORDERING PREMISE HAS LAPSED, which changes when this should be dispatched.** Decision 1
      chose "route 1 **then 3**" — regenerate *after* the margin lands — on a single argument:
      task 10.4's pin changes `doc_truth`'s claim set and can move C56, so an earlier
      regeneration is stale within the hour and costs a second ~45-minute dispatch. **Conflict M
      removed that argument.** The margin cannot land until the `(s, S)` comparator exists or the
      headroom guard gains an independent bound, both operator decisions with no date. So there
      is no imminent pin to invalidate this regeneration, and dispatching it now costs nothing
      extra while buying what `uplift-verify` — and therefore Properties 38–60 — has been waiting
      on since this branch was cut. **Surfaced rather than silently re-ordered: the trade decision
      1 made was correct on its own facts, and its facts changed.**
    - _Requirements: 4.4, 4.5, 10.1, 11.7_

  - [x] 26.3 Commit the regenerated documents and confirm C56 returns to PASS
    - discharge: truth-gates.yml::truth-gates
    - Files: `docs/state/CURRENT.md`, `README.md`
    - **Two things must be confirmed, not one.** C56 goes PASS on the next `truth-gates` run; and
      the falsification sweep's probeable set returns to **8**, because C56 regains a passing
      baseline. The second is the measurement power the drift cost, and it is the reason this
      parent exists rather than the tick.
    - Read the registry verdict line for the count, not a single step's conclusion — session 2p's
      lesson that a deferred verification aimed at a gated step is not a deferred verification.
    - **DISCHARGED session 4, and BOTH conditions were read from `truth-gates.yml`'s own
      execution — run `34373152377`, sha `2be5a96`.**
      1. **C56 PASSES.** The registry verdict line from step 5's full Check_Registry execution
         reads `[XX] registry-gate: FAIL - 2 check(s) did not pass: **C44=FAIL, C69=FAIL**`.
         C56 is absent from the failure list, where the previous projection had
         `C44=FAIL, C56=FAIL, C69=FAIL`. Read from the verdict line as this sub-task instructs,
         not from a step conclusion. Independently corroborated by `ci.yml::quality-gates`
         **step 17 `success`** on run `34373152347` — the first time that step has passed on
         this branch.
      2. **The probeable set is back to 8.** The sweep reports `7 check(s) falsified by every
         declared mutation, 0 operator(s) unproven`, `16 of 16 declared operator(s) probed`, and
         exactly **one** defect: `C28/zero-a-floor gate-survived-declared-mutation`. 7 falsified
         + 1 survivor = **8 checks with a passing baseline**, and **no check is reported
         `indeterminate`** — which is the condition C56's red baseline used to create. The one
         survivor is task 6's reviewed-and-accepted survivor, whose repair is deferred to its
         owner and is explicitly not this spec's.
    - **`truth-gates.yml::truth-gates` is still RED as a job, and that is not this sub-task's
      subject.** It fails at step 5 on `C44` and `C69`, so steps 6–12 — including
      `ledger_gen --check` — are skipped behind it. Both are pre-existing and neither is this
      spec's: **C69** is `core-purpose-uplift` task 9's placeholder checkpoint registry, the
      same record `task_claim_truth` has reported for four sessions; **C44** is the three
      liveness violations the previous ledger was masking (see below). Ticking on the two stated
      conditions rather than on the job's colour is the same judgement `task_claim_truth`'s red
      already requires: read the subject of a failure before treating it as yours.
    - **AND `ledger_gen --check` IS EXPECTED RED WHEN IT NEXT EXECUTES, for a reason this
      sub-task discovered and could not avoid.** See the repair-order finding under parent 26: a
      second regeneration is owed because the committed order generates the ledger *before* the
      README whose contents C56 reads.
    - _Requirements: 4.4, 4.5, 4.8, 4.11, 10.1, 10.7_

  - [x] 26.4 Swap the two generator `--write` steps, and move the enforcement spine with them
    - **DISCHARGED session 9, commit `df0f3ff` -- "generate the README before the ledger that
      reports it". The dependency now runs in its true direction:
      `readme_gen` -> `README.md` -> C56 -> `ledger_gen`.**
    - Files: `.github/workflows/regenerate-truth-docs.yml`,
      `.github/workflows/truth-gates.yml`, `docs/state/GATE_SURFACE.md`
    - **REGISTERED IN SESSION 7 for work the generator ORDER itself owed, measured in session 4
      and never given a leaf.** `regenerate-truth-docs.yml` **ran** `ledger_gen --write` at step 6
      and `readme_gen --write` at step 7. `ledger_gen` projects a top-level Check_Registry
      execution **in which C56 is evaluated**, and C56 reads the README that `readme_gen`
      rewrote **afterwards**. So `docs/state/CURRENT.md`'s C56 row could be stale against the
      README committed beside it, out of one run. The durable repair was to swap the two steps
      and move `truth-gates.yml`'s matching `--check` order with them, which `df0f3ff` did.
    - **Same-commit coupling 4, and it must be CHECKED rather than assumed.** A step **order**
      change moves rows in `docs/state/GATE_SURFACE.md`, so `gate_surface --write` belongs in
      the same commit. Precedent cuts both ways: it fired on a `needs:` removal with 3 rows
      changed and zero added, and did **not** fire on a `run:`-only edit whose step name did not
      change. Predict the row delta, then measure it.
    - **`gate_surface` is the one generator of the three that is cheap** (pure workflow parsing,
      ~1s, no registry execution), which is why this leaf is authorable at all while 26.5 is
      not. `ledger_gen` and `readme_gen` must never be run locally in any form (I-0).
    - _Requirements: 4.4, 4.5, 10.1, 11.7_

  - [x] 26.5 Dispatch the second regeneration and commit its artifact unedited
    - discharge: regenerate-truth-docs.yml::regenerate
    - **DISCHARGED: regenerate-truth-docs run 40086253239 (sha d8aafe6) `success`, its
      artifact committed unedited at `b3a98a8`, and steps 7 and 8 of
      run 40095429848 (SYNAPSE Truth Gates, sha b3a98a8, 2026-10-24) `success`.**
      They read `readme-gen: OK` at 56 PASS / 0 FAIL / 0 PARTIAL / 12 SKIP / 68 TOTAL, with
      C56 SKIP in that nested execution, and `ledger-gen: OK` at 68 rows. Step 9 matched
      GATE_SURFACE.md at 689 rows.
    - previously: last-checked run 40086253239 (sha d8aafe6) -- the regeneration itself,
      before its artifact was committed.
    - It is the regeneration this leaf owes: after `df0f3ff`'s swap, `readme_gen` ran
      before `ledger_gen`, so the projected C56 row reads PASS -- the fixed point.
    - Files: `docs/state/CURRENT.md`, `README.md`,
      `infrastructure/quality/doc-number-pins.yaml`
    - **CI-gated: the only sanctioned route to the `--write` form is the label**
      (`regenerate-truth-docs`), added then removed. Download the artifact, read the diff against
      the job's own `--stat`, and commit the documents **unedited** -- hand-editing a projected
      count is an absolute I-7 violation, not a shortcut.
    - **The two parked `s`/`S` pins graduate in this same data edit**, per their own
      `activates_after`. Both anchors and both sources already resolve, verified in session 7 by
      whole-table probe: `comparator-reference-reorder-point` doc `50` / src `50`, and
      `comparator-reference-order-up-to` doc `100` / src `100`. So
      `pin_extractor_truth` goes up by **2**, derived by `--check` and never transcribed
      (conflict P).
    - **SESSION 12: the pair graduated in the data edit BEFORE the regeneration (P1).**
      - C56's row carries no pin count, so landing them first changes no projected
        byte. That lets the regeneration project the final pin set.
      - Both were probed as pure functions first: doc `50` / src `50` and doc `100`
        / src `100`, each on one line.
      - With 16.2's new pin, `pin_extractor_truth` reads 18 declared and 18 resolved
        (measured).
    - **ITS VERIFICATION IS WEAKER THAN IT LOOKS, AND FINDING 51 IS WHY.** The two gates that
      would confirm a regeneration -- `ledger_gen --check` and `readme_gen --check` in
      `truth-gates.yml` -- are **steps 8 and 7 of a job whose step 5 fails**, so they are
      `skipped` on this branch and have never executed here. The surviving readings are
      `ci.yml::quality-gates` **step 17** (C56) and a **local** `gate_surface --check`. Plan the
      discharge around those two, and do not record a confirmation the skipped steps did not give.
    - _Requirements: 4.4, 4.5, 10.1, 11.7_

- [x] 27. `mypy --strict orchestrator/` — the debt that gates every property this spec has written
  - **Adopted into scope by explicit operator decision in session 2q**, from three options: file it
    against its author, take it as a named batch, or split it. The batch was chosen.
  - **This is the single largest obstacle in the tree, and the reason is structural.**
    `ci.yml::uplift-verify` declares `needs: quality-gates`; `quality-gates` fails at step 8,
    `mypy --strict orchestrator/`; so **Properties 38–60 have never executed in CI on this branch.**
    Every property this spec has authored is local evidence only until this parent closes.
  - **Measured baseline, session 2q:** 78 errors in 32 files, decomposing as
    `call-arg` 21, `arg-type` 24, `unused-ignore` 7, `type-arg` 5, `no-any-return` 5,
    `no-untyped-def` 4, `import-untyped` 4, `attr-defined` 2, `union-attr` 2,
    `comparison-overlap` 2, `method-assign` 1, `assignment` 1.
  - **CORRECTED session 2r — that baseline is NOT at CI's exact command, and the error costs a
    session if believed.** `ci.yml::quality-gates` step 8 runs
    `mypy --strict orchestrator/ --exclude orchestrator/tests`; the 78/56 figures are the **wide**
    `mypy --strict orchestrator/`, which **no workflow in the repository runs**. Read from CI's own
    step-8 log on run `33582858699`: `Found 3 errors in 3 files (checked 44 source files)` against
    89 source files locally. The 56 decompose by scope as **3** in `orchestrator/` source (the whole
    of step 8's failure, all `import-untyped`), **49** under `orchestrator/tests/` (excluded at step
    8), and **4** under `agents/` (reached by followed imports; step 9 is `continue-on-error: true`).
    The exclusion is effective because nothing imports `orchestrator.tests` — checked, not assumed.
    **So the group 27.3 flagged as probably-unrepairable was the only group that gated anything, and
    the 24 `arg-type` errors 27.2 ranks first gate nothing.**
  - **CORRECTED session 2r — "all 78 originate from `e000258`; none is on `main`" is false.** Nine of
    the twelve files carrying the remaining bucket-B errors, and both bucket-C files, were last
    touched by commits that are ancestors of `origin/main`, so their content is byte-identical to
    `main` and their errors are `main`'s. The single largest file, `test_brownout.py` with 26 of the
    56, is `be3edd1` — on `main`. Ownership had been misfiled in the *opposite* direction this time:
    filed as this branch's, and mostly the default branch's.
  - **Determine ownership mechanically before filing any of the remainder as pre-existing.** Two
    findings have already been misfiled as `main`'s and turned out to be this branch's.
      ```powershell
      git log -1 --format='%h' -- <file>
      git merge-base --is-ancestor <sha> main     # exit 1 => NOT on main => this branch's
      gh run list --branch main --workflow '<name>' --limit 3
      ```
    **`git log -1` reports LAST TOUCH, not authorship, and session 2r was misled by exactly that.**
    `test_cognition_phase.py` resolved to `e000258` and looked like this branch's; the file also
    exists on `main`, and `git diff origin/main -- <file>` showed the failing assertion is
    unchanged from `main`. When a file exists on both, attribute the **line**, and confirm by
    running `git show origin/main:<file>`.
  - **FORBIDDEN REPAIRS, and each names what it would destroy.** No error may be cleared by giving
    an argument a default, by widening a type to `Any`, by adding a `# type: ignore`, or by
    narrowing mypy's scope. The first substitutes an unreviewed value for a committed one; the
    second and third make the checker agree by asking it less; the fourth deletes the gate. If an
    error is genuinely a tooling artifact, the repair must be at the *declaration* that misleads
    the checker — 27.1 is the worked example — never at the call sites that report it.
  - **`warn_unused_ignores = true`, so removing an error can create one.** Expect that and read it
    as progress, not regression. It is why 27.4 is sequenced last.
  - _Requirements: —  (adopted debt; no requirement in this spec declares it)_

  - [x] 27.1 Make the committed `confidence_threshold` default visible to the type checker
    - discharge: ci.yml::quality-gates step 8 (the error count it reports at CI's own scope)
    - **DISCHARGED session 2r.** `ci.yml::quality-gates` step 8 reported **success** on run
      `33588706405`, sha `b7954b6` — the first time that step has passed on this branch. Read from
      the job's own step conclusion, not inferred from a local run.
    - **Landed and locally measured in session 2q: one line, 22 errors cleared, no runtime change.**
      `orchestrator/config.py` declared `Field(0.7, ge=0.0)` — default passed **positionally**.
      This project configures no `pydantic.mypy` plugin, so mypy reads the field through pydantic
      v2's PEP-681 `dataclass_transform`, which recognises a field-specifier default only as
      `default=`. The reviewed default was therefore invisible to the checker and the field was
      synthesised as a **required** keyword argument.
    - Files: `orchestrator/config.py`,
      `orchestrator/tests/test_orchestrator_config_confidence_default.py` (new)
    - **Why the obvious repair was the wrong one, and this is the whole point of the task.**
      Clearing 21 `call-arg` errors by passing a value at each call site would have injected 21
      unreviewed numbers onto the **I-5 confidence gate**, because
      `GuardrailEngine(confidence_threshold=config.confidence_threshold)` consumes it and
      `thresholds.py` records that the boundary is injected a single time at
      `inference/serve.py`. **Three of the 21 sites are production**, not tests
      (`inference/serve.py` ×2, `audit/cli.py`). The reviewed default already existed.
    - **Measured 78 → 56, and the prediction was 57.** Exactly two codes moved and both to zero:
      `call-arg` 21→0 and `assignment` 1→0. Every other code is **identical**, and no new code
      appeared. The unpredicted 22nd is `orchestrator/guardrails/thresholds.py:118`, which assigns
      the **class object** into a `Callable[[], OrchestratorConfig]` slot — not a zero-argument
      callable while `__init__` was believed to require the argument. Same root cause, in the
      module that reads the I-5 boundary, and its own docstring already declared the class callable
      with no arguments. `thresholds.py` now reports zero errors. It is also one of the errors
      `HANDOFF.md` recorded as blocking `pre-commit install`, and it was never a stub-gap error.
    - **What is claimed and what is not.** The claim is the *delta* and the disappearance of the two
      codes, which are inference results independent of installed stubs. The **absolute** CI count
      may differ from 56: the local environment has no `types-PyYAML`, so four `import-untyped`
      errors here may not correspond one-to-one with CI's. Step 8 still **fails** — 56 > 0 — so
      `uplift-verify` remains skipped and nothing this spec wrote has run in CI yet.
    - Five regression tests pin what the field's own comment declares: the default is present with
      no argument passed; it agrees with `DEFAULT_CONFIDENCE_FLOOR` (mechanising a claim
      `rules.py` previously made only in prose); `ge=0.0` refuses `-1.0`; the bound is inclusive
      rather than strict; and no `le` ceiling was introduced, so a boundary above `1.0` remains
      available as an operator kill switch.
    - _Requirements: —_

  - [x] 27.2 Diagnose and repair the 24 `arg-type` errors, per error rather than per pattern
    - **The largest remaining group, and it must not be treated as one pattern.** 27.1's group was
      genuinely uniform — all 21 were one declaration's artifact — and reading that as licence to
      batch-fix these would be exactly the over-generalisation that cost session 2p three real
      Biome findings. Classify each before repairing any.
    - Expect the repair to move the `unused-ignore` count in both directions; 27.4 absorbs that.
    - **Done session 2r. Classified first, then repaired once.** All 24 are **two** distinct
      messages — argument 2 and argument 3 — across **12** call sites, every one in
      `orchestrator/tests/test_brownout.py` supplying a `_FakeBreaker`. Uniformity was *established*
      by grouping the captured messages, not assumed from 27.1.
    - **The declaration was the defect.** `BrownoutController` reads exactly one attribute from a
      breaker — `.state`, compared against `BreakerState` — and calls no method and mutates nothing.
      Typing both parameters as the whole `AsyncBreaker` overstated the requirement, and the
      overstatement was reported 24 times at the call sites rather than once where it lived.
    - Files: `orchestrator/consensus/brownout.py` — a read-only `BreakerStateSource` Protocol.
      `AsyncBreaker` satisfies it **structurally** (its `state` is a read-only property returning
      `BreakerState`), so `inference/serve.py:116` and every other caller is untouched and no
      runtime behaviour moves. Read-only on purpose: a mutable protocol member would reject a
      property. `arg-type` 24 → **0**.
    - `unused-ignore` did **not** move in either direction here; it held at 7. Recorded because the
      prediction that it would move is what sequenced 27.4 last, and the prediction did not fire.
    - _Requirements: —_

  - [x] 27.3 Repair the remaining 26 errors across eight codes
    - `type-arg` 5, `no-any-return` 5, `no-untyped-def` 4, `import-untyped` 4, `attr-defined` 2,
      `union-attr` 2, `comparison-overlap` 2, `method-assign` 1.
    - **`import-untyped` may not be repairable here, and that must be recorded rather than
      suppressed.** `types-PyYAML` is deliberately not installed — `HANDOFF.md` records that
      installing it unmasks real pre-existing errors elsewhere that then block commits to files
      which do not contain them. If these four are that gap, the honest outcome is a recorded
      deferral naming the reason, not a `# type: ignore`.
    - `comparison-overlap` is worth reading closely rather than silencing: a comparison mypy proves
      can never be true is usually a real defect, not a typing nuisance.
    - **Done session 2r. `import-untyped` was the ONLY group that gated anything, and a deferral
      would have been the wrong call.** Three of the four are in `orchestrator/` source and were
      the entire content of step 8's failure; landed separately in `b7954b6` as `yaml.*` and
      `psycopg2.*` `[[tool.mypy.overrides]]` entries — the mechanism `pyproject.toml` already uses
      for 27 other packages, and a declaration about a third-party package's stub availability
      rather than a check weakened on first-party code. Inference is unchanged either way: with the
      stubs absent mypy already models both modules as `Any`.
    - **`comparison-overlap` was right twice, and both were assertions that CANNOT FAIL.** Not
      comparisons that can never be true — comparisons mypy could prove *decided*, which is the same
      defect from the other side. `test_data_provenance_builder.py` asserted R4.4's distinctness
      clause *after* two equality assertions had narrowed both operands to distinct `Literal`s;
      moved above them, it can fail. `test_protocol.py` asserted the FSM reached `COLLECTING` after
      a mutating `transition()`, but the preceding `== IDLE` assertion narrows the member expression
      and mypy does not discard that across the call — so the assertion was provably false. Each
      observation is now bound to a fresh local where it is observed. The same narrowing mechanism
      explains four of 27.4's unused ignores.
    - `union-attr` was a third one: `test_brownout.py` called `.current_level()` straight through
      `get_controller()`, typed `BrownoutController | None`, so a registration failure would raise
      `AttributeError` instead of failing the assertion the test is named for.
    - Every remaining repair is at the point the `Any` **enters**, not where it exits:
      `newsvendor.py` gained a typed `_sqrt` mirroring its own `_ln` (because `x ** 0.5` is typed
      `Any` — a float base with a float exponent may be complex — which leaked into three `-> float`
      returns); `inventory_sentinel/a2a/handler.py` adopted the typed-local convention its **seven**
      sibling handlers already use, being the only one of eight that returned `json.loads(...)`
      directly; `attr-defined` and `method-assign` became `monkeypatch.setattr`, which also restores
      the attribute; `test_twin_verification.py` gained four return annotations (`boom` is
      `NoReturn`, which states that the fake never returns) and lost three now-redundant `ANN202`
      noqas; bare `dict`/`list` parameterised. **No `# type: ignore` was added anywhere.**
    - _Requirements: —_

  - [x] 27.4 Clear the `unused-ignore` errors LAST, once the others have stopped moving
    - **Sequenced last on purpose.** `warn_unused_ignores = true`, so every repair in 27.1–27.3
      can both remove an ignore's justification and create a new unused one. Clearing them first
      would mean clearing them twice, and the second pass would look like a regression.
    - A `# type: ignore` that is genuinely unused is deleted, never re-narrowed to keep it alive.
    - **Done session 2r. Seven deleted, none re-narrowed, `unused-ignore` 7 → 0.** The hazard the
      sequencing guards against did **not** fire: the count held at exactly 7 across 27.2 and 27.3,
      measured, which is what made a single clearing pass sufficient. Six were wholly unused —
      `test_audit.py`, `test_audit_logger.py`, and four in `test_outbox_dispatcher.py` whose
      `attr-defined` ignores are redundant because mypy narrows the member expression to `AsyncMock`
      after the assignment above them.
    - The seventh is the one that needed judgement.
      `test_confidence_gate_universality_property.py:640` carried
      `# type: ignore[method-assign,assignment]` and mypy proved only `assignment` redundant. The
      compound loses that code and keeps `method-assign`, which is still doing work. **That is not
      re-narrowing an unused ignore to keep it alive** — the ignore is used; one of its two codes
      was not. Lines 638 and 639 are byte-identical in form and were *not* reported, so the
      distinction is mypy's, not a preference.
    - _Requirements: —_

  - [x] 27.5 Confirm step 8 passes and that `uplift-verify` actually executes
    - discharge: ci.yml::uplift-verify
    - **This is the payoff, and it is the only thing that discharges it.** Confirm `quality-gates`
      reaches its end, then confirm `uplift-verify` **ran** — not that it was skipped, and not that
      it reported nothing. Then read Properties 38–60's first CI execution.
    - **Read what got skipped behind the failure, not only what failed**, if it still fails:
      `gh api .../jobs` and list every step whose conclusion is `skipped`. One 101-character line
      once gated 18 steps and 3 jobs across two pushes with nothing recording it.
    - Until this leaf is `[x]`, every `HANDOFF.md` must continue to state that this spec's property
      surface is local evidence only.
    - **STEP 8 PASSES. `uplift-verify` STILL DOES NOT RUN, and the reason is not this parent's.**
      Measured on run `33588706405`, sha `b7954b6`: steps 1–16 **success**, including step 8. The
      failure moved to **step 17, the C56 narrative-truth gate**, and steps 18–23 are skipped behind
      it — so `uplift-verify` is skipped for a third distinct reason.
    - **The chain to `uplift-verify` is at least FOUR deep, and parent 27 names only the first.**
      (1) step 8 `mypy --strict orchestrator/ --exclude orchestrator/tests` — **cleared**.
      (2) step 17 **C56**, failing on exactly one claim, `doc-truth/headline-counts`: README claims
      `PASS 51 / FAIL 3 / SKIP 10 / TOTAL 64`, suite reports `54 / 2 / 11 / 67`. That is **task 26's
      drift**, and its repair is `readme_gen --write` via `regenerate-truth-docs.yml` — which is
      not dispatchable, so **task 26.2 now blocks task 27.5.**
      (3) step 19 unit tests, never executed on this branch, will fail on
      `orchestrator/tests/test_cognition_phase.py::test_run_consensus_streams_correlated_phases`
      — found locally in session 2r and **proven pre-existing on `main`** by running
      `git show origin/main:` of that file.
      (4) steps 20–22 (coverage floors, spec coverage, contract tests) have never executed on this
      branch **or on `main`**, so their state is unknown, not green.
    - **C56 and the hidden unit-test failure are both red on `main` itself.** `main`'s last three
      `SYNAPSE CI` runs (`045f44c`, `4114557`, `bd64483`) all fail `quality-gates` at step 17 on the
      same claim, with its unit-test step skipped behind it. `045f44c` is this branch's fork point.
      So obstructions 2–4 are **default-branch debt this spec did not create**, and reading step 8's
      clearance as "27.5 is nearly done" would be the error.
    - **OBSTRUCTION 3 IS NOW REPAIRED ON DISK, session 3 (`bf8693f`), by explicit operator
      decision — and this leaf is still `[ ]`.** The repair is a **precondition correction**, not an
      assertion weakening (R2.10): `all(c.args[0] == PHASE_TOPIC for c in calls)` claimed the
      protocol emits to no other topic, which stopped being true when ADR-038's
      `emit_agent_signals` and ADR-053's `emit_agent_metrics` began sharing the producer at
      `protocol.py:1021` and `:1024`. The calls are now **partitioned** with the partition asserted
      **exhaustive** — a filter alone would have discarded what the original assertion protected —
      and the permitted non-phase topics are **derived** from `firehose_signals.METRICS_TOPIC` and
      `SIGNAL_CHANNELS` rather than transcribed. Ownership was re-confirmed mechanically first:
      the file exists on `origin/main` and `git diff origin/main` shows only session 2r's type
      repairs, so the failing assertion is byte-identical to `main`. **6 passed locally; the file is
      green for the first time on this branch. That is not a discharge** — this leaf's
      `discharge:` line names `ci.yml::uplift-verify`, obstruction 2 still sits ahead of it, and
      CI is account-blocked.
    - **OBSTRUCTION 2's mechanism is unblocked but not cleared.** Route 1 landed in `bbe4278`, so
      task 26.2 can now be reached by label instead of by an impossible dispatch. The regeneration
      itself has still never run.
    - **SESSION 4 — OBSTRUCTION 2 IS CLEARED, AND THE CHAIN GAINED A LAYER NOBODY HAD NAMED.
      `uplift-verify` STILL HAS NOT RUN.** Measured on `ci.yml` run `34373152347`, sha `2be5a96`:
      `quality-gates` steps 1–17 **success** — including **step 17 C56, for the first time on this
      branch** — and the failure moved to **step 18**, with 19–23 skipped behind it.

      | # | Obstruction | State, measured |
      |---|---|---|
      | 0 | the runner itself (billing) | **CLEARED** — repository made public |
      | 1 | step 8 `mypy --strict orchestrator/ --exclude orchestrator/tests` | **CLEARED** (2r), re-confirmed `success` at `2be5a96` |
      | 2 | step 17 **C56** narrative-truth | **CLEARED** (26.2/26.3) |
      | **2.5** | **step 18 `Golden-trace replay metrics (R7.6/R7.7)`** | **RED, NEVER NAMED IN THIS CHAIN BEFORE, AND STRUCTURAL** |
      | 3 | step 19 unit tests → `test_cognition_phase` | **still unknown** — skipped behind 18. The repair is on disk (`bf8693f`) and remains unjudged |
      | 4 | steps 20–22 coverage floors, spec coverage, contract tests | **still unknown** |

    - **OBSTRUCTION 2.5 IS AN HONEST I-7 REFUSAL, NOT A DEFECT, AND THAT IS WHY IT IS HARD.**
      Step 18 measures two floors from `infrastructure/quality/replay-floors.yaml` over 200 golden
      traces at seed `0xCAFEBABE`. It reported:
      - `[OK] tier_routing_accuracy: measured 1.0000 >= floor 0.8000 (200/200 traces classified
        into their expected tier)` — **passes, and it is a real measurement.**
      - `[??] kv_cache_hit_rate: measured UNAVAILABLE, floor 0.7000 -- synapse_ollama_cache_hit_rate
        has no samples -- the replay took no cache observation (Ollama offline); no hit rate was
        measured`
      - `[??] replay-metrics: UNAVAILABLE - at least one floor has no measurement behind it.
        Absence of proof is not a pass (I-7).` → **exit 2.**

      **The gate is behaving exactly as this project demands** — it refuses to call an unmeasured
      floor a pass. But `kv_cache_hit_rate` needs an Ollama-backed cache observation, and a hosted
      runner has no Ollama: standing one up is a category-1 service workload. So this step **cannot
      pass on a GitHub-hosted runner as currently written**, which makes it a structural blocker
      rather than a repairable red.
    - **It is `main`'s, and it has never executed anywhere.** The step exists in `origin/main`'s
      `ci.yml`; it sat behind step 5, then step 8, then step 17 for this branch's whole life, and
      `main`'s own runs fail at step 17 too. Its own comment records the motive: *"The two numbers
      CLAUDE.md has stated since Sprint 9 with NO gate anywhere"*. **So the gate was written to
      close a documentation claim, and the first time anything ran it, it proved the claim is not
      measurable in CI.** That is a genuine finding about the claim, not about the gate.
    - **Three dispositions, all the operator's, none taken here.** (a) Give `uplift-verify` a
      `needs:` that does not transit an unmeasurable step. (b) Split step 18 so
      `tier_routing_accuracy` — which measures cleanly at 1.0000 — gates, while
      `kv_cache_hit_rate` is declared unmeasurable-in-CI with its own recorded reason, which is
      the `DEGRADED`/`SKIP` shape I-7 already blesses. (c) Provide a cache observation in CI.
      **(b) is the one consistent with this repo's own precedent** (C74's honest SKIP behind a
      Kaggle acceptance gate is the same shape) and it is the only one that does not weaken a
      floor. **Do not clear this by lowering `kv_cache_hit_rate` or by making step 18
      `continue-on-error`** — the first is assertion weakening (R2.10), the second re-creates the
      swallowed-exit-status defect session 4 just repaired two steps away.
    - **SESSION 5 — `uplift-verify` HAS NOW RUN, FOR THE FIRST TIME EVER. This leaf is still
      `[ ]`, because its own `discharge:` line asks for a job that reaches its end and this one
      did not.** Disposition **(a)** was taken by explicit operator decision: `needs:
      quality-gates` was removed from `uplift-verify` (`28cecce`), because
      `required-checks.yaml` declares that job `required:` and the edge made it reportable only
      as `skipped` — behind step 5, then 8, then 17, and now behind an unmeasurable step 18.
      **The two consequences of obstruction 2.5 are separable and only one of them is closed.**

      **Measured on run `34384834900`, sha `e9db587`:** `uplift-verify` `steps=9`,
      conclusion `failure`. Step 4 **`Install dependencies` SUCCESS** — the closure proof taken
      before the push was correct. Step 5 `Property + unit tests (fast — full 500-example
      budget)` **failure**: `9 failed, 830 passed, 1 skipped, 25 deselected, 2 xpassed` in
      `849.90s`. Step 6, the slow step, **skipped behind it**.

      **So the claim must be stated precisely, and it is narrower than "Properties 38-60 have
      executed".** The **fast** surface of `tests/uplift` and `tests/verify` ran and is now
      measured. The **slow** step never started, so the six slow properties, the 623-test
      regression floor, the subprocess fault-injection probe and `digital_twin`'s 1000-scenario
      run are all still unexecuted. `sprint6-verify` and `training-smoke` remain `skipped`,
      correctly: they keep their own `needs: quality-gates`.

      **THE NINE FAILURES, ATTRIBUTED MECHANICALLY (`git cat-file -e origin/main:<f>` then
      `git diff origin/main -- <f>`), because ownership decides who repairs them.**

      | Module | Failures | On `origin/main`? | Owner |
      |---|---|---|---|
      | `tests/verify/test_command_path_resolution_property.py` | **5** | **absent** (1177 insertions) | **this spec** |
      | `tests/verify/test_ledger_gen_property.py` | 2 | **absent** (588 insertions) | **this spec** |
      | `tests/verify/test_ratchet_monotonicity_property.py` | 1 | **absent** (861 insertions) | **this spec** |
      | `tests/uplift/test_aggregation_integrity_property.py` | 1 | **byte-identical to main** | `main`'s |

      **SEVEN OF THE NINE REPRODUCE LOCALLY, ON THE FIRST TRY, AT `HYPOTHESIS_PROFILE=dev`.**
      Not environment-dependent and not budget-dependent: `test_command_path_resolution_property`
      fails 5 of 8 at `dev` **and** 5 of 8 at `heavy`, so the falsifying inputs are found at ten
      examples. A hypothesis that the example budget was hiding them was formed and **refuted**
      by measurement rather than carried forward.

      The remaining two, in `test_ledger_gen_property.py`, are **deliberately unexamined
      locally**: `test_the_generated_ledger_round_trips_against_its_registry_execution` names a
      registry execution, and I-0 forbids `ledger_gen` locally in any form. CI is the only
      sanctioned place to read them, and their shapes (`assert 1 == 2`,
      `assert 'unavailable' == 'fail'`) are consistent with the inverted
      `ledger_gen`/`readme_gen` order session 4 measured — the same defect surfacing in a
      property instead of in a gate. Not confirmed.

      **FINDING 42 — THE PER-WAVE SWEEP CANNOT SEE THIS CLASS OF FAILURE, AND THAT IS A HOLE IN
      THE PROCEDURE RATHER THAN IN THE TESTS.** `SESSION_PROTOCOL.md`'s verification block says
      to run "one bounded `pytest` over the loci **that wave touched**", and no wave ever touched
      these four modules. So they were authored, reported as authored-and-diagnostics-clean, and
      executed by **nothing** — not by a sweep, because sweeps are scoped to changes, and not by
      CI, because `uplift-verify` was skipped. Six sessions of `HANDOFF.md` recorded this spec's
      property surface as "local evidence only"; for these modules **there was no local evidence
      either.** The procedure verifies what a session changed and never what it already had.
      Repair options belong to the operator: a periodic full-tree run in CI is what
      `uplift-verify` now is, so the cheapest repair may be to keep this job reachable and read
      it every session.

    - **SESSION 6 — ALL NINE REPAIRED, EIGHT VERIFIED LOCALLY, AND THE NINE WERE ELEVEN.
      THIS LEAF IS STILL `[ ]`: the job has not run since, so nothing has reached its end.**
      Re-measured at HEAD `58fc4e1`, run `34434951478` (job `102737971857`): `quality-gates`
      steps 1–17 success, **18 failure**, 19–23 skipped; `uplift-verify` step 4 success, step 5
      **failure**, step 6 skipped. The same nine.

      **Every falsifying example was read out of the step-5 log rather than guessed**, which is
      what made the diagnoses mechanical. Two of the nine are `ExceptionGroup`s carrying **two
      distinct failures each**, so the tree held **eleven** defects, not nine — a count nobody
      could have got from the summary line.

      | Test | Mechanism, as measured | Repaired at |
      |---|---|---|
      | `test_every_named_command…` (1 of 2) | two `external` extras both claimed root `pytest` | the generator |
      | `test_an_out_of_scope_step…` | same collision | the generator |
      | `test_a_discarded_exit_status…` | same collision | the generator |
      | `test_a_console_script…` | same collision | the generator |
      | `test_every_named_command…` (2 of 2) | `surface='makefile'`, `construct='leading-dash'` → `observed_commands == {}` | **the gate** |
      | `test_a_make_recipe_line…` | the `unresolvable-command` finding was missing on the same shape | **the gate** |
      | `test_aggregation_integrity…` (1 of 2) | `kpi_mean` last-bit mismatch | the test's reference |
      | `test_aggregation_integrity…` (2 of 2) | `kpi_std` last-bit mismatch | the test's reference |
      | `test_the_generated_ledger_round_trips…` | `sum(PASS rows) == status_counts["PASS"]` → `1 == 2` | the test |
      | `test_an_edit_inside_the_generated_region…` | `'unavailable' == 'fail'` | the test's mutation |
      | `test_the_committed_stryker_break_hole…` | `assert True is False` | a stale precondition |

      **FINDING 43 — A GATE DEFECT, AND ITS SHAPE IS THE ONE R6.14 EXISTS TO CATCH.** Hypothesis
      named `scripts/audit/command_path_truth.py:554` as the line run only by failing cases.
      `_MODULE_RE`'s negative lookbehind `(?<![\w./-])` refuses to match `python` behind a `-`,
      and the Makefile branch of `collect_named_commands` handed `named_commands_in` the **raw**
      recipe line while `_makefile_discarding_construct` was already prefix-aware. So on a
      `-`-prefixed recipe the gate reported the discarded exit status and extracted **zero
      commands**: R6.14's two independent clauses collapsed, and **Make's ignore-errors prefix
      concealed the unresolvable command it was ignoring.** That is precisely the pair of defects
      the audit found at `Makefile::deploy-gcp-verify`, where a leading `-` was one of the three
      swallows removed. Repaired with one reading of Make's prefix grammar (`split_make_prefix`)
      shared by both consumers, which also makes `-@`, `+-` and `@+-` read as swallows.
      `_MODULE_RE` is untouched, so no other surface gains a match. **`@` never had the defect** —
      it is not in the lookbehind's class — so the nine `@python -m scripts.audit.*` recipes in
      the committed Makefile read correctly all along; checked rather than assumed, because the
      opposite would have been a much larger finding. Committed report unchanged at **37 commands
      / 0 findings / pass**, predicted before the edit and measured after.

      **FINDING 44 — THE PROPERTY THAT SHOULD HAVE CAUGHT FINDING 43 WAS VACUOUS ON EXACTLY THAT
      INPUT.** `test_a_make_recipe_line_is_read_with_the_same_two_rules` asserted the findings
      **set** and never the command set, so a `-`-prefixed line contributing nothing passed
      whenever every named command happened to resolve. Only its sibling — which does compare
      commands — failed on the resolvable case. The Makefile test now asserts both, and asserts
      `report.commands` non-empty.

      **FINDING 45 — SESSION 1's OWN REPAIR CREATED THE `stryker-break` RED, AND THE COORDINATED
      CHANGE WAS HALF-APPLIED.** `ratchets.json` records `50`/`50` and
      `agrees_with_shipped: true`; the row PASSes with no findings. `verify_claims.py`'s C16
      docstring names the four sites its repair must touch — `CLAUDE.md`, `doc-number-pins.yaml`,
      the ratchet constant, and *this property module* — and still describes the hole as live
      (“**Expected FAIL on landing**”). Two sites moved, two did not, and
      `doc-number-pins.yaml`'s own comment already called the remediation “COMPLETE and verified
      mechanically”. **The prose in `verify_claims.py` is recorded, not edited:** it is another
      spec's, it is read by `doc_truth`, and I-0 forbids running `doc_truth` locally to see what
      the edit would move. Repaired here as a precondition correction — agreement is now
      re-derived from the two committed files rather than from the record, so the flag cannot
      outrun its subject, and detection stays proved by construction in the generated case that
      was always there. The aggregate is SKIP / exit 2 over **22** rows with no measurement
      behind them: 16 `status: unmeasured` **plus 6 that say `status: measured` with
      `measured_at: null`**, derived through one shared predicate because the sibling test's
      docstring said “twelve” and the file had grown past it.

      **FINDING 46 — THE RECORDED HYPOTHESIS ABOUT THE LEDGER-GEN FAILURES IS REFUTED, BY READING
      RATHER THAN BY RUNNING.** The `'unavailable' == 'fail'` failure has nothing to do with the
      `ledger_gen`/`readme_gen` order. `mutations[1]` was
      `clean.replace(f"\n{GENERATED_END}", "", 1)` — it deletes the **end marker**, not the last
      generated line, so `probe_text` correctly reports `unavailable` (its own docstring: “if the
      markers are missing it reports unavailable”) and the test demanded `fail`. Repaired by
      partition: three drift mutations that keep both markers must report `fail`, and marker
      removal is asserted separately as `unavailable` — a clause the file **gained**. The
      `assert 1 == 2` is the same class one level up: the matrix carries one row per **registered**
      id while `status_counts` tallies the whole execution, **foreign ids included**, and the
      falsifying scenario is `registered_ids=('C1',)` with results for C1 and C2. Two subjects,
      one number. Partitioned, partition asserted exhaustive, row set pinned non-empty. **Both
      repairs are authored and diagnostics-clean and were NOT executed** — that module names a
      registry execution and I-0 forbids it in any form. `ci.yml::uplift-verify`'s fast step is
      the only sanctioned reader.

      **FINDING 47 — THE NINTH FAILURE IS `main`'s AND IT GATED EVERYTHING BEHIND IT.** Repairing
      this spec's eight was **necessary but not sufficient**: one red anywhere in the fast step
      keeps step 6 skipped, so the slow surface could never have run while it stood. Adopted by
      explicit operator decision (precedent: session 3's decision 2), ownership re-proved
      mechanically first (`git cat-file -e origin/main:<f>` exit 0, `git diff origin/main` empty).
      `aggregate_arm` sorts completed runs by `(seed, arm)` for R2.5 order-invariance;
      `_reference_mean_std` reduced in **arrival** order and compared with `==`, so numpy's
      pairwise summation differed in the last bits. The falsifying case is three runs at
      **seed 0** with arms `''`, `'0'`, `''` — **the arm component alone reorders them**, which is
      why no amount of seed-uniqueness reasoning would have found it. The reference now mirrors
      the documented sort: exact equality retained, **no tolerance introduced**, no production
      file touched. And because a mirrored sort could **mask** a subject that stopped
      canonicalising, order-invariance is now asserted directly — scoped to key-distinct inputs,
      because `sorted` is stable and the aggregate is invariant **up to ties**, not “entirely” as
      `uplift/harness.py`'s docstring claims. That overclaim is recorded, not edited.

      **CONFLICT O — CF-13 IS ENFORCED OVER A SCOPE THAT EXCLUDES EVERY ONE OF ITS VIOLATIONS.**
      `.kiro/steering/local-compute-budget.md` and `NEXT_SESSION_PROMPT.md` say “**three**
      pre-existing violations still sit in `tests/uplift/` and `tests/verify/`”; `HANDOFF.md`
      names two files. Measured by **AST** over all **354** `test_*.py` in the tree: **41 files,
      56 hardcoded `@settings(max_examples=…)` sites** — 37 files under `tests/uplift/`, 4 under
      `tests/verify/`. And `tests/verify/test_property_inventory_consistency.py` **does** carry a
      mechanical CF-13 check, but it walks `DECLARED_INVENTORY`'s 37 declared paths, and the
      intersection of that inventory with the 41 offenders is **empty**: every violation sits in a
      tree the check never reads. The most severe is
      `tests/uplift/test_reproduction_stability_property.py`, pinned at **4** examples against
      CI's 500 and the ≥100 obligation. **Surfaced, not repaired:** these are
      `decision-integrity-uplift-proof`'s files, and adopting a second owner's debt in the same
      session as finding 47's adoption is the broad change defect 22 rejects. Widening the check's
      scope is the durable repair and is the operator's.

      **A METHOD NOTE, because it is the same defect one level up.** The first draft of this
      count was a regex over raw text and reported 62 sites in 43 files — including four inside
      `tests/verify/test_inventory_budget_rule_property.py`, whose own docstring says
      `max_examples` is never set there and which exists to make exactly this point: a regex over
      raw text cannot tell a subject from its context. It had matched the assignments that file
      **quotes as test data**. The count above is from the parse tree.

      **WHAT SESSION 6 VERIFIED, AND ONLY THIS.** 21 tests green at `HYPOTHESIS_PROFILE=dev` over
      the three locally-runnable repaired modules (8 + 11 + 2), plus 13 over the replay-metrics
      property. `mypy --strict --no-incremental` clean on both changed non-test modules. Lint and
      format debt proven byte-identical at HEAD by materialising the committed blobs — **zero
      added**. Six cheap gates `0/0/0/2/1/0`, census exit 0 **unchanged at 140/63/2/75**,
      `pin_extractor_truth` **14/14/14**, `gate_surface --check` **0** (coupling 4 checked, not
      assumed: a comment-only workflow edit whose step name did not change moved nothing).

      **WHAT IT DID NOT VERIFY.** That the fast step is green — nine reds were repaired and a
      tenth may sit behind them; session 2r's lesson has fired four times. The two
      `test_ledger_gen_property.py` repairs. `mypy --strict` over the four changed **test**
      modules: attempted twice, exceeded the local 120s ceiling both times, abandoned; no CI step
      type-checks `tests/`. The slow step, and therefore the slow half of Properties 38–60.

    - **SESSION 6 — OBSTRUCTION 2.5's OTHER HALF IS LANDED. DISPOSITION (b), BY EXPLICIT OPERATOR
      DECISION. `quality-gates` step 18 is predicted to exit 0; CI has not yet said so.**

      **The floor was not lowered (R2.10) and the step did not gain `continue-on-error`
      (finding 35).** No floor value moves: `read_floor` still returns `0.70`/`0.80`, so
      `ratchets.json`'s two `floors.*.value` extractors and `doc-number-pins.yaml`'s pins are
      untouched and `pin_extractor_truth` still reports 14/14/14 — verified, because a
      declaration that moved a value would move registry counts immediately before an owed
      regeneration.

      **The declaration lives in the configuration, not behind a flag.** A CLI flag would let any
      caller silence any floor from any workflow line with no record of who did it or why.
      `infrastructure/quality/replay-floors.yaml` now carries `unmeasurable_in_ci:` on
      `kv_cache_hit_rate` with `declared: true` plus a **prerequisite**, a **blocked_on** and a
      **procedure** — the shape `infrastructure/data/dataset-licences.yaml` uses for the M5 terms
      behind an acceptance gate an agent must not accept (C74). No JSON Schema governs
      `replay-floors.yaml` (checked: `scripts/validate_schemas.py` does not read it and
      `infrastructure/quality/schemas/` holds only three unrelated schemas), so coupling 3 does
      not fire and well-formedness is enforced by the gate that reads it.

      **The verdict gained a fourth state, and the declaration its own.** `Outcome` gains
      `DECLARED_UNMEASURABLE` — exit 0, printed `[SKIP]`, a distinct value in the JSON, because a
      SKIP is not a PASS **in the record** as well as in the exit code. `Declaration` is a
      *separate* enum (`absent` / `malformed` / `honoured` / `void`), because the floor and its
      declaration are different subjects and folding them into one value would make “the floor is
      satisfied” and “the declaration is still true” indistinguishable — the conflation this gate
      refuses everywhere else.

      **Three clauses stop it being a mute button, and the honesty burden is carried by all
      three.** (1) **Fail-closed**: a block that cannot state its prerequisite, reason and
      procedure — or that carries an unrecognised key — declares nothing, the floor stays
      `UNAVAILABLE`, and the gate still exits 2. It is still *reported* when the floor measured,
      because present-and-unusable is a defect an operator should see. (2) **Falsifiable**: the
      block names the observation whose presence voids it, so it states its own refutation. If a
      measurement is ever obtained the declaration is `VOID` and the gate **FAILS until the block
      is deleted**, whichever side of the floor the number fell on — C74's rule in the other
      direction, since a flag that can disagree with its own subject is a claim rather than
      evidence. A declaration that could not go stale would be permanent. (3) **It silences
      nothing else**: a measured breach on any floor still fails, an undeclared absence on any
      floor still exits 2, and an unreadable floor cannot be declared about at all.

      **The prediction, and how it was taken.** `evaluate()`'s existing `measurers` seam was given
      the two measurements CI itself reported — tier routing `1.0000` over 200/200, kv gauge with
      no samples — while trace resolution ran **for real** against the committed 200-trace corpus
      and the generator's own `0xCAFEBABE`. Result: `[SKIP] kv_cache_hit_rate`,
      `[OK] tier_routing_accuracy 1.0000 >= 0.8000`, aggregate `declared-unmeasurable`, **exit 0**.
      No replay was performed (I-0). **This predicts; it does not prove.** If the real replay
      measures differently the verdict differs, and steps 19–23 have never executed on this branch
      or on `main`, so what they report when they first run is unknown rather than green.

      **FINDING 48 — THE FOURTH OUTCOME REACHED A REGISTRY ROW BEFORE IT REACHED THE TABLE THAT
      TRANSLATES IT, AND THE TRAP WAS DOCUMENTED TWO LINES ABOVE THE TABLE. SELF-INFLICTED, FOUND
      BY CI, REPAIRED IN THE SAME SESSION.**

      The first push of disposition (b) **reddened `quality-gates` one step EARLIER than the step
      it was meant to unblock.** Measured on run `34448902996`, sha `b8eba2f`: step 17 **C56
      failure**, step 18 **skipped behind it** — so the repair was still unjudged and the
      obstruction had moved backwards from 18 to 17, which had been `success` since session 4.

      **Read, not guessed.** `doc_truth`'s own line names the drift:
      `headline-counts … FAIL (README claims 2, suite reports 3); SKIP (README claims 11, suite
      reports 10)` — one check moved SKIP → FAIL. Every pin, **including both `replay-floors.yaml`
      pins (0.70 and 0.80)**, reported `[OK]`, so the declaration had moved no pinned value. The
      `SYNAPSE Truth Gates` run for the same sha then named the check outright:
      `C71 … check raised KeyError: 'declared-unmeasurable'`.

      **`replay_metrics` is registered as C71**, and `verify_claims.GATE_STATUS` is the shared
      table **nineteen** registry rows use to translate a gate's own verdict string into the
      registry's `PASS`/`FAIL`/`SKIP` vocabulary. A new `Outcome` member is a schema change, and
      that table is one of the fixtures carrying it (**coupling 3**). Session 6's wave-2 sweep
      grepped for consumers of the persisted artifact and of `Outcome` **inside** the gate and its
      property test, and did not grep for a *verdict translation* — so `_run_check` coerced the
      `KeyError` to FAIL, the registry counts moved, the README headline drifted, and C56 went red.
      **The comment block immediately above `GATE_STATUS` already describes this exact failure
      mode**, in the words "the three-key mapping those rows used could not express the fourth
      state and would `KeyError` on it — coerced to FAIL by `_run_check`, so never silent, but a
      mapping defect reported as a gate defect". It was read after the fact, not before.

      **Repaired at the declaration that misleads the checker, never at the call site.**
      `"declared-unmeasurable": "SKIP"` joins the table, for the same reason `unavailable` maps
      there: a floor whose measurement is declared unobtainable has established nothing about that
      floor. **That is stricter than the gate's own exit code, deliberately** — the step exits 0 so
      it can gate on the floors it CAN measure, and the registry row says the other one went
      unmeasured, so the published PASS count never absorbs a declared absence. Two vocabularies,
      one fact, and the published counts carry the strict reading. None of the six forbidden
      repairs was used: no default, no `Any`, no `type: ignore`, no narrowed scope, no lowered
      floor, no `continue-on-error`.

      **And the obligation is now mechanical instead of remembered.**
      `test_every_outcome_this_gate_can_report_is_translatable_by_the_registry` asserts that every
      `Outcome` member is a `GATE_STATUS` key **and** that only a genuine pass maps to `PASS` — the
      second clause catching the worse mistake, a non-passing state absorbed into the published
      count. It imports `verify_claims` for a dict and never executes the registry, following the
      two sibling tests that already do. **If a fact is worth discovering twice, it is worth a
      gate**; this one was discovered by a CI run that cost a push.

      **Predicted before the second push, so it can be checked rather than believed:** C71
      `FAIL → SKIP`, the nested suite `FAIL 3 → 2` and `SKIP 10 → 11` matching the committed README
      headline, C56 → PASS, step 17 → success, and **step 18 executing for the first time**. The
      arithmetic cannot be confirmed locally — `doc_truth` and `verify_claims` are on the never-run
      list — so CI is the only reader. **C44 and C69 stay FAIL and are not this spec's**:
      `data_fabric/ingest` module liveness, and `core-purpose-uplift`'s placeholder checkpoint
      registry, which is the pre-existing `task_claim_truth` red the sweep has reported for six
      sessions.

    - **SESSION 6-CI — DISCHARGED. `[x]`. THE WHOLE CHAIN CLEARED IN ONE RUN, AND THE SLOW SURFACE
      EXECUTED FOR THE FIRST TIME IN THIS SPEC'S LIFE.** Measured on `ci.yml` run `34501159046`,
      sha `1f4e876`.

      **`quality-gates`: conclusion `success`, all 26 steps.** First time on this branch, and
      steps 20–22 had never executed on this branch **or on `main`**:

      | Step | Result | Obstruction |
      |---|---|---|
      | 17 C56 narrative-truth | **success** | 2 — the finding-48 regression cleared |
      | 18 Golden-trace replay metrics | **success** | **2.5 CLEARED** — its first execution ever |
      | 19 Unit tests (all gated trees) | **success** | **3 CLEARED** — `test_cognition_phase`'s repair (`bf8693f`) judged at last |
      | 20 Per-package coverage floor | **success** | **4 CLEARED** |
      | 21 Spec coverage | **success** | **4 CLEARED** |
      | 22 Contract tests | **success** | **4 CLEARED** |
      | 23 Upload coverage | **success** | — |

      **Step 18's own output, and it matches the hermetic prediction in substance line for line —
      except that the tier-routing number is now a REAL 200-trace replay rather than a substituted
      one:**

      ```
      replay-metrics: 200 golden traces from tests/eval/golden_traces (seed 0xCAFEBABE)
      [SKIP] kv_cache_hit_rate: measured DECLARED UNMEASURABLE, floor 0.7000 -- ... declared
             unmeasurable in CI -- blocked on A GitHub-hosted runner has no Ollama ...
      [OK]   tier_routing_accuracy: measured 1.0000 >= floor 0.8000 (200/200 traces classified)
      [SKIP] replay-metrics: every MEASURED value is at or above its floor; at least one floor is
             declared unmeasurable in CI with its reason and procedure. A SKIP is not a PASS (I-7)
      ```

      **`uplift-verify` step 5, the fast surface: `850 passed, 1 skipped, 28 deselected, 2 xpassed`
      — ZERO FAILED.** Obstruction 5 **CLEARED**, and the arithmetic confirms the repair exactly:
      `838 + 9 repaired + 3 new = 850`, and `9 failed -> 0`. **That includes the two
      `test_ledger_gen_property.py` repairs, which were authored blind** — I-0 forbids running that
      module locally, so this run is the only thing that could ever have judged them, and it did.

      **`uplift-verify` step 6, the slow surface: it RAN. `1 failed, 59 passed, 936 deselected` in
      421s.** Obstruction 6 is no longer "never executed": the six slow properties, the 623-test
      regression floor, the subprocess fault-injection probe and `digital_twin`'s 1000-scenario run
      have all now run. **The job's conclusion is `failure` on that one test, and it is not this
      spec's — proven on both sides**, which is the "read the subject of a failure before treating
      it as yours" rule:
      - `tests/uplift/test_preserved_baseline_regression.py` exists on `origin/main`; this branch
        modified it (45 insertions / 16 deletions) and **touched no `pinecone` line and no
        `_PAID_CLIENT_TARGETS` line** — the failing assertion is byte-identical to `main`'s;
      - `uplift/consensus_arm.py`, which constructs the client, is on `origin/main` and
        `git diff origin/main` is **empty** — byte-identical.

      **FINDING 49 — THE FULL DEPTH OF THE CHAIN IS NOW KNOWN, AND SESSION 2r's LESSON HELD TO THE
      END.** Six obstructions were cleared across sessions 2r–6 and each one revealed the next; the
      last two (3 and 4) had never executed anywhere, so nothing before this run could have said
      what they would report. **They reported green.** The lesson is not that the predictions were
      right — it is that four of the six could only be read after the one in front of it moved.

      **FINDING 50 — THE BLOCKING I-1 GATE IS FAIL-OPEN TO `pinecone`, AND THE ONLY THING THAT SAW
      IT WAS A PROPERTY THAT HAD NEVER RUN.** `ci.yml::quality-gates` step 13 ("No paid API imports
      (I-1 — BLOCKING)") greps a **deny-list**:
      `openai|anthropic|cohere|replicate` — and `pinecone` is not in it. The slow property asserts
      the stricter and correct I-1 reading — that no paid SDK client is **constructed** on a
      reproduction path — and it reports `paid client used: ['pinecone.Pinecone']`.
      `uplift/consensus_arm.py:618,655` records the intent as an honest degrade ("the semantic cache
      is constructed without a Pinecone key", "no Pinecone key -> the cache reports itself
      unavailable"), so the *degradation* is deliberate; what the property objects to is that the
      paid client is constructed at all. **A deny-list is fail-open by construction** — the prompt
      already carries that lesson about workflow triggers, and here it is again on an invariant
      gate. **Recorded, not repaired:** both sides are `main`'s, I-1 is the highest-precedence
      invariant after I-0, and the choice between widening the grep, moving to an allow-list, and
      changing what `consensus_arm` constructs is the operator's.

      **What this leaf's `discharge:` line asked for, point by point.** `quality-gates` reached its
      end — `success`, 26 of 26. `uplift-verify` **ran**, was not skipped, did not report nothing,
      and **reached its end**: both functional steps executed and neither was skipped behind the
      other. Properties 38–60's first full CI execution has been read. **So this spec's property
      surface is no longer local evidence only, and `HANDOFF.md` no longer has to say it is.**

    - **SESSION 7 -- FINDING 51: THE THREE GENERATOR `--check` GATES AND `gate_surface --check`
      HAVE NEVER EXECUTED IN CI ON THIS BRANCH. They are skipped behind a pre-existing red, and
      nothing had noticed because the job's colour was already accounted for as "predicted red".**

      `truth-gates.yml::truth-gates` at HEAD `5f55d3a`, run `34505290344`, job
      `102965861607`, step by step: step 5 `Check_Registry gate` **failure**, and steps **6-12
      all `skipped`** behind it. Those seven steps are C56 narrative-truth, `readme_gen --check`,
      `ledger_gen --check`, `gate_surface --check`, `blocking-steps` propagation,
      `required_checks_truth` and `sweep_budget_truth`. Step 5's own log names the cause and it
      is not this spec's: `registry-gate: FAIL - 2 check(s) did not pass: C44=FAIL, C69=FAIL`,
      with `Summary: PASS=55 FAIL=2 PARTIAL=0 SKIP=10 TOTAL=67 REGISTERED=67`.

      **Why this is load-bearing for THIS session rather than a curiosity.** Task 26.5's owed
      regeneration is verified by asking whether the generated documents still agree with a fresh
      projection -- and the two gates that ask that question **cannot report on this branch.**
      The surviving readings are `ci.yml::quality-gates` **step 17** (C56, `success` at this
      HEAD, so C56 is PASS and is not among the two failures) and `gate_surface --check` run
      locally, which is category 5 and sanctioned. So the regeneration's proof is one CI gate
      plus one local gate, not three CI gates, and that must be stated rather than assumed.
      **This is the "read what got SKIPPED behind a failure" habit paying out a fourth time:**
      one pre-existing red at step 5 was hiding the execution status of seven gates, exactly as
      one 101-character line once gated 18 steps and 3 jobs.

      **Recorded, not repaired.** C44 and C69 are another owner's and predate this branch; the
      registry red is the honest state of a tree with two failing checks, and clearing it by
      excluding them would be the narrowing this spec exists to refuse.

    - **SESSION 7 -- FINDING 52: FINDING 50's CONSTRUCTION SITE IS MISATTRIBUTED, IN FOUR
      DOCUMENTS, AND THE SITE IT NAMES CONSTRUCTS NOTHING.** Read before acting on finding 50.

      Finding 50, `HANDOFF.md`, `NEXT_SESSION_PROMPT.md` and this leaf all cite
      `uplift/consensus_arm.py:618,655` -- `semantic_cache=SemanticDecisionCache(api_key=None)` --
      as the construction the property objects to. **It is not.**
      `orchestrator/llm/semantic_cache.py:39` reads `if api_key:` *before* the lazy
      `from pinecone import Pinecone; pc = Pinecone(api_key=api_key)`, so at `api_key=None` that
      branch is never entered and **no client is constructed there at all.** The comment at
      `consensus_arm.py:655` is therefore accurate about its own line and the finding built the
      wrong conclusion on top of it.

      **The site that does construct one**, and it is reachable from the same assembly seam:
      `agents/disruption_shield/inference/playbook_retriever.py:95-101` runs
      `if _HAS_PINECONE: pc = Pinecone()` inside `PlaybookRetriever.__init__` -- **with no key
      argument at all**, relying on the surrounding `except Exception` to swallow the failure.
      The path is `build_consensus_arm` -> the eight agent handlers ->
      `DisruptionShieldA2AHandler.__init__` (`handler.py:48`, `pipeline or
      DisruptionShieldPipeline()`) -> `DisruptionShieldPipeline.__init__` (`pipeline.py:119`,
      `retriever or PlaybookRetriever(...)`) -> the constructor above. The guard patches
      `pinecone.Pinecone` and records on **call**, and `playbook_retriever` binds the name at
      module import (line 20), so the attempt is recorded precisely because that module is first
      imported *inside* the guarded region -- the agent handler imports being function-local is
      what makes the patch visible to it.

      **The transferable lesson is the one this spec keeps paying for.** Finding 50 was derived
      from a COMMENT that described an intent, not from the code path that the assertion names.
      A citation is not a mechanism. **Attribute a construction by walking to the constructor,
      not by reading the docstring of the object that holds it.**

    - **SESSION 7 -- FINDING 53: I-1 IS ENFORCED TWICE, BY TWO DIFFERENT DENY-LISTS, AND THE
      SECOND ONE IS NARROWER AND ALMOST NEVER RUNS.** `.github/workflows/security.yml:98` carries
      a second `No paid API imports (I-1)` grep. It differs from `ci.yml:102` on both axes:
      - its pattern **omits `replicate` entirely** -- four clients where `ci.yml` greps five;
      - its scope is `agents/ orchestrator/ packages/ --include="*.py"`, where `ci.yml` also
        covers `api/ digital_twin/ data_fabric/ ml_pipelines/ scripts/`;
      - and `required-checks.yaml:248-251` declares the `security` job **ineligible**, reason
        `path-filtered`, because its `pull_request` is filtered to `**/requirements.txt`,
        `**/package.json`, `**/Dockerfile`. A commit touching none of those never produces it.

      So the same invariant has two enforcement points that disagree about what it forbids, and
      the weaker one is the one that mostly does not fire. **A rule enforced over the wrong scope
      is prose -- and a rule enforced twice, differently, is worse than either version alone,
      because a reader who finds one will believe the invariant is covered.** Widening only
      `ci.yml` would leave this divergence in place, so the wave-7 change lands in **both**
      carriers for the `pinecone` cause; adding `replicate` to `security.yml` is a SECOND cause
      and stays recorded here rather than folded into that diff (one diff, one cause).

    - **SESSION 7 -- FINDING 55: THE I-1 DENY-LIST IS NOT FAIL-OPEN TO `pinecone`. IT IS AN
      EXACT PROJECTION OF I-1 AS THE AUTHORITY STATES IT, AND `pinecone` IS OUTSIDE I-1's SCOPE
      BY AN ACCEPTED ADR. FINDING 50's PREMISE IS WRONG, AND SO IS THIS SESSION'S OWN PLAN.**

      Two authorities, both above a session plan in the precedence order:
      - **`CLAUDE.md` (authority 2) states I-1 as a closed list of four:** "NEVER import paid API
        clients (**openai, anthropic, cohere, replicate**) - CI blocks this (I-1)."
        `ci.yml:102`'s grep is `openai|anthropic|cohere|replicate` -- **exactly those four.** The
        gate is not an incomplete deny-list; it is a faithful projection of the invariant, and it
        is complete with respect to it.
      - **`docs/adr/ADR-018` (authority 5, status Accepted) SANCTIONS Pinecone, and chose it for
        being free:** "Pinecone Starter (**free**) provides 2 GB / 5 indexes", "Use **Pinecone
        Starter** (2 GB, 5 indexes **free tier**)". It names both construction sites as the
        intended implementation and declares a ChromaDB failover. A dependency deliberately
        selected for its zero-cost tier is not a paid API client, and adding it to I-1's list
        would contradict the decision record that put it there.

      **So the two rules are different rules, and finding 50 conflated them.** I-1 is about
      **paid** clients. What the failing property asserts is **R9.2**: no paid or hosted SDK
      client may be **constructed** on a reproduction or verification path -- a claim about
      network reachability and `$0` reproduction, which is why its `_PAID_CLIENT_TARGETS` also
      lists `boto3` and `ollama`, neither of which is on I-1's list either and neither of which
      anyone would add to it. The property is right and the grep is right; they are answering
      different questions.

      **And a text grep cannot answer the property's question at all.** Both sites are *guarded
      lazy imports*: `semantic_cache.py:39` reads `if api_key:` before importing, and
      `playbook_retriever.py` now reads `if _HAS_PINECONE and configured:`. A grep for
      `from pinecone` matches the line regardless of the guard, and so does a grep for
      `Pinecone(`. **The predicate the property needs -- "is a client constructed on this
      path?" -- is not expressible as a text match**, which is precisely why the property is a
      runtime guard over the real call graph rather than a grep. The durable repair, if the
      operator wants one, is a registered AST or runtime check (precedent: `substance_truth`,
      `training_truth`), which under task 24's rule owes an identifier, a
      `blocking-steps.yaml` entry and a `required-checks.yaml` decision in the same commit.

    - **SESSION 7 -- CONFLICT Q: THIS SESSION WAS INSTRUCTED TO WIDEN THE DENY-LIST TO
      `pinecone`, AND DOING SO WOULD CONTRADICT AUTHORITIES 2 AND 5. SURFACED RATHER THAN
      RESOLVED, AND THE PART THAT IS UNAMBIGUOUSLY CORRECT WAS LANDED INSTEAD.**

      The instruction was explicit and its cost was accepted with eyes open: widen the grep, and
      accept that step 13 exits 1 on two `main` files while everything behind it in
      `quality-gates` skips. The reason it is not executed as given is **not** the cost. It is
      that finding 55 makes the resulting red a **false positive**: after the construction guard
      below, neither site constructs a client without a configured key, so a gate reporting an
      I-1 violation there would be reporting one that does not exist -- on a **required** check,
      blinding **13 steps** (14-26, including the C56, replay, unit-test and coverage gates that
      cleared for the first time in session 6). **A fail-open gate replaced by a
      fail-loud-but-wrong one is not an improvement**, and the `mutation-fast-required-job`
      precedent in this very pin table declines exactly this trade: it refuses to "convert a
      documented, attributable gap into an unattributable red gate".

      **What was landed instead, because it is correct under every authority.** The construction
      guard at `agents/disruption_shield/inference/playbook_retriever.py`: the client is no
      longer constructed when no `PINECONE_API_KEY` is configured. That repairs the **actual**
      R9.2 violation and the **actual** red -- `uplift-verify`'s slow step, whose single failure
      is `paid client used: ['pinecone.Pinecone']` -- without touching I-1's scope, without a
      false red, and without adopting another owner's debt beyond the one line that causes it.
      The configured path is byte-for-byte unchanged, so nothing about how the key is read moves.

      **The operator's remaining choice, narrowed to something cheap.** Either (a) accept that
      I-1's four-client list is correct and R9.2's property is the gate for construction, which
      is what this session implemented; or (b) commission a registered construction gate with its
      couplings. **Widening the grep is no longer one of the options** -- not because of its cost,
      but because ADR-018 sanctions the dependency it would flag.

    - **SESSION 7 -- CONFLICT P: THE PIN COUNT IN THE HIGHEST-PRECEDENCE PROCEDURE IS
      ARITHMETICALLY IMPOSSIBLE, AND IT IS WRITTEN AS A STOP CONDITION.**
      `NEXT_SESSION_PROMPT.md` states: "`pin_extractor_truth` reports 14 declared today. It
      becomes **15** when checkpoint A graduates the parked derived-margin pin, and **16** only
      after the owed regeneration lands the two `s`/`S` pins. **Any other number is a defect.**"

      `pending_pins:` holds three rows in play -- `materiality-margin-derived-value`,
      `comparator-reference-reorder-point` and `comparator-reference-order-up-to`. Graduating one
      and then **two** takes 14 to 15 to **17**, not to 16. (The fourth parked row,
      `mutation-fast-required-job`, stays parked: its `activates_after` needs an operator
      decision on `mutation.yml`'s trigger, which is not this session's.)

      **Surfaced, not silently corrected, because of what it would have done.** A stop condition
      is checked mechanically at session close, so as written it would have halted a session that
      had done exactly the right thing -- and the halt would have looked like a pin defect rather
      than a documentation defect. This is the same class as conflict O: **a count carried in
      prose that no gate derives.** The durable repair is that the closing sweep should assert
      `declared == len(pins:)` read from the file rather than against a transcribed integer;
      recorded for whoever owns the prompt's regeneration.
    - _Requirements: —_

- [x] 28. Arm E -- the tuned static par-level control, and the two-term split of the regret
  - **Why this task exists, in one sentence.** The regret measured at run `34685048665` is a
    contrast against an **untuned** comparator, so it cannot distinguish a genuine foresight
    advantage from a par-level that was simply set badly. Arm E splits it into
    `tuning_gap + information_ceiling`. **The argument is not restated here** -- ADR-055 **D2.6**
    carries it, and finding 61 is the hypothesis it puts to a measurement.
  - **This task is the measurement that tasks 12 and 14 are held on.** Both point here.
  - **Arm E is a subsidiary arm, not a new judged contrast.** The verdict stays the A-D
    comparison; the split is reported beside it. That separation is what keeps a misbehaving
    arm E from discarding a real measurement (I-7 cuts both ways).

  - [x] 28.1 Commit the pre-registered tuning grid and the search module
    - discharge: ci.yml::uplift-verify fast shard (Property 81 is its proof)
    - **DISCHARGED 2026-09-12 BY SHARD NAME, not by the aggregate job.** Property 81's file
      `tests/uplift/test_tuned_static_arm_property.py` is placed by the glob
      `test_[pqrstuvwxyz]*.py` into **`uplift-verify-fast-2`**, and that shard reports `success`
      in run `35125413492` at sha `34d861b`. The aggregate job is red on the slow shard's
      finding-57 false positive, which is another owner's and unrelated to this leaf -- naming
      the shard is what makes this an honest discharge rather than a verdict read off the wrong
      subject.
    - Files: `infrastructure/quality/comparator-tuning.yaml`, `uplift/tuning.py`
    - The grid is **pre-registered**: 18 `(s, S)` candidates, **including the incumbent's own
      pair**. That inclusion is deliberate and load-bearing -- it is what makes prediction 3
      below able to fail honestly rather than by construction.
    - `tuning_seeds` start `1000` count `100`, **disjoint from the measurement's
      `range(replicates)`**. `seed_overlap_refusal` **enforces** the disjointness rather than
      documenting it; an overlap would tune and measure on the same draws.
    - `tune_par_level` takes an **injected** `cost_of(seed, point)`. That injection is what lets
      the argmin, the tie-break and every refusal be proven at the fast suite's budget with no
      twin run at all (I-0).
    - `select_levels` carries a **declared** deterministic tie-break, and `tie_broken` is
      recorded -- not as an error, but because a tie means the grid's resolution is coarser than
      the difference it is being asked to resolve.
    - `TuningUnavailableError` on an unreadable, non-mapping or empty grid -- never a default.
    - Local verification is recorded once, at 28.2, and it is **not** a discharge.
    - _Requirements: 5.2, 5.3, 5.36_

  - [x] 28.2 Write property test for the search and the decomposition identity (Property 81)
    - discharge: ci.yml::uplift-verify fast shard
    - **DISCHARGED 2026-09-12: shard `uplift-verify-fast-2`, `success`, run `35125413492`, sha
      `34d861b`.** Same shard, same run as 28.1; see that leaf for why the shard is named rather
      than the aggregate job.
    - `# Feature: decision-quality-proof, Property 81: The tuned static arm is the pre-registered
      grid's out-of-sample minimum, and the decomposition it induces is exact`
    - File: `tests/uplift/test_tuned_static_arm_property.py` -- **19 tests, no simulation**, so it
      belongs to the fast shard rather than behind `-m "slow"`.
    - The identity is asserted **exactly over `Fraction`**, not to a float tolerance: both terms
      are differences of the same three means, so the middle term cancels over the reals. The
      float residual is **reported** by `decomposition_residual` and the reader picks a tolerance
      they can defend (finding 56). Asserting a blurrier claim in order to pass would be the
      forbidden repair.
    - Budget inherited from the root `conftest.py` profile. No literal `max_examples`.
    - **LOCAL RESULT, AND IT IS NOT A DISCHARGE.** Property 81 was run locally at
      `HYPOTHESIS_PROFILE=ci`: **19 passed in 63 s**. Recorded here because the file is pure
      arithmetic and `ci` is the budget that will judge it -- but **a local green is not a CI
      green** (I-7), which is why 28.1 and 28.2 stood at `[~]` carrying `last-checked:` lines
      until the discharge job executed at this revision. It has now executed; the CI green above
      is the discharge, and this local run remains what it always was.
    - Locus: `ci.yml::uplift-verify` fast shard.
    - _Requirements: 5.2, 5.3, 5.36_

  - [x] 28.3 Wire arm E into the comparator and report the two-term split
    - discharge: uplift.yml::twin-regret
    - **DISCHARGED 2026-09-12 by run `35125443185`** (`uplift.yml::twin-regret`, dispatched by
      label) at sha `34d861b`: `status: measured`, 200/200 replicates usable, and the artifact
      keys listed below present in the verdict. The numbers and what they license are recorded
      once, at 28.5.
    - Files: `uplift/foresight.py`, `uplift/regret.py`
    - `run_single_arm` drives ONE arm through the shared `_make`/`_drive`, so **an arm's physics
      is decided in exactly one place**. Without it the levels could be selected under one
      cadence and measured under another, and the split would be a comparison of two twins.
      `ThreePassResult.tuned_static` carries the arm; `usable_for_tuning_gap` is the split's own
      usability predicate.
    - `ARM_LABELS` gains `tuned_static`. Arm E joins `arm_cost_family` **deliberately**: leaving
      it out to stop `hindsight_arm_is_pointwise_best` from flipping would be **narrowing a
      checker's scope**, and including it makes that claim strictly stronger.
    - `decomposition_refusal` reports **beside** the verdict and never overwrites it. A
      **negative** tuning gap is made loud because it makes `information_ceiling` *larger* than
      the regret it decomposes -- and the ceiling is the denominator E3's hard gate reads, so the
      error direction is the **permissive** one.
    - A **second, independent** interval is reported for the gap as `tuning_gap_interval`. It is
      not the judged contrast's interval and must not be read as one.
    - New artifact keys: `tuned_static_levels`, `tuned_static_mean_cost` (selected candidate over
      the **tuning** seeds), `mean_tuned_static_cost` (over the **measurement** seeds),
      `tuned_static_tie_broken`, `tuned_static_candidates`, `tuning_seed_range`, `tuning_surface`,
      `tuning_grid_source`, `tuning_gap`, `information_ceiling`, `tuning_gap_interval`,
      `decomposition_residual`, `decomposition_admissible`, `decomposition_refusal`,
      `replicates_usable_tuned_static`.
    - _Requirements: 5.1, 5.3, 5.4, 5.33_

  - [x] 28.4 Pre-register arm E's predictions before the label is added
    - **`[x]` ON LANDING, AND THE REASON IS THAT ITS DEMO IS NOT A JOB.** The observable is that
      these predictions exist in this ledger in a commit that **precedes** the measurement run --
      checkable from **git history**, not from a CI verdict. **No `discharge:` line is written
      here on purpose**: naming a job that cannot judge this would be a false owner, and a
      `[~]` would owe a harvest against a job that will never report on it.
    - **A prediction recorded after the number arrives is not a prediction.** Every clause below
      is falsifiable **by the run alone**, and each names the artifact key it is read against.

    **PREDICTION 1 -- ARMS A-D ARE UNPERTURBED, TO EVERY DIGIT.**
    `comparator_headroom_vs_foresight` must read `8.937888952967558`, `regret_vs_foresight` must
    read `-0.8123524459522771`, and `regret` must read `0.4533668749999997` with its interval
    `[0.4524633333333333, 0.45426833333333333]`. Arm E is constructed **LAST** inside
    `run_three_pass` precisely so it cannot shift the substreams. If any of these moves, adding
    arm E perturbed an arm it was supposed to sit beside -- **that is a finding about arm
    independence, not a licence to read the new numbers.** This is the **fourth** consecutive
    session to make this prediction.

    **PREDICTION 2 -- `decomposition_residual` IS ZERO TO FLOATING-POINT TOLERANCE.** The
    identity is a theorem over the reals, and Property 81 proves it **exactly over `Fraction`**.
    A non-trivial residual means the two terms were computed from **different denominators**.

    **PREDICTION 3 -- `decomposition_admissible` IS `True`**: the tuning gap and the information
    ceiling are both non-negative, and the usable-replicate counts agree. **This one CAN fail
    honestly, and that is why it is worth stating.** The grid contains the incumbent's own
    levels, so the search cannot lose to the incumbent on the **tuning** seeds -- but arm E is
    measured **out-of-sample**, and it can lose there.

    **PREDICTION 4 -- `hindsight_arm_is_pointwise_best` STAYS `True`** with arm E in the family.
    A `False` means arm D is not the objective's minimiser and ADR-055 **D2.5.4** needs repair.
    It does **NOT** mean arm E is wrong.

    **PREDICTION 5 -- THE ONE THAT DECIDES THE PROJECT, WITH ITS ARITHMETIC STATED SO IT CAN
    FAIL.** `tuning_gap + information_ceiling = 0.4533668749999997`, and the whole of that regret
    is `on_hand`: `dominant_regret_share` is `1.0000000000000009` with every other term exactly
    `0.0` on run `34685048665`. The incumbent holds about **0.7382** objective units of inventory
    and the hindsight arm about **0.2849**. Finding 61's hypothesis is that most of the gap is
    **TUNING**, because the comparator replenishes **instantaneously** and foresight therefore
    buys no timing advantage. So the prediction is **`tuning_gap > information_ceiling`**, and
    more sharply that **`information_ceiling` lands BELOW the committed materiality margin of
    `0.40`**.
    - **What each branch licenses under the operator's HARD GATE, stated before the number
      arrives.** A ceiling **below** the margin: E3's floor and task 25's claim may **NOT** be
      denominated against the incumbent arm, and **structures 1 and 3 are reinstated**. A ceiling
      **at or above** the margin: the headroom is genuinely **information-limited**, and E3
      proceeds as planned.
    - **NEITHER BRANCH IS PREFERRED HERE, AND THIS SESSION'S LEAF COUNT IS NOT A REASON.**
      Reinstating structures 1 and 3 **adds** leaves. That is the **mirror** of the scheduling
      temptation task 14 names in its own body, where firing the tripwire would have **deleted**
      twenty-one. A measurement that pays the schedule in either direction is the one to
      distrust, and the direction of the payment is not evidence.

    **NOT PREDICTED, AND MUST NOT BE INFERRED FROM ANY CLAUSE ABOVE:** which grid point is
    selected (`tuned_static_levels`), whether `tuned_static_tie_broken` is true, arm E's absolute
    holding figure (`mean_tuned_static_cost`), and the width of `tuning_gap_interval`.
    - _Requirements: 5.2, 5.3, 5.4_

  - [x] 28.5 Run the labelled measurement and record the verdict
    - discharge: uplift.yml::twin-regret
    - **RESULT, 2026-09-12, AND IT SUPERSEDES THE "NOT YET RUN" CLAUSE BELOW.** Run
      `35125443185` at sha `34d861b`, `uplift.yml::twin-regret` dispatched by label:
      `status: measured`, 200/200 replicates usable. **All five pre-registered predictions from
      28.4 resolved, and all five CONFIRMED** against their wording as it already stood.
      - Arms A-D unperturbed to every digit, the **fourth** consecutive session:
        `comparator_headroom_vs_foresight` `8.937888952967558`, `regret_vs_foresight`
        `-0.8123524459522771`, `regret` `0.4533668749999997` with interval
        `[0.4524633333333333, 0.45426833333333333]`.
      - `tuning_gap` `0.38812253172657085`, interval `[0.3870638568995475, 0.38909283394762645]`;
        `information_ceiling` `0.06524434327342887`; `decomposition_residual` **exactly `0.0`**;
        `decomposition_admissible` `True`; `hindsight_arm_is_pointwise_best` `True` over the
        **five**-arm family.
      - Selected levels `s=20, S=30` -- a **unique** minimum over 18 candidates, the incumbent
        ranked **15th of 18**. Out of sample the arm costs more, which is the direction it must
        move: tuning-seed mean `1.696209281289319` against measurement-seed mean
        `1.696864596506129`, higher by `0.000655`.
    - **THE RESULT, STATED ONCE. 85.6% of the measured regret is baseline mis-tuning; 14.4% is a
      ceiling on information value** -- a ratio of **5.95 to 1**. The ceiling is about **0.82
      service-point equivalents** against a pre-registered margin of **5.0**.
    - **AND THE PART THAT WAS NOT PREDICTED, WHICH IS SHARPER THAN THE PART THAT WAS: neither
      addend is material on its own.** `tuning_gap`'s interval
      `[0.3870638568995475, 0.38909283394762645]` sits **below** the committed margin of `0.40`
      and **excludes** it; the ceiling is far below. **So the `material` verdict is produced only
      by their SUM.** Neither component clears the bar the project set itself.
    - **THE FINDING IS CONSERVATIVE, in the direction that matters.** The selected point is
      interior in `s`, so it is not a grid-edge artefact -- and a finer grid could only find a
      **lower** tuned cost, which makes the tuning gap **larger** and the ceiling **smaller**.
      `0.0652` is an upper bound on an upper bound.
    - **WHAT THIS LICENSES, AND BOTH HALVES ARE BINDING.** The ceiling landed below the margin,
      so prediction 5's first branch fires: E3's floor and task 25's claim may **NOT** be
      denominated against the incumbent arm -- the honest baseline is the **tuned control at
      `s=20, S=30`** (notes added at 17.2, 17.5 and 25, marks unchanged) -- and **structures 1
      and 3 are reinstated** (task 12's disposition block carries the reinstatement).
    - **Finding 4 is substantively TRUE, and R5.3's mechanical test could not see it:** it fired
      `material` correctly, about the wrong quantity. **Task 11 stays `[x]`** -- its verdict was
      correctly recorded and correctly discharged, and nothing here reopens it. What changed is
      what that verdict **licenses**.
    - Design reasoning: ADR-055 **D2.7**. Not restated here.
    - **OPEN, CI-GATED, AND DELIBERATELY NOT OFFERED AS AUTHORABLE** -- the pre-run state, kept
      as the record of why this leaf was never authorable. An open leaf carrying a
      `discharge:` line is CI-gated by this ledger's own rule, so the census will not offer 28.5
      in an authorable batch. That is intended: there is nothing to author here. The work is a
      run, and the only honest local state is "not yet run".
    - Record the verdict the instrument produces, against the five predictions at 28.4 **as they
      are already written**. Do not re-word a prediction after reading the number.
    - Report which branch of prediction 5 the ceiling selected, and act on the operator's hard
      gate accordingly -- including reinstating structures 1 and 3 if the ceiling lands below the
      margin, and saying so plainly if it does not.
    - A refusal (`decomposition_admissible` false) is a **result**, not a failed run: record the
      `decomposition_refusal` reason and leave the A-D verdict alone.
    - _Requirements: 5.3, 5.4, 5.34_

### Phase 7 -- the session-11 re-cut's own leaves

The session-11 plan (approved 2026-09-29) re-cut R5 and R7 and deferred every leaf that now carries
a `deferred:` line; this phase holds the work the re-cut itself creates. **Operator decisions,
listed once here and cited elsewhere by label:** **1=a** no real-data anchor -- world values are
declared `chosen`, fidelity stays `unknown`, and C60 records `unavailable` by decision; **2=a** the
headline is the ADR-055 D2 scalar objective; **3=a** the information pathway is forwarded and
probed, agent internals untouched; **3=c** 20.3 and 21 are deferred; **3=d** 17.7 and 17.8 are
deferred; **3=e** finding 57's repair is adopted; **Q1=a** `Par_Level_Reorder` orders on inventory
position; **Q2=a** the binding recommendation is applied unless a hard guardrail BLOCKed it,
withheld decisions are counted, and the claim is worded "recommendations, if executed"; **Q3=c**
the declared world values are researched first. The session record is `SESSION_PROTOCOL.md`'s
progress ledger; design reasoning is ADR-055.

- [ ] 29. The re-cut's own work: terminal deferral, finding 57, the double-count, the objective headline, and the information pathway
  - **SESSION-11 CI REMEDIATION, 2026-10-01 -- findings recorded here because their code lives
    outside this spec; each repair's rationale also sits at its mechanism.**
    - **FINDING 82 (read; inferred, not executed).** `AuditLogger.log_decision` passes
      `audit_id=row.id` to the outbox before any flush, while `audit_consensus.id` is a
      Column-level `default=uuid.uuid4` applied at flush, so consensus outbox rows are written
      with a NULL `audit_id`; the ORM model declares that column `nullable=False` while migration
      0004 made it nullable (`synapse_common/outbox.py` docstring) -- model/migration drift that
      hides it. Pre-existing, not a CI failure, not repaired: the fix is a flush (or an explicit
      id) before the enqueue, proven against a real Postgres -- `integration.yml::
      audit-chain-tamper`'s service can host that test.
    - **FINDING 83 (measured).** Frontend `audit-supply` stays red on one CRITICAL advisory,
      GHSA-jrc7-96c5-q579 (maplibre-gl <= 6.4.0, fixed in 6.4.1; we resolve 4.7.1). The fix is a
      MAJOR upgrade (v6 is ESM-only with no default export and needs `setWorkerUrl` under a
      bundler); its main failure mode, a 404'd worker that renders no tiles, is invisible to every
      CI check, so it is an operator decision, not part of this batch. The HIGH image-size
      advisory is cleared by removing the unused `@deck.gl/geo-layers`; the committed lockfile
      is regenerated by `frontend-lockfile-regen.yml` (label `regen-lockfile`, artifact only).
      - **UPDATE 2026-10-11 (decided under the operator's delegation of 2026-10-02; not yet observed).**
        - P1 upgrades `maplibre-gl` to `^6.4.1`. CI resolves 6.14.0, the latest 6.x on 2026-10-11;
          the vulnerable range is `<= 6.4.0`.
        - Changes: `setWorkerUrl` through Vite's `?worker&url` (`basemap.ts::prepareMapLibre`), and
          `import * as maplibregl`.
        - The observable this finding said no check had: `frontend/tests/e2e/map-worker.spec.ts`.
          It asserts that a dedicated Worker starts from the hashed
          `assets/maplibre-gl-worker-*.js`, that the asset is served as JavaScript, and that
          maplibre's worker runtime boots in it.
        - Rejected: an audit exception, because policy forbids ignoring a production advisory.
        - **MEASURED on Frontend CI run 38291036628 (sha 5c2f2b3):** `audit-supply` `success`, and
          `map-worker.spec.ts` passed on its first attempt (1.3 s), its worker booting from
          `assets/maplibre-gl-worker-BVA-2wZ2.js` (506.1 kB). The first P1 run (sha ba02a1b)
          never reached either check: every install failed on Node 20 (finding 93).
    - **FINDING 84 (read).** The Frontend `e2e` and `e2e-harness` failures were masked on main
      twice over (`test.skip` when the harness driver was absent, then `|| true` on the step)
      and on this branch by `quality` failing upstream. Three root causes: Mission Control
      rendered no `[data-universal-state]` element; LivingMap mounted a HeatmapLayer on every
      render with a fresh empty array (deck.gl's 4M-point max pass froze the page under
      SwiftShader -- measured in the traces); the JTBD decision fixture carried a non-UUID id the
      app's own reshape refuses. Repaired in the app and the harness; no assertion weakened.
      **Measured on run `36959909043` (sha `aa19d9a`): 9 failing Playwright tests became 2**, and
      each of the two had a further cause the first ones had hidden: the Shell top bar could not
      wrap, so Mission Control overflowed a 360 px viewport by 264-303 px; and every MSW
      `worker.start()` patches the `WebSocket` global, so a flapped socket's reconnect opened
      itself within one backoff draw (< 500 ms) and the not-live state could close unobserved.
      Repaired in `Shell.tsx` and the harness (the stream driver reclaims its edge, as
      `src/test/setup.ts` already did for Vitest). Predicted next: `mobile-reality` fails on
      its LCP budget (main chunk complete 3.9 s after navigation under 3G vs 2.5 s; the spec's
      header calls LCP "measured and annotated" while its body asserts it -- an operator call).
    - **FINDING 86 (measured; critical path read from the run's Playwright trace).**
      - On Frontend run `36976628938` (sha `5eef6ee`), `mobile-reality` measured LCP on "/" at
        6316 ms, and 5656 ms on retry, against the 2500 ms Web_Vitals_Budget. Overflow and CLS
        passed.
      - `mobile-lighthouse` asserts `largest-contentful-paint` at `warn`
        (`lighthouserc.mobile.json`). It measured 6042 ms and 7056 ms and the job succeeded. The
        `mobile-reality` spec's header called Lighthouse the authoritative mobile LCP gate, which
        was false: the spec's own assertion is the only blocking one, and P1 corrects the header.
      - About 1361.5 kB was requested before 6400 ms. The first-render set was about 923 kB:
        `InterVariable.woff2` 344 KB (preloaded); index 169; deck 176 (eager via LivingMap ->
        `@viz/deck-gl/layers`); viz 83; react-vendor 66.5; visx 30; zod 12.8; query 11; css 8.6;
        SpaceGrotesk 22. The lazy map chunk (213 KB) started at about 6.0 s.
      - Read in a local build of 2026-08-01: the entry also imported Vite's preload helper and
        three tslib helpers from `deck-*.js`, and `clsx` from `viz-*.js`, because Rollup puts a
        manual chunk's static dependencies into that chunk.
      - P1's repairs; no assertion changed:
        - the Inter preload is dropped, and a metric-matched `Inter Variable Fallback` face is
          named in tailwind `fontFamily.sans`;
        - the map canvas sits behind one lazy module (`LivingMapCanvas`);
        - every route except "/" is lazy (`LazySurface`);
        - a `runtime` manual chunk claims clsx, every tslib copy and the preload helper;
        - a blocking build step, `Entry preloads exclude the heavy viz chunks (FE-INV-025)`
          (`check-entry-preloads.mjs`), fails when a `deck-`/`map-`/`graph-` chunk is eager or
          missing from the build. `viz-` and `visx-` are listed, not forbidden, until a CI table
          shows them absent.
      - Predicted for P1: the guard's eager JS set is index, react-vendor, query, zod and runtime
        only. LCP on "/" is predicted at 2.2-3.5 s, so a value at or under 2.5 s is NOT predicted
        with confidence.
      - Flipping Lighthouse's LCP assertion to `error` is deferred to session 12.
      - **MEASURED on Frontend CI run 38291036628 (sha 5c2f2b3).** The guard's eager JS set is
        exactly the predicted five -- index 120.6, react-vendor 66.3, zod 12.4, query 10.4 and
        runtime 1.1 KiB gzip -- with the SpaceGrotesk preload and the stylesheet: 240.8 KiB gzip
        listed, against 916.6 KiB in the 2026-08-01 local build. `mobile-reality` on "/" measured
        LCP 2292 ms, CLS 0 and INP 112 ms, and PASSED, on its first attempt. That is one sample
        with 208 ms of margin, not a distribution. `e2e` reads 21 passed, 0 failed, 8 skipped
        (19/1/8 at `5eef6ee`).
    - **FINDING 88 (measured; the comparison is not a strict A/A).**
      - At `5eef6ee` (run `36976628938`), the R8.10 step rejects the committed placeholder
        effectiveness baseline (5 `missing-stamp` plus `uniform-metrics`).
      - Two harness scorecards at seed 30000, on consecutive commits `aa19d9a` (run `36959909043`)
        and `5eef6ee` (run `36976628938`), differ in latency by up to 94%:
        catch-disruption-before-cascade 13.4 -> 6.9 ms, and resolve-escalation-correctly
        133 -> 157 ms. The committed `latencyPct` is 0.10.
      - `67a459f` changed the harness's WebSocket driver between those commits, so this bounds
        run-to-run variation rather than isolating noise. A strict A/A, re-running `e2e-harness`
        once on one sha, is the next measurement.
      - Committing a measured baseline now would trade a true red (no baseline) for a false one
        (noise).
      - Recommendation for the owner (purpose-achievement-audit R8.10 / Req 4.3): a median of k
        runs with a MAD-scaled band, or an absolute resolution floor for latencies in single-digit
        milliseconds.
      - `effectiveness-ratchet` stays red BY DESIGN until that is decided. Widening `latencyPct`
        is forbidden.
    - **FINDING 89 (read from source, not probed).**
      - `frontend/src/surfaces/auth/useBootAutoLogin.ts` signs every visitor in as admin on boot,
        and falls back to a development credential compiled into the bundle.
      - With the repository public since 2026-10-02, that credential is readable in source and
        ships in every production bundle built from this tree. Any deployment of such a build
        signs anonymous visitors in as admin.
      - Not changed in P1, because it is a product and security decision. The options are: remove
        the fallback, gate auto-login on a build-time development flag, or rotate the credential
        server-side. **Raise it first.**
    - **FINDING 90 (measured).**
      - `frontend.yml::fe-invariants` (FE-INV registry coverage) was `skipped` on all 40 PR runs
        read, back to run `34366753685` (2026-09-09). It
        `needs: [quality, e2e, e2e-visual, e2e-harness]`, and `e2e` failed throughout.
      - If P1's `e2e` passes, `fe-invariants` runs for the first time in that window, and it is
        predicted NOT to pass. `infrastructure/quality/fe-invariant-attestation.yaml`
        deliberately leaves FE-INV-013, -014, -020, -024, -025 and -031 unattributable, which
        `frontend/spec/check_fe_invariants.py` reports as `unavailable` (exit 2) at best, and
        `fail` if any enforced invariant's listed suites skipped or failed.
      - Its inputs cannot be pre-checked: the run-record artifacts carry `retention-days: 7`, and
        the `5eef6ee` records were already deleted when read on 2026-10-11 (artifact API 404).
      - Owner: purpose-achievement-audit (R8.7 / R12.4).
      - P1 narrows FE-INV-025's reason: the new build step blocks `deck-`/`map-`/`graph-` but not
        `visx-`, which the invariant also names. That is recorded in the attestation file's comment.
      - **MEASURED on Frontend CI run 38293903740 (sha 0745290), its first run in the window:
        FAIL.** Summary `INVARIANTS=75 ENFORCED=75 ATTESTED=60 EXECUTED=786 SKIPPED=16 REPORTS=4`.
        The six unobservable invariants are as predicted (013, 014, 020, 024, 025, 031). The
        verdict is FAIL, not `unavailable`, because six more read `not_executed`: FE-INV-010, -011,
        -022, -029, -056 and -063. Each names a top-level e2e spec (`smoke`, `cockpit`, `demo`,
        `task-completion.jtbd`, `spatial-visualization`) whose tests DID run in the same run.
      - **Root cause of those six (read):** `paths_match` in `frontend/spec/check_fe_invariants.py`
        requires at least two shared trailing path segments, and its docstring assumes
        Playwright reports paths relative to `frontend/`. Playwright reports them relative to
        `config.rootDir`, which is `frontend/tests/e2e` (read in this run's JSON report), so a
        top-level spec is the bare one-segment `smoke.spec.ts` and can never match. Specs in a
        subdirectory (`a11y/`, `visual/`) do match.
      - The repair is the owner's (purpose-achievement-audit R8.7): resolve each Playwright
        `file` against `config.rootDir` before comparing. Even after it, the job reads
        `unavailable` until the six unobservable invariants gain an enforcer.
    - **FINDING 91 (read; inferred from code and the `5eef6ee` e2e log).**
      - `frontend/tests/e2e/smoke.spec.ts` ("every route ... a11y-clean") seeds no session. Under
        `pnpm preview` every `/api` call is refused (`ECONNREFUSED` proxy errors in run
        `36976628938`'s e2e log), so boot auto-login fails and `RouteGuard` sends all 11 of its
        routes to `/login`. The axe matrix has scanned the sign-in page eleven times, and never a
        surface.
      - Not repaired in P1: seeding a session would put ten surfaces under axe for the first time,
        which is a discovery run, not a confirmation.
      - The repair: seed the admin session as `cockpit.spec.ts` does, and wait for the surface's
        `h1` before `analyze()`. It belongs to the console a11y owner, with its own CI run.
      - Related: FE-INV-031 is unattributable because `frontend.yml` defines no a11y job.
      - **CORRECTION, 2026-11-14 (read in session 13, against ADR-057).** An anonymous visitor
        no longer lands on `/login`. Viewer routes render after the boot splash, and the ops
        and engineer routes render "Insufficient authority". The repair line above is what
        `92bc954` did (task 32.5), and that repair's first run found findings 137 to 139.
    - **FINDING 92 (inferred from code; owed before PR #84 merges).**
      - P1 route-splits 14 surfaces (only Operations and Council Theater were split before), and
        none has a failed-chunk state.
      - A rejected lazy import renders React Router's default "Unexpected Application Error!" with
        no retry. In production, nginx `try_files` answers a stale chunk with `index.html` after a
        deploy, so the import rejects. `React.lazy` caches the rejection, so remounting cannot
        retry.
      - The repair: an error boundary inside `LazySurface` that renders an error Universal_State
        with a reload, or an `errorElement` on the root and `/login` routes.
      - Not in P1: no CI check observes it, and new UI code that cannot be type-checked or run
        locally would turn P1's frontend run into discovery.
    - **FINDING 93 (measured; a discovery P1 should have made before pushing).**
      - P1's first frontend runs on sha ba02a1b (Frontend CI 38287788536, Security Scan
        38287788452, Lockfile Regeneration 38287793681) failed at `pnpm install` in every job
        with `ERR_PNPM_UNSUPPORTED_ENGINE`: maplibre-gl 6.14.0 -> `@maplibre/maplibre-gl-style-spec`
        26.4.4 -> `@mapbox/jsonlint-lines-primitives` 2.0.3 declares `engines.node >= 22`, every
        frontend job ran Node 20.18.3, and `frontend/.npmrc` sets `engine-strict=true`.
      - P1's dependency reading stopped at maplibre's own `engines` (`>=16.14.0`). A registry
        crawl of maplibre-gl 6.14.0's tree (depth 5, after the fact) finds that one package the
        only one above 20. Node 20 itself reached end-of-life on 2026-04-30.
      - Repair: every frontend Node pin moves to 22.23 LTS (`frontend.yml` x13, `security.yml`,
        `integration.yml::real-stack-run`, `frontend-lockfile-regen.yml`, `frontend/Dockerfile`
        `node:22.23-alpine`), and `engines.node` becomes `>=22.0.0`. No locked package's
        `engines` rejects 22.23.3 (lockfile scan, 774 declarations).
      - Rejected: an override pinning the transitive package back (it silences the constraint),
        and `engine-strict=false` (it removes a refusal). Node 24 (active LTS) is the longer-lived
        line but a larger, unmeasured toolchain jump.
      - Still on Node 20, both EOL and neither installing the frontend:
        `ci.yml::chromatic-color-gates` (`design-system/color`'s `npm ci`) and
        `infrastructure/oracle/setup_oracle_vm.sh`.
      - **MEASURED on sha 5c2f2b3:** every frontend install passed on Node 22.23 -- Frontend CI
        run 38291036628, Security Scan run 38291036640 and Lockfile Regeneration run
        38291044430, whose artifact resolves `maplibre-gl` 6.14.0 and
        `@mapbox/jsonlint-lines-primitives` 2.0.3 with a `package.json` identical to the
        committed one.
    - **FINDING 94 (measured symptom; mechanism read in query-core, interleaving inferred).**
      - On Frontend CI run 38291036628 (sha 5c2f2b3), `e2e-harness` failed one JTBD on both
        attempts: "Identify which agent degraded and why", with `HarnessDriveError: refetch did
        not settle within 30000ms; still fetching: [["system-autonomy","bengaluru"]]`. The
        serial suite then skipped the remaining JTBDs, so no scorecard was emitted. It passed at
        `5eef6ee`, and P1 did not touch the harness.
      - Mechanism (read): when a query is still on its first fetch it holds no data, and
        `Query.fetch` (query-core 5.100.11) answers a refetch of it with the in-flight
        retryer's promise instead of a new fetch. `seedScenario` restarts the MSW worker
        (`reseedWorker`) and then invalidates. An attempt the stopped worker took is never
        answered, so the invalidation waits on it until the 30 s deadline.
      - Why now (inferred, not traced): P1's lighter entry and route split changed boot timing,
        so the autonomy query's first fetch is still in flight when the second scenario
        re-seeds. The first JTBD keeps the boot seed and never restarts the worker.
      - Repair: `refetchAll` cancels in-flight queries before invalidating. Cancelling rejects
        each fetch at once and reverts its query to idle, so every active query is fetched
        afresh from the edge as now seeded. The 30 s refusal is unchanged; no assertion moved.
      - Predicted for the next run: `e2e-harness` succeeds with all five JTBDs measured;
        `effectiveness-ratchet` then runs and is red by design (finding 88); `fe-invariants`
        then runs and does not pass (finding 90).
      - **MEASURED on Frontend CI run 38293903740 (sha 0745290): all three held.**
        `e2e-harness` `success`. `effectiveness-ratchet` `failure` on exactly the R8.10
        rejection read at `5eef6ee` (5 `missing-stamp`, `uniform-metrics`). `fe-invariants` ran
        and FAILED (finding 90).
  - **SESSION 12, 2026-10-15 -- open decisions (a) and (e), measured.**
    - **PRE-REGISTERED before attempt 2 is read: the strict A/A of finding 88.** `e2e-harness`
      is re-run once on Frontend CI run `38298457463` (sha `ecf517b`); attempt 2 is read against
      attempt 1, seed 30000 in both. Attempt 1 measured (ms): resolve-escalation-correctly 85.3,
      identify-degraded-agent 65.0, reconstruct-decision-rationale 67.6, adjust-steering-safely
      5.6, catch-disruption-before-cascade 2.9.
      - AA1: `steps`, `errorRate`, each row's `seed` and `interruptionPrecision` (0.75) are
        identical. Falsified by any difference.
      - AA2: at least one of the five latencies differs from attempt 1 by more than the
        committed `latencyPct` (0.10), relative to attempt 1. Falsified if all five lie within it.
      - AA3: `effectiveness-ratchet` re-runs and reads `failure` on the same R8.10 rejection, and
        `fe-invariants` re-runs and reads `failure`. Falsified by any other verdict.
      - It measures runner-to-runner noise at one sha and one seed. It does not decide (a).
      - **MEASURED, attempt 2 (job `116358160071`, 2026-10-15): all three held.**
        - AA1 held: `steps`, `errorRate`, `seed` and `harnessVersion` are identical in all five
          rows, and `interruptionPrecision` reads 0.75 in both attempts.
        - AA2 held. Two of five latencies moved by more than 0.10: identify-degraded-agent
          65.0 -> 91.3 ms (+40.5%) and adjust-steering-safely 5.6 -> 4.7 ms (-16.1%). The other
          three moved 2.9-4.0%.
        - AA3 held. `effectiveness-ratchet` failed on the identical R8.10 rejection: the same
          counts of `missing-stamp` and `uniform-metrics` lines in attempts 1, 2 and 3.
          `fe-invariants` failed with the identical summary
          (`INVARIANTS=75 ENFORCED=75 ATTESTED=60 EXECUTED=786 SKIPPED=16 REPORTS=4`) and the
          same six `not_executed`.
        - What it shows (measured, two samples per JTBD): at one sha and one seed, runner noise
          exceeds the committed 10% tolerance on two of five JTBDs. A baseline committed from
          attempt 1 would have reported identify-degraded-agent as a regression with no code
          change.
        - The two moves differ in kind: 26.3 ms against 0.9 ms. So finding 88's absolute-floor
          option would absorb the second and not the first. A median of k runs addresses both.
          That reading is inferred from two numbers, not measured. Decision (a) stays the
          operator's.
    - **FINDING 95 (measured; it falsifies the premise recorded for decision (e)).**
      - `mobile-lighthouse` on run `38298457463` (sha `ecf517b`, job `114976396567`) found
        `largest-contentful-paint` 4224 ms on `/login` and 5254 ms on `/`, three runs each,
        against `maxNumericValue` 2500 at `warn`. The job succeeded. First-contentful-paint
        read 3992 and 4655 ms against 2000.
      - So flipping the assertion to `error` is not the cheaper repair finding 86 recorded: on
        this tree it turns `mobile-lighthouse` red.
      - The two instruments do not measure the same page (read from config and spec).
        `lighthouserc.mobile.json` uses `throttlingMethod: simulate` and seeds no session, so
        its `/` is an unauthenticated boot. `mobile-reality.spec.ts` seeds an admin session and
        throttles over CDP.
      - The job's upload step reports no files at `frontend/.lighthouseci`, so these values
        survive only in the job log.
      - The same run's `e2e` measured `mobile-reality` "/" at LCP 2428 ms, CLS 0 and INP 96 ms,
        and passed. That value is from the `fe-invariant-playwright-e2e-report` artifact's
        `mobile-vitals.mission-control.json`. Under `frontend/`, only `pnpm-lock.yaml` and the
        effectiveness harness changed since `5c2f2b3`, so it is a second sample and not a strict
        replicate.
      - **PRE-REGISTERED before the third sample is read:** `e2e` is re-run once on the same
        run and sha. L1: "/" LCP lies in 2200-2700 ms. Whether it is at or under 2500 ms is NOT
        predicted with confidence: two samples, margins 208 and 72 ms. L2: CLS reads 0.
        Falsified by a value outside either band.
      - **MEASURED, attempt 3 (job `116365276313`, 21 passed, 0 failed, 8 skipped): L1 and L2
        held.** "/" read LCP 2300 ms, CLS 0 and INP 88 ms.
        - Three samples: 2292 ms (`5c2f2b3`), then 2428 and 2300 ms (`ecf517b`). All are at or
          under 2500 ms; the worst margin is 72 ms.
        - On the same run's first attempt (job `114976396567`, not re-run), Lighthouse's `warn`
          assertion read 5254 ms on "/". The two instruments disagree by about 2x on a page
          both call "/".
      - Decision (e) stays the operator's. This finding changes the evidence it rests on.
  - **SESSION 12 -- P1 PREDICTIONS, registered before the push (2026-10-24).** P1 is the wave-1
    commit (closure A, C, D and E; findings 96-104). Every line can fail. Read, unless marked.
    - **`ci.yml`.**
      - G5 file partition: `shard files 42/39/31/29 = 141; pytest universe = 141`. It read
        37/37/31/29 = 134 at `ecf517b`; the seven new files add five to shard 1 and two to 2.
      - G5 selection: `shards selected 367/359/373/265 = 1364; unsharded selection = 1364`.
        Measured locally by the same selector, and calibrated: at `ecf517b` it read
        194/291/373/265 = 1123, run 38298457507's exact numbers.
      - Slow selection: `91 test(s) selected` (85 plus Property 98's six), and `success`. The
        six, and the carried slow files this change edits, were never run locally.
      - All four fast shards succeed. Shard 1 finishes inside 15 minutes (4.4 at `ecf517b`),
        and shard 2 inside 30 (12.9; Property 86 alone took 316 s locally at `ci`).
      - `quality-gates` FAILS at step 17. `doc_truth --check` reads 20 claims (17, plus the
        three pins this change lands) and refuses exactly one, `headline-counts`: the README's
        `56/0/0/11/67` against a live `56/0/0/12/68`. Steps 1-16 conclude as at `ecf517b`, and
        steps 18-23 are skipped.
    - **`truth-gates.yml`.**
      - `truth-gates` FAILS at step 5 with `PASS=56 FAIL=1 PARTIAL=0 SKIP=11 TOTAL=68`. The FAIL
        is C56. C76 reads SKIP on `no-scored-run`, never on its import guard. Steps 6-12 are
        skipped, so 16.7 and 22.2 cannot discharge at P1.
      - `falsification-sweep` FAILS: `REGISTERED=68 DECLARED=14 EXCLUDED=54`, 16 operators
        probed, C56's two `indeterminate` behind its red baseline, the other 14 `falsified`.
    - **Elsewhere.** Frontend CI runs, because its path filter reads the whole PR, and reads as
      at `ecf517b`: 12 jobs succeed; `effectiveness-ratchet` and `fe-invariants` fail by design
      (findings 88 and 90). Security, Policy, Terraform, Integration and Mutation succeed.
      `uplift.yml` and `regenerate-truth-docs.yml` do not run, being label-only.
    - **The regeneration** (label `regenerate-truth-docs` on P1's head) succeeds. Its artifact
      differs from P1 in two files only:
      - README line 33 reads `56 PASS / 0 FAIL / 0 PARTIAL / 12 SKIP / 68 TOTAL`;
      - in CURRENT.md, the registry verdict reads 57 PASS of 68 with 11 SKIP; C70 reads 27
        ratchets, 23 unmeasured; C72 reads 14 of 68, 53 undeclared; one row is added, C76
        `SKIP`; and the R10.9 line reads `57 / 0 / 0 / 11 / 68`. No other line moves.
    - **P2**, that artifact committed unedited, turns `truth-gates`, `quality-gates` and the sweep
      green: 16 of 16 operators `falsified` and `doc_truth` 20 of 20. It is the run 16.2, 16.7,
      19.4, 22.2 and 24.1 are read at, and the run whose artifact discharges 24.2 and 26.5.
    - **MEASURED at P1 (`d8aafe6`, 2026-10-24). Every prediction held but two, and one clause.**
      - CI run 40086235858:
        - `shard files 42/39/31/29 = 141; pytest universe = 141`;
        - `shards selected 367/359/373/265 = 1364; unsharded selection = 1364`;
        - `slow selection: 91 test(s) selected`, 91 passed;
        - shard 1 took 9.7 minutes (367 passed), shard 2 12.0 (358 passed, 1 skipped);
        - `quality-gates` failed at step 17 on `headline-counts` alone (19 of 20 claims OK),
          and steps 18-23 were skipped.
      - Truth Gates run 40086235844: step 5 read `PASS=56 FAIL=1 PARTIAL=0 SKIP=11 TOTAL=68`
        with C56 the FAIL and C76 SKIP on `no-scored-run`; steps 6-12 were skipped.
      - The sweep: `REGISTERED=68 DECLARED=14 FALSIFIED=13 PASS_ELIGIBLE=13 EXCLUDED=54`, 16
        operators probed, C56's two `indeterminate`, the other 14 operators falsified.
      - **MISS 1.** The sweep's step 6 ("C72 row projects the counts of the run that produced
        them") failed too. It had not been predicted at step level. Its cause is the same: an
        unavailable sweep makes C72 SKIP.
      - Regenerate run 40086253239 `success`, as predicted, but for one clause: three rows of
        the counts table (`SKIP`, `TOTAL`, `REGISTERED`) also moved, which "no other line
        moves" excluded. Same counts; GATE_SURFACE.md byte-identical.
      - Frontend CI run 40086235866: `effectiveness-ratchet` and `fe-invariants` failed on the
        identical recorded reasons (five `missing-stamp` and `uniform-metrics`; the same six
        `not_executed`). 11 jobs succeeded.
      - **MISS 2. `audit-supply` FAILED, against a predicted `success`: finding 105.**
      - Security, Policy, Terraform, Integration and Mutation succeeded. Every `uplift.yml` job
        skipped.
    - **FINDING 105 (measured; the publication inferred).**
      - `audit-supply`'s `pnpm audit --audit-level=high --prod` refused one high advisory,
        GHSA-mrhx-c7xc-m3w5 (CVE-2023-54404): zod below 4.6.6 can exhaust memory validating
        oversized input. The path is the direct dependency `. > zod@3.25.76`;
        `frontend/package.json` declares `^3.23.8`.
      - It passed at `ecf517b` on 2026-10-15, and P1 changed no frontend file. So the
        advisory's arrival is the change (inferred; its publication date was not read).
      - The patched range is a major version, and 29 files import zod directly
        (`frontend/src/domain`, `src/lib`, `spec`; grep). The repair is a migration with the
        lockfile regenerated on a runner, not a bump.
      - Rejected: an audit exception, a lower `--audit-level`, dropping `--prod`. Each removes
        a refusal.
      - `audit-supply` is not in `required-checks.yaml` (read). The migration is owed, and is
        not started here.
  - **SESSION 12 -- P2 PREDICTIONS, registered before the push.** P2 is P1 plus the regenerated
    README.md and CURRENT.md, committed unedited, and this ledger edit. No code changes.
    - `truth-gates.yml`:
      - `truth-gates` succeeds on all 12 steps. Step 5 reads `PASS=57 FAIL=0 PARTIAL=0 SKIP=11
        TOTAL=68`. `readme_gen --check` reads `56 PASS / 0 FAIL / 0 PARTIAL / 12 SKIP / 68
        TOTAL`; `ledger_gen --check`, 68 rows. The gate surface keeps 689 rows, workflow shape
        455 steps, and required checks 32 jobs.
      - `falsification-sweep` succeeds: verdict `pass`, 16 of 16 operators probed, 14 checks
        falsified, 0 unproven; `REGISTERED=68 DECLARED=14 FALSIFIED=14 PASS_ELIGIBLE=14
        EXCLUDED=54`. Step 6 prints `[PASS] C72`.
    - `ci.yml`: `quality-gates` succeeds. Step 17 reads 20 of 20 claims; steps 18-23 run and
      pass, as at `ecf517b`. The digital twin's fast tests run here for the first time since P1
      changed `policy.py` and `policy.yaml`; none reads either change (grep). The shards
      select exactly what they selected at P1, and all succeed.
    - Frontend CI as at P1: `audit-supply` fails on finding 105, while `effectiveness-ratchet` and
      `fe-invariants` fail by design. The other 11 jobs succeed. The other five workflows succeed,
      as at P1.
    - If all of that holds, P2 discharges 16.2, 19.4, 22.2, 24.1, 24.2 and 26.5. 16.7 keeps its
      second subject.
    - **MEASURED at P2 (`b3a98a8`, 2026-10-24). Every prediction held but one.**
      - Truth Gates run 40095429848: both jobs `success`, every step.
        - Step 5 read `PASS=57 FAIL=0 PARTIAL=0 SKIP=11 TOTAL=68`.
        - readme 56/0/0/12/68; ledger 68 rows; gate surface 689; workflow shape 455 steps;
          required checks 32 jobs.
        - The sweep read `pass`: 16 of 16 operators probed, 14 checks falsified,
          `REGISTERED=68 EXCLUDED=54`, and `[PASS] C72`.
      - CI run 40095429857: `quality-gates` `success`, with 20 of 20 doc claims and 1610 unit
        tests passed. The shards and both partition proofs read as at P1 (141 files, 1364
        selected); the slow selection passed 91.
      - **MISS: attempt 1's `chromatic-color-gates` FAILED (finding 106). Attempt 2 passed on the
        same sha.**
      - Frontend CI run 40095429838 read as at P1: `audit-supply` failed (finding 105), and
        `effectiveness-ratchet` and `fe-invariants` failed; 11 jobs succeeded. The other five
        workflows succeeded.
    - **FINDING 106 (measured flake; mechanism read, interleaving inferred).**
      - Attempt 1 (job 120876557048) failed `npm run verify` with `SyntaxError: Unexpected end of
        JSON input` at `design-system/color/tests/_load.mjs:9`, which `mutation.test.mjs` imports.
      - Attempt 2 (job 120916343168) passed at the same sha. That run used Node 20, and this
        branch has not changed `design-system/color` (`git diff origin/main...HEAD`, empty).
      - Mechanism (read): INV-CLR-010 in `invariants.test.mjs` calls `build()`. `build()` rewrites
        `dist/tokens.json` with `writeFileSync`, truncating it first. Meanwhile `_load.mjs` reads
        that file at import time, in another vitest worker. A read that lands between the two
        sees an empty file.
      - Not repaired; it is ADR-025's owner's call. Options: write each artifact to a temporary
        file and rename it into place, or give INV-CLR-010 its own output directory. The job is a
        `candidates:` entry in `required-checks.yaml`, not a `required:` one.
  - **SESSION 12 -- P3 PREDICTIONS, registered before the push.** Every number below was measured
    or read unless it is marked otherwise. P3 carries:
    - wave 2: agents B1, B2 and B3, with the E5 suite's code half, task 29.6,
      `uplift.controls_run` and task 17.3;
    - agent F's frontend failed-chunk state, FE-INV-025's enforcer and the move to Node 22.23;
    - the committed B-prime record, steering G8, and this ledger edit.
    - `ci.yml`:
      - G5 file partition: `shard files 45/39/31/29 = 144; pytest universe = 144`.
      - G5 selection: `shards selected 771/378/373/265 = 1787; unsharded selection = 1787`. This
        is local collection, calibrated as at P1.
      - `slow selection: 98 test(s) selected` (91, plus Property 97's five and Property 95's two),
        all passing. None of the seven new slow tests was run locally. Their claims:
        - under the harness, arm E's objective EQUALS regret's `run_single_arm` at three seeds:
          exact float equality, both in the full closure;
        - the real arm's 2-step closed loop counts every decision in exactly one bucket;
        - the probe finds at least one pair for each of its three inputs.
      - Shard 1/4 passes 771 inside 20 minutes (9.6 minutes at P2; the new files take 34 s at
        `ci` locally). Shard 2/4 passes 377 and skips 1.
      - `quality-gates` succeeds as at P2.
      - `chromatic-color-gates` prints `node: v22.23.x`, `npm ci` installs, and the suite passes.
        If finding 106's race recurs, it reads the same `SyntaxError`; that is not a Node 22
        failure.
    - `truth-gates.yml` reads as at P2, every count unchanged, and no byte of CURRENT.md or
      README.md moves:
      - step 5 reads `PASS=57 FAIL=0 PARTIAL=0 SKIP=11 TOTAL=68`;
      - 689 surface rows, two renamed and none added;
      - 455 steps;
      - the sweep probes 16 of 16 and falsifies 14.
    - Frontend CI:
      - `build` prints `forbidden eager prefixes: deck-, map-, graph-, viz-, visx-` and passes on
        the same five eager files P2 measured;
      - `quality` passes, `LazyChunkBoundary.test.tsx`'s 12 tests among its tests;
      - `fe-invariants` still FAILS on the same six `not_executed`. FE-INV-025 no longer reads
        `[??] ... no out-of-suite enforcer is declared`, and the summary keeps `ATTESTED=60`;
      - `audit-supply` fails on finding 105, and `effectiveness-ratchet` fails by design.
    - If that holds, P3's harvest moves 17.3 and 29.6 to `[x]` and discharges 22.1's CI subject.
    - **MEASURED at P3 (`af950f3`, 2026-11-01).**
      - Held, all read from the runs:
        - CI run 41265189389: `shard files 45/39/31/29 = 144; pytest universe = 144` and
          `shards selected 771/378/373/265 = 1787; unsharded selection = 1787`, exactly;
        - shard 1/4 passed 771, shard 2/4 passed 377 and skipped 1;
        - the slow selection selected 98;
        - `quality-gates` `success`;
        - `chromatic-color-gates` ran on `node: v22.23.4` and passed 68 tests.
      - Also held: Truth Gates run 41265189444, both jobs `success`, with step 5 at
        `PASS=57 FAIL=0 PARTIAL=0 SKIP=11 TOTAL=68`, readme 56/0/0/12/68, ledger 68 rows,
        689 surface rows, 455 steps and 32 jobs.
      - Frontend CI run 41265189394: `build` printed `forbidden eager prefixes: deck-, map-,
        graph-, viz-, visx-` and passed on 5 eager files. `quality` passed. `audit-supply`
        failed on finding 105 and `effectiveness-ratchet` failed by design, both as
        predicted. (Corrected at P5: this line read "and so did", which said they passed.)
      - **MISS 1:** the slow selection failed 1 of 98 (finding 113).
      - **MISS 2:** `e2e` failed `mobile-reality` "/" on LCP (finding 114). So `fe-invariants`
        was skipped, and its prediction is unread.
      - **MISS 3, my own:** Stryker was cancelled at 03:07:39Z (finding 115).
    - **FINDING 114 (measured; cause unknown).** P3's `e2e` failed `mobile-reality` "/" at LCP
      2588 ms, then 2812 ms on its retry (CLS 0.0012; INP 200 and 136 ms).
      - P3 is not the cause. The same test on `b3a98a8`, which has none of P3's frontend changes,
        passed on its first attempt that morning, then failed at 3100 ms when re-run (job
        124734436451).
      - P3's eager JS grew 0.8 KiB gzip (210.7 to 211.5 KiB).
      - The October samples were 2292, 2428 and 2300 ms. The budget now sits inside the runner's
        variation. Decision (e) stays the operator's, and this is new evidence for it.
    - **FINDING 115 (timing measured, mechanism read; a process error, mine).**
      - Re-running P2's `e2e` job started at 03:07:43Z and cancelled P3's in-progress Stryker job
        at 03:07:39Z.
      - `frontend.yml`'s concurrency group is keyed by PR number, with `cancel-in-progress` on
        `pull_request`, and a re-run joins the group.
      - Rule: never re-run an older run of a PR-keyed workflow while a newer run of it is in
        flight.
  - **SESSION 12 -- P4 PREDICTIONS, registered before the push.** P4 carries wave 3 (agent B4),
    finding 113's repair, the upload lines, and this ledger edit. No frontend file changes.
    - `ci.yml`:
      - `shard files 45/39/31/29 = 144` (no new file);
      - `shards selected 785/378/373/265 = 1801; unsharded selection = 1801`;
      - the slow selection selects 98 and passes all 98;
      - `quality-gates` succeeds;
      - every shard succeeds, and so does the aggregate `uplift-verify`.
    - `truth-gates.yml` as at P3, every count unchanged.
    - Frontend CI as at P3: `e2e` is likely red on finding 114, and is not predicted green.
    - If that holds, P4 discharges 17.3 and 29.6, and 22.1's CI subject.
    - **The labelled runs, registered before either label is applied, at P4's head.**
      - `measure-uplift-controls` (thin closure):
        - the 20 negative legs complete, and the verdict is `pass`: 0 to 2 proven gains, and 0 to
          2 proven losses, recorded beside them;
        - the positive control is `detected`, with E - O between 0.21 and 0.28 (B-prime: 0.246);
        - arms E, E' and O reproduce B-prime's means EXACTLY. That is inferred, about 70%
          confidence: the job installs the numpy release current at run time;
        - with that, the agreement verdict is `agrees`;
        - the Power_Report's minimum detectable effect at 1000 is about 0.02 objective units,
          and the replicate floor stays 1000 (`inv_tw_002_binding`).
      - `measure-uplift-proof` (full closure):
        - the supervisor reads `completed`, inside 90 minutes;
        - `pathway-probe.json` names all three inputs unresponsive (finding 112);
        - `dispatch.json` shows 0 applied of 24000 binding decisions, every one `untranslatable`
          or `guardrail_blocked`;
        - so the consensus arm runs the no-op arm's physics, and the headline reads about -4.4,
          inside [-4.9, -3.9]: B-prime's E 2.459 minus its no-op 6.870. The verdict is
          `baseline_wins`;
        - E' sits within 0.01 of E;
        - C60's report reads `unavailable` (decision 1=a; no Power_Report is committed at P4);
        - `reproduction.json`: E and E' either reproduce exactly or say they do not (finding 111).
          Not predicted either way.
      - Task 25's pre-commitment governs a negative headline: it is reported as negative. Its
        cause is stated beside it (finding 112), and it is never relabelled.
    - **MEASURED at P4 (`209c6dc`, 2026-11-01). CI held in full; both labelled runs missed.**
      - Held, read from the runs:
        - CI run 41268715083: `shard files 45/39/31/29 = 144; pytest universe = 144` and
          `shards selected 785/378/373/265 = 1801; unsharded selection = 1801`, exactly. The
          shards passed 785, 377 (1 skipped), 371 (2 xpassed) and 265. The slow selection
          selected 98 and passed 98 in 482.6 s. `quality-gates` and the aggregate
          `uplift-verify` `success`.
        - Truth Gates run 41268714944, both jobs `success`: step 5 reads
          `PASS=57 FAIL=0 PARTIAL=0 SKIP=11 TOTAL=68`, readme 56/0/0/12/68, ledger 68 rows,
          689 surface rows, 455 steps, 32 of 32 jobs. The sweep falsified 14 of 14 declared
          (EXCLUDED=54).
        - Frontend CI run 41268714970: `e2e` failed on finding 114 again (mission-control LCP
          2724 ms, then 2748; 1 failed, 20 passed). `audit-supply` (finding 105) and
          `effectiveness-ratchet` failed, as at P3.
      - **MISS 1:** Stryker timed out at 60.3 minutes (finding 118).
      - Controls run 41268743674, all 22 jobs `success` (legs 7.9 to 23.6 minutes):
        - negative verdict `pass`: 0 of 20 repetitions report a proven gain, and 1 a proven
          loss (repetition 12, [-0.0528, -0.0007]). Held.
        - positive control `detected`, E - O [0.1875, 0.2200] (point 0.2041). Detection held.
          **MISS 2:** the point fell below the predicted 0.21 to 0.28.
        - arms E, E' and O reproduced B-prime's means EXACTLY at seeds 0..199. Held.
        - **MISS 3:** agreement `harness_mis_measuring`, not `agrees` (finding 117).
        - Power_Report: minimum detectable effect 0.0235 at 1000 replicates per arm, alpha 0.05,
          detection probability 0.8, observed paired variance 0.0704, `inv_tw_002_binding`
          true, harness revision `0dd399e2...`. Held.
      - E5 run 41268752414 (job 124736957877, `failure`):
        - **MISS 4:** the supervisor read `exceeded_wall_clock` at 13500.1 s and killed the
          process group (finding 116). No `result.json` or `dispatch.json` exists, so the
          headline, E' and dispatch predictions are UNREAD, not missed.
        - Held: `pathway-probe.json` names all three inputs unresponsive (0 of 3 pairs changed
          for each; 3 of 3 full requests `untranslatable`).
        - Held: C60 reads `unavailable` (exit 2), but for another reason than predicted: no
          artifact, not a missing Power_Report.
        - Reported, not predicted: arms E and E' reproduced B-prime EXACTLY at seeds 0..199.
      - Harvest: 16.7 (both subjects reported), 17.3 and 29.6 move to `[x]`. 22.1 keeps `[~]`:
        its CI subject reported green and its labelled subject did not.
    - **FINDING 116 (measured from the E5 job's log; mechanism read). E5 spent its bound on
      DNS: the consensus arm calls Ollama on every consult.**
      - The log (556 MB, 4,411,556 lines) times each phase. The probe ended at 03:47:46Z and
        B-prime's reproduction of E and E' (400 twin runs) at 03:52:39Z. The consensus arm then
        made 6805 of its 24000 decisions before the kill at 07:32:31Z.
      - Each decision's Disruption Shield proposal calls its `DeepSeekReasoner` at
        `http://ollama:11434` (`agents/disruption_shield/config.py:42`, built at
        `inference/pipeline.py:113`). No Ollama runs on the runner, so the lookup of `ollama`
        fails and the reasoner takes its rule-based fallback (`models/reasoning.py:65-70`).
      - Until 04:00Z that failure took 0.033 s and the arm made about 695 decisions a minute.
        From 04:01Z every lookup took 10.04 s: six decisions a minute. Charging each log gap to
        the event that ends it puts 12514 s of the 12597 s from 04:00 to 07:30 on
        `ollama_unavailable` (99.3%). Why the resolver slowed is not known.
      - So logging was not the term, though a read-only agent inferred it was before the log
        was read, and neither was the HITL wait: the log holds no `hitl_timeout` line.
      - `uplift/consensus_arm.py:910` says the assembly guarantees that no Ollama socket opens.
        That holds for the orchestrator's debate client only. Cost-probe run 36860581054's
        0.047 s per consult included this 0.033 s lookup (inferred).
      - Read in the same log: every in-process agent's state machine is in `ERROR` after an
        idle `state_timeout` at 03:52:39Z, so 176603 transitions are refused as invalid; and
        Demand Prophet and Pricing Oracle refuse every request on their preconditions
        (`PRE-DP-001`: SKU count 0; `PRE-PO-004`), finding 112's mechanism.
      - Repair at P5, digest-free: the E5 job sets `DS_OLLAMA_BASE_URL` to a refused local port,
        which fails the same call at once and takes the same fallback. No decision changes, and
        `POWER_SOURCE_SET` does not move. The code repair, an offline reasoner in the arm's
        assembly as the debate client has, moves the digest and voids the controls'
        Power_Report. It is owed after the claim is published.
    - **FINDING 117 (measured; its cause inferred). The agreement rule fired, so R6.4 reports
      the harness as mis-measuring.**
      - The harness's E - O on seeds 140000..140999 is [0.1875, 0.2200] (point 0.2041), and
        B-prime's on seeds 0..199 is [0.2144, 0.2760] (point 0.2463). Their difference,
        [-0.0770, -0.0073] (point -0.0422), excludes 0. Under R6.4 the harness, never arm O,
        is reported as mis-measuring, and this ledger reports it so.
      - What would make the instrument the cause: the positive leg drives ONE arm O through
        `UpliftHarness.run_arm_on_seeds`, while B-prime priced a fresh arm O per seed through
        `run_single_arm`. Property 97 clause (a) pins arm E across those two paths; no test
        pinned arm O. The exact reproduction does not settle it: it prices arm O on B-prime's
        path, not the harness's.
      - What would make it chance: under the rule's own normal approximation the gap is about
        2.4 standard errors, two-sided p about 0.02. If the two paths agree per seed, the rule
        compares two samples of one population and fires at its nominal 5%.
      - The discriminating measurement, authored at P5: Property 97 clause (f) prices arm O
        both ways at the positive range's first three seeds and asserts `==`. If it passes, the
        gap belongs to the seed sets and the verdict stands, with that reading beside it. If it
        fails, the harness mis-measures arm O, and the failure names the costs.
      - **CONFLICT V, the operator's.** Once per-seed identity holds, the rule can detect no
        instrument bias, yet reports `harness_mis_measuring` 5% of the time. Comparing on
        shared seeds, or reading a firing against the identity test, is a design decision this
        ledger does not make.
      - **MEASURED at P5: clause (f) PASSED** (CI run 41289022422's slow selection). The
        harness prices arm O exactly as B-prime's path does at the positive range's first
        three seeds, as clause (a) shows for arm E, so the gap is the seed sets', about 2.4
        standard errors. The verdict stands as recorded, with that reading beside it.
    - **FINDING 118 (measured; cause inferred). Stryker's run time more than tripled at P3.**
      - The same 23 files and 1846 mutants. P2 (`b3a98a8`) finished in 20.5 minutes; P3 was
        cancelled at 36.6 minutes (finding 115); P4 timed out at 60.3 (`timeout-minutes: 60`).
      - The dry run doubled: 698 tests in 97 s (net 11.9 s) at P2, 710 tests in 180 s (net
        23.1 s) at P4. The 12 new tests are `LazyChunkBoundary.test.tsx` (agent F, P3), which
        take 260 ms in the plain vitest run.
      - Inferred: `LazyChunkBoundary` renders `UniversalStateView`, so under `perTest` coverage
        `src/lib/universal-state.ts`'s mutants now run those tests too. Runner variance may add
        to it: P4's whole vitest run took 224 s against P2's 106 s while its summed phase times
        fell.
      - Not repaired. The next measurement is one Stryker run on `universal-state.ts` alone.
        Raising the timeout is not a repair, and narrowing the tests a mutant runs is forbidden.
    - **FINDING 119 (read). Small defects session-12 agents reported, recorded once here, none
      repaired:**
      - F-E-2: `blocking-steps.yaml`'s twin-regret and cost-probe entries use a `steps:` key the
        gate never reads, so each declares zero steps.
      - F-A3-1: the "contract.py imports scipy" rationale is stale in `uplift/interval.py`, in
        design.md E3.1 note 2, and in tasks 15.2 and 15.3.
      - F-A3-2: a comment in `uplift/contract.py` cites "(Property 13)"; it means
        decision-integrity-uplift-proof Property 11.
      - `gate-mutations.yaml:360` says "22 of 26" ratchets; agent A3 read it as stale, and it
        is not re-counted here.
      - F-A2a-8: the docstring of `test_property_inventory_consistency.py` still lists the
        headline file's 200 budget.
      - F-B4-1: `UnavailableConsensusArm` keeps its reason private, so the probe's refusal
        record names the stand-in but not the assembly error.
      - F-B4-5: CI's ruff step covers only `packages/synapse_common/`, `agents/` and
        `orchestrator/`, so `uplift/` and `tests/` are not linted in CI.
      - F-F-1 and F-F-2: the comments at `frontend.yml:219-220` ("listed, not forbidden") and
        `vite.config.ts:46-49` (deck, map and graph only) predate finding 92's guard.
      - F-B3-2: the thin install does not pin numpy; the exact reproduction is what would catch
        a change.
      - F-Q1-1: uplift.yml's E5 comment divides all of `measure_seconds`, tuning included, by
        1200 replicate-arms.
      - F-Q1-3: after a supervisor timeout `uplift_truth` advises re-running and never reads
        `supervisor-status.json`.
      - F-Q1-4: the kill discards every finished replicate, the dispatch tally included.
  - **SESSION 12 -- P5 PREDICTIONS, registered before the push.** P5 commits the controls'
    Power_Report unedited at `docs/state/uplift-power-report.json` (sha256 `79f6ec06...`), the E5
    job's `DS_OLLAMA_BASE_URL` (finding 116), Property 97 clause (f) (finding 117) and this
    ledger edit. No `POWER_SOURCE_SET` file changes: measured, the tree's digest is
    `0dd399e2...`, the report's harness revision.
    - `ci.yml` as at P4, except the slow selection: 99 selected and 99 passed. That clause (f)
      passes is inferred, at about 75%.
    - `truth-gates.yml` as at P4, every count unchanged.
    - Frontend CI as at P4, with no frontend change: `e2e`, `audit-supply` and
      `effectiveness-ratchet` red, and Stryker times out again.
    - `measure-uplift-proof`, the only label, applied at P5's head; the controls are not re-run,
      because the Power_Report still describes the revision:
      - the supervisor reads `completed` inside 90 minutes;
      - the probe reads as at P4, and arms E and E' reproduce exactly;
      - `dispatch.json` shows 0 applied of 24000, each `untranslatable` or `guardrail_blocked`;
      - the headline reads about -4.4, inside [-4.9, -3.9], verdict `baseline_wins`;
      - E' sits within 0.01 of E;
      - C60 reads `unavailable` (exit 2) under decision 1=a; its stated reason is not predicted.
    - If E5 completes, P6 discharges 22.1 and states task 25's claim. If it does not, both wait.
    - **MEASURED at P5 (`732ecd9`, 2026-11-01). Every E5 prediction held; the frontend missed
      twice.**
      - Held, read from the runs:
        - CI run 41289022422: `shard files 45/39/31/29 = 144; pytest universe = 144` and
          `shards selected 785/378/373/265 = 1801; unsharded selection = 1801`, exactly. The
          slow selection selected 99 and passed 99, clause (f) among them. The aggregate
          `uplift-verify` and `quality-gates` `success`.
        - Truth Gates run 41289022401: every count as at P4 (57/0/0/11/68; readme 56/0/0/12/68;
          68 ledger rows; 689 surface rows; 455 steps; 32 of 32 jobs). The sweep falsified 14
          of 14 declared.
        - E5 run 41289052859: the supervisor read `completed` after 3646.5 s, inside 90
          minutes. The probe read as at P4, and E and E' reproduced exactly. `dispatch.json`
          shows 0 applied of 24000, all `untranslatable`. The headline, -4.4026, sits inside
          [-4.9, -3.9], verdict `baseline_wins`. E' - E is -0.0008. C60 reads `unavailable`,
          exit 2, its reason fidelity (no `kl_divergence`). Finding 116's repair held: the same
          command that ran past 13500 s at P4 finished in 3646 s.
        - Frontend CI run 41289022398: `audit-supply` (finding 105) and `effectiveness-ratchet`
          red, as predicted. Mutation, Policy, Integration, Security and Terraform `success`.
      - **MISS 1, in the safe direction:** `e2e` passed (21 passed, 8 skipped); finding 114's
        LCP read inside its budget this time.
      - **MISS 2:** Stryker failed in its dry run, not on time (finding 120).
      - Read for the first time this session, because `e2e` passed: `fe-invariants` FAILED on
        the same six `not_executed` (FE-INV-010, 011, 022, 029, 056 and 063; finding 90), with
        `ATTESTED=60`. FE-INV-025 now reads `[--] declared enforced by frontend.yml::build`.
      - Harvest: 22.1 and 25 move to `[x]`.
    - **FINDING 120 (measured; cause inferred). A frontend property fails on the key
      `__proto__`.**
      - Stryker's dry run (job 124796687310) runs the whole vitest suite under a fresh
        fast-check seed. It failed `src/transport/__tests__/schema-boundary.property.test.ts:164`,
        "Property 4: fail-closed and forward-compatible parses a valid payload with arbitrary
        disjoint extra keys and preserves known fields", after 64 runs at seed 931787931. The
        counterexample adds the extra key `__proto__` (`{["__proto__"]:false}`). The plain
        vitest run passed under its own seeds, so the failure depends on the seed, not on P5,
        which changed no frontend file.
      - Inferred: object spread, or the schema's strip step, treats `__proto__` as the
        prototype rather than as an own key. Whether the generator should exclude that key or
        the parser must handle it is the frontend owner's decision. A parser that lets a payload
        key set a prototype is the security-relevant reading.
      - It pre-empts finding 118: with the dry run red, P5 measured no Stryker time.

  - [x] 29.1 Deferral is a terminal state the census reports
    - discharge: ci.yml::uplift-verify fast shard 3/4 (tests/verify a-o)
    - **DISCHARGED: run 36860316695 (SYNAPSE CI, sha ec0eb91, 2026-10-01), fast shard 3/4 and the aggregate `uplift-verify` `success`** --
      the condition recorded at the previous read. Both files are unchanged since 1ebb93e
      (`git diff` empty); not re-read per test id.
    - previously: run 36827018572 (sha 1ebb93e) -- shard 3/4 `success`, 363 passed;
      `test_census_deferral_property.py` 16 PASSED (read per test id); kept `[~]` only because
      that run's aggregate was red (runner-side cancellations).
    - Files: `scripts/audit/spec_ledger_census.py`, `tests/verify/test_census_deferral_property.py`
    - A leaf carrying a `- deferred: <reason>` sub-bullet is terminal and reasoned, is never
      offered, and completion is reported only when nothing authorable, gated or pending remains
      (Property 87).
    - **FINDING 76 (session-11 review, read not measured unless stated).** The census's key
      matcher strips backticks, so prose lines that START with a backticked `discharge:` (the
      27.5 and 28.5 bodies in this file) are read as keys; that is harmless today only because
      the real bullet comes first. `deferred:` requires a real `- ` sub-bullet for that reason.
    - Demo: `--next 40` offers none of the 25 deferred leaves, reports `deferred: 25`, and prints
      `complete: no` until the last in-scope leaf discharges.
    - _Requirements: 4.x (census hygiene)_

  - [x] 29.2 Flag repository data, not a dependency's bundled data
    - discharge: ci.yml::uplift-verify slow selection
    - **DISCHARGED: run 36827018572 (sha 1ebb93e), job `Uplift slow selection - twin, consensus,
      CLI` `success`, `69 passed` with 0 failed** -- including
      `test_reproduction_path_is_zero_cost_network_free_and_synthetic_only`, the one test finding
      57 kept red at da46ec5 (run 35171859419: `1 failed, 65 passed`). Property 88 passed in fast
      shard 2/4 of the same run (21 tests of the two touched files, 0 failed). Read per test id.
    - Files: `tests/uplift/test_preserved_baseline_regression.py`,
      `tests/uplift/test_zero_cost_guard_precision_property.py` (new)
    - Finding 57, adopted under decision 3=e: the zero-cost guard flags a CSV read from
      repository data, not a dependency's bundled data, and a CSV outside installed-distribution
      roots is still flagged (Property 88). Stricter, not weaker: `... and under_data` would let a
      purchased CSV outside `data/` pass.
    - **FINDING 77 (session-11 review, read not measured).** For file reads the zero-cost guard
      (`_ZeroCostGuard`) rebinds only `builtins.open`; `Path.open`/`read_text`/`read_bytes` call
      `io.open` and C-level readers bypass it, so `data_file_reads == []` proves no
      `builtins.open` read of project data, not no read. Pre-existing and core-purpose-uplift's;
      recorded, not repaired -- extending it to `io.open` is the owner's decision, and it widens
      what the required slow step judges.
    - Demo: the slow step reports 0 failed and the aggregate `uplift-verify` (a required check) is
      green; a CSV outside installed-distribution roots is still flagged.
    - _Requirements: none in this spec -- adopted debt (decision 3=e); the guarded file's own
      subject is `core-purpose-uplift` R3.6/R3.7_

  - [x] 29.3 Remove finding 60's double-count before any run is judged on the objective (finding 65)
    - discharge: uplift.yml::twin-regret, cell off_off (task 14's P1) plus fast shard 2/4 (Property 64)
    - **DISCHARGED: Uplift Proof run 36860454801 (sha ec0eb91, 2026-10-01), cell off_off: P1 holds to every committed digit; run 36860316695 (SYNAPSE CI, sha ec0eb91, 2026-10-01)
      fast shard 2/4: Property 64 14/14 PASSED.** Read per artifact field and per test id.
    - Files: `digital_twin/simulation/policy.yaml` (`weights.stockout_rate` 8.0 -> 0.0, with its
      reason), `docs/adr/ADR-055-twin-decision-relevance.md` (D2.3 and the amendment log), any pin
      or ratchet entry for that weight, `tests/uplift/test_service_term_identity_property.py`
      (Property 64 clause 3: a precondition correction).
    - **FINDING 65 (session-11 review, read not measured unless stated).** With `stockout_rate`
      and `unmet_service` both weighted 8.0 over one quantity (Property 64), one service point
      cost 0.16 objective units, so the 0.40 margin meant 2.5 service points -- below D2.5's own
      3.3-point lower bracket; single counting restores 5.0 (derived).
    - Demo: in B-prime's `off_off` cell, `mean_reference_cost` and `mean_hindsight_cost` equal
      run `35125443185`'s to every digit (both arms at zero unmet), and every other arm's mean
      cost is lower by exactly 8 x its mean `stockout_rate`.
    - _Requirements: 5.2, 5.33_

  - [x] 29.4 The headline is the committed objective: metric contract v2
    - discharge: ci.yml::uplift-verify fast shards 1/4 and 2/4 (the carried contract,
      classification and harness properties)
    - **DISCHARGED: run 40086235858 (SYNAPSE CI, sha d8aafe6, 2026-10-24),
      fast shards 1/4 and 2/4 `success`; the aggregate `uplift-verify` `success`.**
      Read per test id, 0 failed:
      shard 1 367 passed; shard 2 358 passed and 1 skipped, the pre-existing
      `test_a_raised_floor_is_backed_by_a_committed_powered_proof`, which skips while
      the floor is 0.0. The slow selection's 91 passed include the two carried
      slow-marked files never run locally (1 each).
    - previously: last-checked run 38298457507 (sha ecf517b) -- pre-change.
    - **AUTHORED, SESSION 12.**
      - Metric_Contract v2:
        - `version: 2`;
        - `primary_kpis: {objective: lower}`;
        - `mde: {objective: materiality_margin}`, resolved from
          `policy.py::materiality_margin`;
        - the strict four-valued rule.
      - `KpiVector` gains `avg_on_hand_units` and `objective`. The objective is
        priced by `RegretObjective.cost` from the five engine reads
        `regret._measure` uses. An unpriceable replicate is refused, never clamped.
      - Persistence is schema 2.
    - Measured locally, one process at a time, `-m "not slow"`, after the last
      `harness.py` change (2026-10-19):
      - `dev`: 443 passed and 1 skipped across 47 files: 45 of the 48 uplift test
        files this session touches, `test_uplift_truth_gate_property.py`, and the
        property-inventory consistency file. The CLI integration file alone took 601 s.
      - `ci`: the four files the finding-96 and finding-97 repairs reach, 23 passed
        in 215 s;
      - `ci`, on 2026-10-18 and before that change: Properties 84 to 86 with the data
        gate, 140 passed. All four files were re-read at `dev` after it (counted above).
      - NOT run locally, so read by CI alone: `test_reproduction_stability_property.py`
        (852 s in shard 2 on 2026-10-01) and the two slow-marked files,
        `test_seed_reproducibility_property.py` and
        `test_uplift_harness_cross_process_determinism_property.py`.
    - **FINDING 100 (read; NOT repaired; the owner's decision).**
      - `NOISE_TOLERANCE_PP = 1.0` was a percentage-point reproduction tolerance.
        The headline is now in objective units, where 1.0 is 2.5 margins.
      - Its consumers compare deterministic replays (delta 0) or print its label, so
        no test reads it as a bound that can bind.
      - `ratchets.json::uplift-noise-tolerance` still says `percentage-points`.
      - Restating it in objective units, with its own derivation, is owed before any
        reproduction claim cites it. The value is unchanged.
      - `uplift_floor.py` still describes `UPLIFT_FLOOR` in percentage points. At
        0.0 the unit cannot change a comparison, so only its text is stale.
    - **CONFLICT T (surfaced, not resolved; owners: core-purpose-uplift and
      decision-integrity-uplift-proof).**
      - By decision 2=a, v2 makes these texts false:
        - core-purpose-uplift: design line 17 ("> 0.0 pp on fill_rate"), C6, R2.1's
          `_run_is_incomplete` parenthetical, and Properties 6, 8, 11, 12 and 19;
        - decision-integrity-uplift-proof: Properties 11, 19 and 23.
      - The carried tests assert the v2 analogues, with their tag lines unchanged.
    - Not changed (pre-existing, another owner's):
      - `test_reproduction_stability_property.py` and
        `test_reproduction_command_integration.py` drive the real consensus arm
        unmarked (852 s and 326 s in shard 2 on 2026-10-01).
      - The stability file hardcodes `max_examples=4`, and the disclosures file
        `120`.
      - The two cadence tests drive the twin unmarked.
    - Files: `uplift/metric_contract.yaml`, `uplift/contract.py`, `uplift/harness.py`
    - Decision 2=a (finding 64): the objective is the sole primary KPI, its MDE is the committed
      materiality margin read from `policy.yaml`, and the interval rule is four-valued -- entirely
      above the margin = win; entirely above 0 but not entirely above the margin = sub-margin
      gain; containing 0 = inconclusive; entirely below 0 = baseline wins.
    - **FINDING 64 (session-11 review, read not measured unless stated).** `_headline_uplift`
      reads the contract's FIRST primary KPI, and the only one is `fill_rate`, which rises with
      stock; an arm that holds more stock beats the lean tuned control on `fill_rate` while
      losing on the committed objective (inferred from the metric, not measured).
    - Demo: Property 94 green in CI.
    - _Requirements: 5.2, 7.19_

  - [x] 29.5 Property 94: a higher fill rate bought with a worse objective never reports a win
    - discharge: ci.yml::uplift-verify fast shard 1/4
    - **DISCHARGED: run 40086235858 (SYNAPSE CI, sha d8aafe6, 2026-10-24),
      fast shard 1/4 `success`; the aggregate `uplift-verify` `success`.**
      Read per test id, 0 failed:
      `test_objective_headline_property.py` 8 PASSED.
    - previously: last-checked run 38298457507 (sha ecf517b) -- pre-change.
    - **AUTHORED, SESSION 12:** `tests/uplift/test_objective_headline_property.py`.
    - `# Feature: decision-quality-proof, Property 94: A higher fill rate bought with a worse objective never reports a win`
    - File: `tests/uplift/test_objective_headline_property.py` (new)
    - Budget inherited from the root `conftest.py` profile; no `max_examples` literal.
    - Demo: generated overstocking arms never classify as win; the four verdicts are exhaustive
      and mutually exclusive.
    - _Requirements: 7.19_

  - [x] 29.6 Forward what the world rewards, apply recommendations, count dispatch, probe the pathway
    - discharge: ci.yml::uplift-verify fast shard 1/4 (Property 95's fast clauses and the two
      consensus-arm unit files) and the slow selection (Property 95's two slow tests)
    - **DISCHARGED: run 41268715083 (SYNAPSE CI, sha 209c6dc, 2026-11-01), fast shard 1/4
      `success` and the slow selection `98 passed`; the aggregate `uplift-verify` `success`.**
      Read per test id, 0 failed: `test_information_pathway_probe.py` 204 PASSED, both slow
      clauses among them, the closed-loop one that failed at P3 included;
      `test_consensus_arm.py` 14 and `test_consensus_arm_assembly_unit.py` 3 PASSED.
    - previously: last-checked run 41265189389 (sha af950f3) -- the slow selection failed 1
      of 98 (finding 113, repaired at P4).
    - **AUTHORED, SESSION 12 (wave 2, agent B2).**
      - The consensus request carries on-order stock, inventory position, demand to date,
        supplier lead-time history, `sku_supplier` and the start weekday. Every mapping is
        sorted (I-13).
      - Each decision lands in exactly one bucket, by the precedence blocked >
        untranslatable > withheld > dispatched.
      - A recommendation withheld for confidence alone is applied (Q2=a). One withheld by a
        guardrail BLOCK, a twin veto or an unreadable record is not: I-6 outranks Q2=a.
      - `ConsensusArm` is `RunScoped`, and each run's tally reaches its `ScenarioRun`.
        `uplift/dispatch.py` summarises the tallies. Over zero decisions its rate is
        `None` with a reason, never 0.
      - The `send_a2a_request` import at `orchestrator/consensus/protocol.py:44` is now an
        explicit re-export. That is a declaration repair: it cleared mypy's three
        `attr-defined` errors in `consensus_arm.py` and the ignore they made unused.
      - Property 95, `tests/uplift/test_information_pathway_probe.py`: 197 fast tests
        (passed locally) and 2 slow (CI only).
    - **FINDING 107 (read; resolved toward I-6).**
      - `withheld_by=guardrail_violation` (protocol.py:962-964) marks four withholds alike:
        a privacy BLOCK, a rider-shift REJECT, the service-level ESCALATE and the
        confidence floor.
      - `validate_decision` stops at its first failing rule. So a service-level failure
        behind a confidence failure never reaches the record.
      - The arm re-runs the real engine at floor 0.0 on a deep copy to separate them.
        Whatever it cannot separate counts `guardrail_blocked` and applies nothing.
    - **FINDING 108 (read; consequence inferred).**
      - No agent reads any newly forwarded key. The Inventory Sentinel passes only
        `sku_ids` and `store_id` to its pipeline (handler.py:63-65).
      - That pipeline defaults every SKU to mean 10, std 3 and on hand 0
        (pipeline.py:131-133).
      - So the probe is expected to report all three inputs unresponsive. By R7.21 that is
        a finding reported beside E5's number, and it never relabels that number.
    - **FINDING 109 (read).** The slow probe writes its per-input counts under `tmp_path`,
      and no job uploads that, so R7.21's "report how often" cannot be read from CI. Wave
      3 moves the probe into the E5 job, beside `dispatch.json`.
    - **FINDING 112 (read; consequence inferred). Every agent reads its request one level too
      shallow.**
      - The protocol sends `params={"decision_context": request}` (protocol.py:1040), and every
        handler passes `params` straight to `proposal` (`agents/*/a2a/handler.py`, e.g. the
        Inventory Sentinel's :43).
      - `proposal` reads its keys at the top level. The Sentinel reads `ctx.get("sku_ids",
        ["SKU001"])` (:63), so it always decides for `SKU001` at `STORE_BLR_001`. Demand
        Prophet and Freshness Guardian read `[]`. No agent reads any key of the request.
      - The tests miss it: they send flat params (`tests/integration/test_agent_pipeline.py:69`).
      - Consequence (inferred): no consensus decision depends on the world. Finding 108 follows
        from this, and in E5 no binding reorder names a stocked SKU.
      - Repair, outside decision 3=a and so the operator's call: one line per handler,
        `params.get("decision_context", params)`, or the protocol sending the request unwrapped.
        Fixing only the harness's transport would measure a system that does not exist.
    - **FINDING 113 (measured; repaired at P4).**
      - P3's slow selection (job 124726430786) failed
        `test_a_real_closed_loop_run_counts_every_decision_it_made_in_exactly_one_bucket` with
        `ValueError: SKU 'SKU001' has no supplier in world.structure_3.sku_supplier`.
      - Wave 2 made the Sentinel's `actions` translate into reorders (they used to be
        stringified into disruption names). With structure 3 on, the twin refuses an order for a
        SKU it does not stock.
      - Repair: `classify_dispatch` makes a reorder for a SKU outside the observed inventory
        `untranslatable`. It applies nothing and is counted, as a lever outside the suite's set
        is. This is stricter for the canonical world too, where the order would have added stock
        no demand reaches.
      - Two fast tests: one asserts the bucket that the old rule reads `dispatched`; the other
        keeps a blocked decision blocked.
    - Files: `uplift/consensus_arm.py`, `uplift/harness.py`,
      `tests/uplift/test_information_pathway_probe.py` (new; `@pytest.mark.slow`, Property 95)
    - Decisions 3=a and Q2=a (finding 68): the obligations are R7.20 and R7.21 as written, and
      agent internals are untouched. `tests/uplift` is collected by `ci.yml::uplift-verify`'s
      slow step.
    - **FINDING 68 (session-11 review, read not measured unless stated).**
      `observation_to_decision_request` (`uplift/consensus_arm.py:176`) is a snapshot -- no
      demand history, on-order or supplier history -- and the translator applies
      `selected_action` even when the protocol withheld dispatch.
    - Demo: the probe artifact reports non-empty pair counts per input and a
      dispatch/withheld/blocked/untranslatable count per run; a rate computed over zero pairs
      fails.
    - _Requirements: 7.20, 7.21_

  - [x] 29.7 An abstaining baseline admits a probe the runner's own FAIL then judges (R1.5a)
    - discharge: truth-gates.yml::falsification-sweep
    - **DISCHARGED: run 38287788451 (SYNAPSE Truth Gates, sha ba02a1b, 2026-10-12), job
      `Falsification Sweep (declared gate mutations)` `success`** -- verdict `pass`, 16 of 16
      operators probed, all 14 checks falsified, 0 unproven; C60, C70, C71 and C72 read
      `baseline_exit_code` 2 and falsified on the runner's `[FAIL]` line (report artifact
      `fault-injection-report`, read per probe). The step printed the predicted line verbatim.
    - **One pre-registered prediction MISSED: "no falsified probe carries mutated exit 2".**
      C69's probe (`remove-the-record-the-scanner-was-written-against`) has baseline exit 0 and
      mutated exit 2, so it is counted falsified on an abstention -- finding 85, now measured.
    - previously: last-checked run 36976628961 (SYNAPSE Truth Gates, sha 5eef6ee, 2026-10-02) --
      pre-change: 16/16 operators probed, 12 falsified, 4 indeterminate (C60, C70, C71, C72)
    - Files: `scripts/audit/gate_fault_injection.py`,
      `tests/verify/test_declared_falsification_property.py`, `requirements.md` R1 criterion 5a,
      `design.md` Property 38, and notes in `infrastructure/quality/gate-mutations.yaml`,
      `infrastructure/quality/required-checks.yaml` and `.github/workflows/truth-gates.yml`
    - Prediction (pre-registered):
      - verdict `pass`, exit 0;
      - 16 of 16 operators probed, over 14 checks, all falsified;
      - `baseline_exit_code` 2 for C60, C70, C71 and C72, and 0 for the other twelve probes;
      - the step prints `[PASS] C72 Gate fault injection: 16 of 16 declared operator(s) probed, 14 check(s) falsified by every declared mutation, 0 operator(s) unproven`;
      - no falsified probe carries mutated exit 2 (finding 85);
      - most likely miss: C71, if it abstains on both copies (then `indeterminate`);
      - `CURRENT.md` unchanged;
      - its unit suite, `test_declared_falsification_property.py` (69 non-slow tests collected
        locally, all passing at `ci` for its two properties), passes in `ci.yml::uplift-verify`
        fast shard 3/4.
    - **FINDING 85 (read).**
      - When the baseline PASSed, a mutated run that abstains (exit 2) or crashes (exit 1 with no
        status line) but names every declared subject still counts as `falsified`.
      - R1.5a's SKIP-baseline branch now credits only the runner's FAIL or PARTIAL line; the
        PASS-baseline branch does not yet.
      - Before P1, SKIP and FAIL both exited 1, so the sweep could not see this shape. P1's report
        is the first that can, and it is predicted to show none.
      - Whether an abstention or a crash under mutation counts as detection is open, and it is the
        owner's call.
      - **MEASURED on run 38287788451 (sha ba02a1b).** C69's operator deletes
        `.kiro/specs/core-purpose-uplift/tasks.md`; `task_claim_truth` then reports its
        `must_resolve` record `unresolved-record` (exit 2, `unavailable` -> SKIP, read in
        `task_claim_truth.py`), the runner exits 2 naming both subjects, and the PASS-baseline
        branch counts it falsified. So one of the sweep's 14 falsified checks rests on an
        abstention, not a FAIL. The repair belongs to the declaration, not the classifier: an
        operator that re-ticks core-purpose-uplift task 9 while `published_checkpoints.json`
        holds only `__placeholder__` would make C69 FAIL, which is the R3.6 failure mode the
        check exists for. Not changed here: it alters a required job's declaration, and
        tightening the branch instead would turn that job red until the operator changes.
    - Demo: the required `falsification-sweep` job exits 0 with 16 of 16 falsified. A SKIP on both
      copies, or an exit 1 without the runner's `[FAIL]`/`[PARTIAL]` line, still reads
      `indeterminate`.
    - _Requirements: 1.5a_

  - [x] 29.8 A harvest names the run it read (finding 87)
    - discharge: ci.yml::uplift-verify fast shard 3/4 (tests/verify a-o) and fast shard 4/4
    - **DISCHARGED: run 38287788434 (SYNAPSE CI, sha ba02a1b, 2026-10-12), fast shard 3/4
      (`371 passed`) and 4/4 (`265 passed`) `success`, aggregate `success`** -- read per test id:
      `test_census_harvest_property.py` 11 PASSED and `test_census_deferral_property.py` 16
      (13 matched by id, 3 parametrised with spaces in the id; 0 failed in the shard) in 3/4,
      and `test_spec_ledger_census.py` 22 PASSED in 4/4. `--files --check` at ba02a1b: pending
      2, unharvested 0, exit 0.
    - previously: last-checked run 36976629141 (SYNAPSE CI, sha 5eef6ee, 2026-10-02) --
      pre-change: fast shards 3/4 and 4/4 success
    - Files: `scripts/audit/spec_ledger_census.py`, `tests/verify/test_census_harvest_property.py`,
      `tests/verify/test_census_deferral_property.py`, `tests/verify/test_spec_ledger_census.py`
    - Prediction (pre-registered): both shards succeed. Collected locally (`-m "not slow"`), and
      each file passes in full in the shard that collects it: `test_census_harvest_property.py`
      11 (was 5) and `test_census_deferral_property.py` 16 in shard 3/4; `test_spec_ledger_census.py`
      22 (was 21) in shard 4/4. `spec_ledger_census --files --check` reports pending 2 and
      unharvested 0.
    - **FINDING 87 (read).**
      - The census counted any `last-checked:` line as a harvest, so a line reading "none yet"
        satisfied G4.
      - P1's repair: a harvest must name a run id (`run` followed by 8 or more digits; backticks
        allowed). Otherwise the `[~]` reads unharvested and `--check` fails.
    - Demo: a `last-checked:` line that names no run id leaves its `[~]` unharvested and makes
      `--check` exit non-zero. Both of this file's `[~]` leaves name a run and read harvested.
    - _Requirements: 4.x (census hygiene)_

### Phase 8 -- session 13's commissioned work, registered as new parents

Session 12 closed with the census reading `complete: yes`. On 2026-11-01 the operator
commissioned more work and resolved the two conflicts it raised; this ledger resolves neither.
**Conflict W:** session 12's prompt said "do not change `main`", and S13.1=a merges two PRs into
it. The operator's decision governs those two merges and no other change to `main`. **Conflict
X:** commissioned work needs a ledger home while the census read `complete: yes`. It is
registered as new parents after the last, as session 2q adopted parents 26 and 27, so no id is
renumbered and the census counts it. **Operator decisions, listed once here and cited elsewhere
by label** (the `S13.` prefix keeps them apart from session 11's 1=a to 3=e): **S13.1=a** PR #84
merges first, then PR #85 after a merge-sync with `main`, by a merge and never a rebase, and the
frontend repairs go in their own PR; **S13.2=a** all three Frontend CI reds are repaired
honestly: zod 4.6.7 (finding 105), the effectiveness ratchet on a median of five legs with an
A/A and a measured baseline (finding 88), and `fe-invariants` (finding 90) with real enforcers;
**S13.3=a** finding 112's strict envelope in all eight handlers, the Inventory Sentinel reading
request state (ADR-058) and finding 116's offline reasoner in code, then the cost probe, the
controls, the Power_Report committed unedited, E5, and a new claim in a NEW task. Task 25 is
untouched. Parent 33 is owed work from findings 53 and 119, registered under conflict X's
resolution and under none of S13.1 to S13.3. Code PRs do not edit this file; the ledger rides
its own PR. The other options put to the operator for S13.1 to S13.3 were not recorded.

- [x] 30. The two open PRs, merged honestly: #84 first, then #85 after a merge-sync (S13.1=a)
  - **Adopted by operator decision S13.1=a in session 13**, under conflict W's resolution
    (Phase 8). Both merges are merge commits, never a squash or a rebase, so every sha this
    ledger cites from sessions 1 to 12 stays reachable from `main`.
  - **SESSION 13 -- PR #84, measured.** Predictions were written before the merge, in PR
    comment 6558584874.
    - The required checks were green at the head, `6ff4973`: CI run 41298456046 and Truth
      Gates run 41298456093.
    - Merged with `gh pr merge --merge` as `cd32c9d`, whose parents are `045f44c` and
      `6ff4973`.
    - The push runs at `cd32c9d`: CI 41311346965, Truth Gates 41311346956, Mutation
      41311346963, Policy 41311346973 and SYNAPSE CD 41311347001 `success`. Frontend CI
      41311346948 failed `audit-supply` alone (job 124862213848, finding 105).
    - **MISS: CD-GCP was predicted to build and sign the 12 images.** Run 41311346932 failed in
      all 12 build legs (finding 123).
  - **SESSION 13 -- PR #85, measured.**
    - The merge-sync, a merge with no rebase: `05b72e2`, parents `43a0350` and `cd32c9d`. One
      conflict, in `frontend/tests/e2e/login.spec.ts`, was resolved, and 8 of 8 CLAUDE.md pins
      were ok. Predictions in comment 6558608746.
    - At `05b72e2`: CI 41311499863, Truth Gates 41311499861 and Integration 41311499888
      `success`. Frontend CI 41311499853 failed `audit-supply` (job 124862676495, finding 105)
      and `e2e-harness` (job 124864637565). There `fault-transition.resilience.spec.ts:235`
      ("401 storm ... routes to login") expected `/login` and got `/`, and the log read
      `http proxy error: /api/v1/auth/mode`: the harness answered no access-posture call.
    - The repair, `b8d6a48` (30.3), with predictions in comment 6559945495.
    - At `b8d6a48`, the required checks green: CI 41321131443 (quality-gates job
      124891399131, uplift-verify job 124895979116) and Truth Gates 41321131303 (truth-gates
      job 124891398327, falsification-sweep job 124891398502). Frontend CI 41321131601:
      `e2e-harness` green (job 124892285965), and four reds, each on a defect `main` carries:
      `audit-supply` (job 124891399840, finding 105), `fe-invariants` (job 124892919563,
      finding 90), `effectiveness-ratchet` (job 124892919618, finding 88) and Stryker (job
      124892064709, finding 120).
    - **MISS: Stryker's red was not predicted.** Its dry run's seed -786450339 drew the extra
      key `__proto__`: finding 120 again, under a second seed.
    - The outcome against the predictions, and the merge, in comment 6561540194. Merged as
      `d4f985c`, whose parents are `cd32c9d` and `b8d6a48`.
  - **FINDING 123 (measured; its consequence inferred). CD-GCP cannot authenticate to GCP, on
    any run read back to 2026-08-17.**
    - CD-GCP run 41311346932, at `cd32c9d`, failed in all 12 build legs at "Authenticate to
      GCP via Workload Identity Federation": `invalid_target` for the provider
      `.../workloadIdentityPools/github/providers/github-<account>`.
    - Every cd-gcp run read, back to at least 2026-08-17, fails the same way. The workflow's
      own auto-issues are #75, #76, #78, #81, #82, #83 and #86.
    - Consequence (inferred, not probed): no run can push an image or reach the VM, so no
      change merged since the failures began is deployed, PR #85's repair of finding 89
      included.
    - The provider lives in GCP, outside the repository, so its repair is the operator's.
    - What would make it wrong: a cd-gcp run whose authentication step succeeds against the
      same provider path. The failure would then be intermittent, not a missing or misnamed
      provider.
  - _Requirements: -- (operator-commissioned, S13.1=a; no requirement in this spec declares it)_

  - [x] 30.1 PR #84 merged by a merge commit, on required checks read green at its head
    - discharge: ci.yml::quality-gates, ci.yml::uplift-verify, truth-gates.yml::truth-gates and
      truth-gates.yml::falsification-sweep (the four `required:` jobs) at `6ff4973`
    - **DISCHARGED, session 13: CI run 41298456046 and Truth Gates run 41298456093 (sha
      `6ff4973`) green, read before the merge.** Merged as `cd32c9d` (parents `045f44c` and
      `6ff4973`). On the push to `main`, CI 41311346965 and Truth Gates 41311346956 `success`.
    - Demo: `cd32c9d` has two parents, so every sha sessions 1 to 12 cite resolves on `main`.
      A squash would leave one parent and strand those shas outside `main`'s history.
    - _Requirements: --_

  - [x] 30.2 PR #85 synced with `main` by a merge, never a rebase
    - discharge: ci.yml::quality-gates, ci.yml::uplift-verify, truth-gates.yml::truth-gates and
      truth-gates.yml::falsification-sweep (the four `required:` jobs) at `05b72e2`
    - **DISCHARGED, session 13: CI run 41311499863 and Truth Gates run 41311499861 (sha
      `05b72e2`) `success`, and Integration run 41311499888 `success`.** `05b72e2`'s parents
      are `43a0350` and `cd32c9d`; its one conflict was resolved, and 8 of 8 CLAUDE.md pins
      were ok.
    - Demo: `05b72e2` has two parents, and the commits PR #85 carried before it keep their
      shas. A rebase or a force push would rewrite them, and the PR's predictions comments
      would cite shas the branch no longer holds.
    - _Requirements: --_

  - [x] 30.3 PR #85's harness answers the access-posture calls the Console boots on (ADR-057)
    - discharge: frontend.yml::e2e-harness
    - **DISCHARGED, session 13: Frontend CI run 41321131601 (sha `b8d6a48`), `e2e-harness` job
      124892285965 `success`.** Predictions in comment 6559945495.
    - previously: run 41311499853 (sha `05b72e2`), job 124864637565 failed: the 401-storm test
      expected `/login` and got `/`, behind `http proxy error: /api/v1/auth/mode`.
    - The harness serves `GET /api/v1/auth/mode` as
      `{"mode":"authenticated","authority":null}`, parsed through `AccessModeResponseSchema`,
      and answers `POST /api/v1/auth/preview` with a 404 carrying `api/routers/auth.py`'s
      detail. FE-INV-023's description is corrected, and comments answer F-Q2-1 (session 12's
      review Q2).
    - Files: `frontend/spec/effectiveness/handlers.ts`,
      `frontend/spec/effectiveness/browser-worker.ts`,
      `frontend/spec/effectiveness/__tests__/unhandled-path.property.test.ts`,
      `frontend/spec/fe_invariants.yaml`
    - Demo: the 401-storm resilience test routes to `/login` again. A harness that answers no
      access-posture call leaves the Console at `/`, which is what `05b72e2` measured.
    - _Requirements: -- (ADR-057)_

  - [x] 30.4 PR #85 merged by a merge commit, with every non-required red named by a finding
    - discharge: ci.yml::quality-gates, ci.yml::uplift-verify, truth-gates.yml::truth-gates and
      truth-gates.yml::falsification-sweep (the four `required:` jobs) at `b8d6a48`
    - **DISCHARGED, session 13: CI run 41321131443 (quality-gates job 124891399131,
      uplift-verify job 124895979116) and Truth Gates run 41321131303 (truth-gates job
      124891398327, falsification-sweep job 124891398502), sha `b8d6a48`, green.** Merged as
      `d4f985c` (parents `cd32c9d` and `b8d6a48`); the outcome and the merge in comment
      6561540194.
    - Demo: each Frontend CI red at `b8d6a48` maps to a finding that parent 32 repairs. A red
      that mapped to none would have been a defect merged into `main` unnamed.
    - _Requirements: --_

- [ ] 31. The consensus reads the request it is sent, and E5 is re-measured on it (S13.3=a)
  - **Adopted by operator decision S13.3=a in session 13.** Task 25's claim measured the
    system as wired: the arm applied none of its 24000 decisions, because every agent read its
    request one level too shallow (finding 112). This parent repairs the reading, then
    measures again. Task 25 is untouched, and its claim stands as stated.
  - **The order, and why.** The code repairs move `POWER_SOURCE_SET` and so void the committed
    Power_Report. The controls re-run and commit their report unedited (31.10) before E5 runs
    (31.11), and the new claim (31.12) waits for E5 (engineering-learnings lesson 28).
  - **PR #87, `fix/consensus-reads-request`, open:** `172b69c` (the repairs), `cdedacb`
    (finding 121), `1432cda` (a merge of `main` at `d4f985c`), `8775a89` (finding 122) and
    `4b659e6` (the controls' Power_Report, committed unedited: 31.10).
  - **PR #91, `feat/pathway-probe-trace`, draft, base `main`:** `1c484fb` (31.13), stacked on
    PR #87's `4b659e6`. PR #87's head stays at `4b659e6`, so its green CI is untouched.
  - **SESSION 13 -- the runs, measured.**
    - CI run 41320897390 at `172b69c`: fast shard 1/4 FAILED (job 124890674288), finding 121.
    - CI run 41333699137 at `1432cda`, every job green: quality-gates 124929042360, fast
      shards 1/4 to 4/4 124929042437, 124929042466, 124929042336 and 124929042407, the slow
      selection 124929042127, and the aggregate uplift-verify 124933753599.
    - Truth Gates 41333699295, Integration 41333699272 and Policy 41333699346 ran at
      `1432cda`. Their conclusions are not recorded here: the newer runs, at `4b659e6`, were
      read instead (G4).
    - `8775a89` changes only `uplift/foresight.py`, back to `main`'s bytes (read in the diff),
      so the CI verdicts at `1432cda` describe its code. No CI run at `8775a89` is recorded
      here.
    - At `4b659e6`, read: CI run 41350755590 `success` in every job, and Truth Gates
      41350755567, Integration 41350755554 and Policy 41350755600 `success`.
    - The cost probe, run 41332722823 at `cdedacb`: 31.7.
    - The controls, run 41340385366 at `1432cda`: every leg refused before measuring (finding
      122). The re-run, 41343879850 at `8775a89`: all 22 jobs `success` (31.8 to 31.10).
    - E5, run 41352100304 at `4b659e6`: `success`, headline `baseline_wins` (31.11). The claim
      is 31.12's.
    - The trace, SYNAPSE Uplift Cost Probe run 43630594693 on PR #91 (label
      `measure-uplift-cost`): in progress when this was written (31.13).
  - **Also carried by `172b69c`, comment-only (read in the diff).** Finding 119's F-A3-2 in
    `uplift/contract.py`, and F-A3-1 in `uplift/interval.py`, `uplift/power.py` and
    `.github/workflows/uplift.yml`. F-A3-1's `uplift/foresight.py` half was reverted by
    `8775a89` (finding 122).
  - **FINDING 121 (measured; the dial's mechanism read). The consensus arm dialled out a second
    time, on CI only: its Sustainability Agent built CodeCarbon's tracker.**
    - PR #87's first CI run, 41320897390 at `172b69c`, failed fast shard 1/4 (job
      124890674288): `test_the_real_agent_handlers_build_and_propose_without_opening_a_socket`
      recorded `socket.getaddrinfo -> 169.254.169.254`.
    - The dial is codecarbon 2.8.4's `EmissionsTracker`, which looks up the cloud metadata
      address when it is built. The Sustainability Agent's `CarbonTracker.track_compute`
      builds it.
    - The laptop has no codecarbon, so the clause passed locally. Finding 116's repair covered
      the Disruption Shield's reasoner and not this agent: a guarantee covers only the
      components it names (engineering-learnings lesson 22).
    - Repair `cdedacb` (31.6): the arm injects `_offline_carbon_tracker`. A new clause
      installs a stand-in codecarbon that dials when built. Measured locally: with the repair
      removed the clause is KILLED, and with it the clause passes. `CLAUDE.md` E-DQP-01 records
      the dial.
    - What would make it wrong: a dial the guard did not record. The guard records every
      attempt, and CI recorded this one.
  - **FINDING 122 (measured). A comment edit voided the B-prime record, and no PR-time check
    reads that record against the tree, so CI stayed green on it.**
    - The labelled controls run 41340385366 at `1432cda` refused in all 21 legs before
      measuring (exit 2; for example job 124948915525): `BprimeRecordError`, the physics
      digest `652212e0...` is not the recorded `dbedae9d...`.
    - Cause: `172b69c` edited comments in `uplift/foresight.py`, which is in
      `BPRIME_PHYSICS_SET` (`uplift/bprime_record.py`). The digest covers bytes, comments
      included.
    - CI was green at `1432cda` (run 41333699137) on a record void since `172b69c`. Read:
      every test that calls `read_bprime_record` gives it a constructed tree
      (`tests/uplift/test_e5_suite_property.py`), and none reads the committed record against
      the repository's own. The first reader was the labelled run.
    - **MISS: K1** (that run's predictions, comment 6562561902), which said every job would
      succeed. That run's other predictions are UNREAD, not missed: nothing was measured. The
      re-run's own predictions, K0 to K4 in comment 6563031100, are read in 31.10.
    - Repair `8775a89` (31.9): the file is restored byte for byte. The comments it corrected
      are stale again, and go with the next change that re-measures B-prime (read: the
      commit's message).
    - What would make it wrong: a PR-time job that reads the committed record against the
      tree. Whether one should exist is the operator's decision (`HANDOFF.md`).
  - **FINDING 127 (measured locally; cause unknown). Hypothesis's `too_slow` health check fired
    on the envelope property's first strategy, only in combined local runs.**
    - It fired in two combined local runs, under two different strategies. It never fired when
      the file ran alone (7 of 7), or in CI.
    - Not repaired. Suppressing the health check would narrow what the checker reports, which
      this repository forbids. `cdedacb` removed the cause the strategy's comment had named.
    - What would make it wrong: the health check failing in CI, or with the file run alone. It
      would then not be an artefact of combined runs, and the strategy would be the suspect.
  - _Requirements: 7.1, 7.2, 7.20 and 7.21 for E5 and its pathway (as 22.1 and 29.6 cite
    them); the agent repairs are commissioned work no requirement in this spec declares_

  - [x] 31.1 One strict reader takes a proposal's request out of the protocol's envelope
    - discharge: ci.yml::quality-gates (the unit-test step, which collects `packages/tests`)
    - **DISCHARGED, session 13: run 41333699137 (SYNAPSE CI, sha `1432cda`), quality-gates job
      124929042360 `success`.** Read: the job's conclusion; its tests were not read one by one.
    - `decision_context(params)` returns the mapping under `decision_context`. It refuses a
      missing or non-mapping one with `MissingDecisionContextError`, naming the key, and drops
      `None` values (ADR-058 D1, read).
    - Files: `packages/synapse_common/a2a_envelope.py` (new),
      `packages/tests/test_a2a_envelope.py` (new)
    - Demo: flat params, the shape the agent tests sent before this repair, are refused by
      name. A reader that fell back to them would let finding 112 return without a sound.
    - _Requirements: -- (finding 112; S13.3=a)_

  - [x] 31.2 All eight agents read the request the protocol sends them (finding 112)
    - discharge: ci.yml::uplift-verify fast shard 1/4 (the seven agents but the Sentinel) and
      ci.yml::quality-gates (the Sentinel's envelope test). Two subjects; both must report.
    - **DISCHARGED, session 13: run 41333699137 (SYNAPSE CI, sha `1432cda`): fast shard 1/4
      job 124929042437, quality-gates job 124929042360 and the aggregate uplift-verify job
      124933753599 `success`.** Read: the jobs' conclusions.
    - Each handler's proposal branch reads `a2a_envelope.decision_context(params)`. The
      property builds no envelope by hand: every call goes through the protocol's own
      `_request_proposal`, over the E5 arm's in-process transport (read in its docstring).
    - The two integration files that sent flat params now send the envelope. They run in
      `integration.yml::integration-e2e`, which is not this leaf's discharge (Integration run
      41333699272 at `1432cda`; parent 31's notes).
    - Files: the eight `agents/<name>/a2a/handler.py`,
      `tests/uplift/test_agents_read_the_protocols_envelope_property.py` (new),
      `agents/inventory_sentinel/tests/test_proposal_reads_the_envelope.py` (new),
      `tests/integration/test_agent_pipeline.py`, `tests/integration/test_sprint3_agents.py`,
      `CLAUDE.md` (E-DQP-02)
    - Demo: a handler that reads its keys at the top level again fails its test. Demand
      Prophet refuses `PRE-DP-001` on the empty SKU set it reads (the property), and the
      Sentinel decides for `SKU001` at `STORE_BLR_001` whatever it is sent (its envelope test).
    - _Requirements: -- (finding 112; S13.3=a)_

  - [x] 31.3 The Inventory Sentinel plans against the state its request carries (ADR-058)
    - discharge: ci.yml::quality-gates (the unit-test step, which collects `agents`)
    - **DISCHARGED, session 13: run 41333699137 (SYNAPSE CI, sha `1432cda`), quality-gates job
      124929042360 `success`.**
    - ADR-058 D2 to D5 carry the mapping: stock from `inventory_position`, a rate from
      `demand_to_date / sim_time`, a lead time from landed supplier history or a one-day
      prior, and a malformed state refused rather than read as absent. `REVIEW_PERIOD_MIN =
      60.0` and `MIN_EVENTS_FOR_RATE = 1` are `chosen`; the test file's last test pins the
      ADR's table.
    - Measured at probe scale (cost probe run 41332722823, E5's path, 72 decisions): 72
      `dispatched`, 0 `untranslatable`, 0 `withheld` and 0 `guardrail_blocked`. Session 12's
      E5 (run 41289052859) read 24000 of 24000 `untranslatable`.
    - Files: `agents/inventory_sentinel/inference/request_state.py` (new),
      `agents/inventory_sentinel/a2a/handler.py`,
      `agents/inventory_sentinel/tests/test_request_state.py` (new),
      `docs/adr/ADR-058-inventory-sentinel-reads-the-request.md` (new)
    - Demo: the probe's tally is the observable. A Sentinel still deciding for `SKU001` would
      leave every decision `untranslatable`, as in session 12's E5. E5's own reading is 31.11.
    - _Requirements: -- (ADR-058; S13.3=a)_

  - [x] 31.4 The Pricing Oracle refuses an underspecified request by its preconditions
    - discharge: ci.yml::uplift-verify fast shard 1/4 (the envelope property's test that a
      refusal names a precondition)
    - **DISCHARGED, session 13: run 41333699137 (SYNAPSE CI, sha `1432cda`), fast shard 1/4
      job 124929042437 `success`.**
    - A request with fewer categories or base prices than SKUs is refused naming `PRE-PO-001`
      or `PRE-PO-003` (read in the diff). `_build_updates` used to raise a bare `IndexError`.
    - Files: `agents/pricing_oracle/inference/pipeline.py`
    - Demo: an agent given the envelope that fails with an error naming none of its
      `spec.yaml` preconditions fails the property, as the Pricing Oracle's `IndexError` would.
    - _Requirements: -- (S13.3=a)_

  - [x] 31.5 The consensus arm's Disruption Shield reasons offline, in code (finding 116)
    - discharge: ci.yml::uplift-verify fast shard 1/4 (`test_consensus_network_free_property.py`)
    - **DISCHARGED, session 13: run 41333699137 (SYNAPSE CI, sha `1432cda`), fast shard 1/4
      job 124929042437 `success`.**
    - previously: run 41320897390 (sha `172b69c`), fast shard 1/4 job 124890674288 failed on a
      second dial, the carbon tracker's (finding 121; 31.6).
    - The arm's assembly gives the Disruption Shield `_offline_reasoner`, and `uplift.yml` no
      longer sets `DS_OLLAMA_BASE_URL`. This moves `POWER_SOURCE_SET` (31.10).
    - Measured at probe scale (cost probe run 41332722823, E5's path): 72 decisions, mean
      0.0247 s, max 0.229 s. In session 12's E5, each failed lookup took 10.04 s from 04:01Z.
    - Files: `uplift/consensus_arm.py`, `.github/workflows/uplift.yml`,
      `tests/uplift/test_consensus_network_free_property.py`, `CLAUDE.md` (E-DQP-01)
    - Demo: a decision on E5's path at 10 s or more, finding 116's plateau, or any socket the
      network-free property records.
    - _Requirements: -- (finding 116; S13.3=a)_

  - [x] 31.6 The arm's Sustainability Agent never builds CodeCarbon's tracker (finding 121)
    - discharge: ci.yml::uplift-verify fast shard 1/4 (`test_consensus_network_free_property.py`)
    - **DISCHARGED, session 13: run 41333699137 (SYNAPSE CI, sha `1432cda`), fast shard 1/4
      job 124929042437 `success`.**
    - previously: run 41320897390 (sha `172b69c`), fast shard 1/4 job 124890674288 failed: the
      handler clause recorded `socket.getaddrinfo -> 169.254.169.254`.
    - Files: `uplift/consensus_arm.py`, `tests/uplift/test_consensus_network_free_property.py`,
      `CLAUDE.md` (E-DQP-01)
    - Demo: the stand-in clause fails on any machine whose arm builds a tracker, so the
      laptop, which has no codecarbon, can no longer pass where CI dials.
    - _Requirements: -- (finding 121)_

  - [x] 31.7 The cost probe times E5's own path, and its reading sizes E5
    - discharge: uplift-cost-probe.yml::cost-probe (the step "Measure the E5 path itself -
      primary cell, unshocked, reorders only (finding 116)") and ci.yml::uplift-verify fast
      shard 1/4 (`test_cost_probe_e5_mode.py`). Two subjects; both must report.
    - **DISCHARGED, session 13: both subjects reported.** SYNAPSE Uplift Cost Probe run
      41332722823 (sha `cdedacb`, label `measure-uplift-cost`) `success`, and SYNAPSE CI run
      41333699137 (sha `1432cda`), fast shard 1/4 job 124929042437 `success`. Predictions in
      comment 6561522920; the outcome in comment 6562561902.
    - E5's path (the primary cell unshocked, reorders only, 24 hourly decisions, 3 seeds): 72
      decisions, all `tier_2`, mean 0.0247 s, max 0.229 s; 72 dispatched, 0 guardrail_blocked,
      0 untranslatable and 0 withheld; 897.6 s of consensus wall projected at 1000 replicates.
    - The adversarial step: `tier_4` 72 decisions, mean 13.01 s (max 14.13); `tier_2` 24
      decisions, mean 0.0217 s; 261.0 core-hours projected at MIN_SCENARIOS.
    - Held: C1 and C3 to C7. **MISS: C2**, a Tier-2 mean above 0.047 s; the step read
      0.0217 s. The 0.047 s figure (run 36860581054) included the per-consult Ollama lookup
      that finding 116's repair removed (the cause inferred).
    - F-B4-1 (finding 119) is repaired with it: `UnavailableConsensusArm.reason` is readable,
      so the probe's `unavailable` record and the pathway probe's refusal name the assembly
      error (read; pinned by
      `test_the_e5_command_records_the_stand_ins_own_reason_exits_2_and_times_nothing`).
    - Files: `uplift/cost_probe.py`, `uplift/policies.py`, `uplift/cli.py`,
      `.github/workflows/uplift-cost-probe.yml`, `infrastructure/quality/blocking-steps.yaml`,
      `docs/state/GATE_SURFACE.md`, `tests/uplift/test_cost_probe_e5_mode.py` (new)
    - Demo: on E5's path a Sentinel still deciding for `SKU001` would read 72 of 72
      `untranslatable`, and an arm still dialling Ollama would show decisions at 10 s or more.
    - _Requirements: 7.1, 7.2 (E5's sizing, as `blocking-steps.yaml`'s cost-probe entry cites)_

  - [x] 31.8 B-prime's numpy is pinned, and two declarations name their steps (F-B3-2, F-E-2)
    - discharge: uplift.yml::uplift-controls-negative, uplift-controls-positive and
      uplift-controls (the pinned install, judged by the exact reproduction of B-prime's
      means), and truth-gates.yml::truth-gates ("Declared-blocking steps propagate their exit
      status"). Two subjects, and both must report.
    - **DISCHARGED, session 13: both subjects reported.** SYNAPSE Uplift Proof run
      41343879850 (sha `8775a89`, label `measure-uplift-controls`): all 22 jobs `success`.
      Truth Gates run 41350755567 (sha `4b659e6`), job 124980179997: step 10,
      "Declared-blocking steps propagate their exit status (R1.8, R6.13, R8.9, R11.3)",
      `success` (read through the jobs API).
    - The pinned install, read: verdict job 124967668824's log shows numpy 2.4.6 installed.
      The run's `agreement.json` records B-prime's reproduction over 200 replicates, each
      equal to its recorded mean and `reproduces: true`: `tuned_static` 2.458528200722326,
      `tuned_static_in_sample` 2.4571572385261105 and `structure_aware` 2.2122412077607727.
    - previously: last-checked run 41340385366 (SYNAPSE Uplift Proof, sha 1432cda) -- every
      leg refused before measuring (finding 122), so the reproduction was unread. The second
      subject was first owed by Truth Gates run 41333699295 at `1432cda`; the newer run at
      `4b659e6` was read instead, as the newest run naming the job (G4).
    - **AUTHORED, SESSION 13 (`172b69c`).**
      - F-B3-2: the four thin closures in `uplift.yml` install `numpy>=2.4.6,<2.5`. B-prime
        measured on numpy 2.4.6, and numpy promises no `Generator` stream across versions
        (finding 111). A later 2.4 patch can still arrive, and the exact reproduction judges
        it.
      - F-E-2: the `twin-regret` and `cost-probe` entries in `blocking-steps.yaml` now declare
        `step_names`. Their steps sat under a nested `steps:` key the gate never reads, so each
        declared nothing blocking (finding 119). The old list stays as `step_order`, for
        readers.
    - Files: `.github/workflows/uplift.yml`, `infrastructure/quality/blocking-steps.yaml`,
      `docs/state/GATE_SURFACE.md`
    - Demo: a controls leg that resolves numpy outside 2.4 or reproduces B-prime's means
      inexactly, or a declared step name the workflow-shape step cannot resolve.
    - _Requirements: -- (findings 111 and 119)_

  - [x] 31.9 The B-prime record describes the tree again (finding 122)
    - discharge: uplift.yml::uplift-controls-negative and uplift-controls-positive (each leg
      reads the record before it measures)
    - **DISCHARGED, session 13: SYNAPSE Uplift Proof run 41343879850 (sha `8775a89`): the 20
      negative legs and the positive leg `success`, and none raised `BprimeRecordError`.**
      The positive leg reproduced B-prime's means exactly (31.8).
    - previously: last-checked run 41340385366 (SYNAPSE Uplift Proof, sha 1432cda) -- before
      the repair: all 21 legs refused on `BprimeRecordError` (for example job 124948915525).
    - **AUTHORED, SESSION 13 (`8775a89`).** `uplift/foresight.py` is restored byte for byte
      from `main`. Measured locally: the physics digest is `dbedae9d...` again, and
      `read_bprime_record` accepts the record.
    - Files: `uplift/foresight.py`
    - Demo: any leg of the re-run refusing on `BprimeRecordError`; its predictions (comment
      6563031100) say none will.
    - _Requirements: -- (finding 122)_

  - [x] 31.10 The controls re-run on the repaired tree, and their Power_Report committed unedited
    - discharge: uplift.yml::uplift-controls (the labelled `measure-uplift-controls` run: 20
      negative legs, the positive leg and the verdict job)
    - **DISCHARGED, session 13: SYNAPSE Uplift Proof run 41343879850 (sha `8775a89`), verdict
      job 124967668824 `success`.** Its predictions, K0 to K4, are in comment 6563031100.
    - The verdict, read: the negative control `pass`, 0 of 20 gains and 1 loss; the positive
      control `detected`, E-O interval [0.1875, 0.220026], point 0.204123; and agreement
      `harness_mis_measuring`, as at session 12's controls run 41268743674 (finding 117).
    - The Power_Report, read: harness revision
      `c0cc006ca9505cea1e68b738395f7cee0fcf8d0e151e2f53a66a9d4122ede44d`, MDE 0.0235008,
      observed variance 0.07036488105623345.
    - Committed unedited as `4b659e6`: 874 bytes, sha256
      `9589905ac794b3e3e50191b6918cb3f728bc567dee745ae5660da2b3f7662fab`. In the same commit,
      `.gitattributes` marks the file `-text` and names run 41343879850, and `adr_index.md`
      gained ADR-058's row. That commit's CI is in parent 31's runs.
    - Observed, measured locally at `4b659e6`: `describes_revision` is True, because the
      tree's `POWER_SOURCE_SET` digest equals the report's `harness_revision` (a git-ignored
      local script, .tmp/s13/check_power_describes.py, 1.3 s).
    - The predictions, read against the run: K0, K1 and K4 held. **MISS: K2, as worded.** The
      three readings equal run 41268743674's, but the files are not byte-identical, because
      their provenance names this run's revision and run id. **MISS: K3, by one field:**
      besides the three predicted fields, `variance_source` differs.
    - Why it was owed: the repairs above move `POWER_SOURCE_SET` (`uplift/consensus_arm.py`
      among them), so the report committed before them, harness revision `0dd399e2...`, did
      not describe the tree. Measured before the run: the digest at `8775a89` was the
      `c0cc006c...` the report now carries.
    - Files: `docs/state/uplift-power-report.json` (the run's artifact, committed unedited),
      `.gitattributes`, `.claude/skills/synapse-engineer/references/adr_index.md`
    - Demo: the committed report's `harness_revision` equals the `POWER_SOURCE_SET` digest of
      the commit that carries it. Any other value, or one edited byte, leaves E5 with no
      Power_Report for its revision, and task 17.3's guard refuses publication.
    - _Requirements: 6.1, 6.2, 6.11, 6.12, 6.15 (as 16.7 cites them)_

  - [x] 31.11 E5 on the repaired arm, at a head the committed Power_Report describes
    - discharge: uplift.yml::uplift-proof (the labelled `measure-uplift-proof` run)
    - **DISCHARGED, session 13: SYNAPSE Uplift Proof run 41352100304 (sha `4b659e6`), job
      124984324707 `success` (21:27:31Z to 22:24:54Z).** Labelled `measure-uplift-proof` at
      2026-11-01T21:27:28Z, and the label removed afterwards. Predictions E0 to E5 in comment
      6564126619; the outcome in comment 6568137381.
    - Read from the run's `uplift-proof` artifact, downloaded to .tmp/s13/e5r:
      - `supervisor-status.json`: `completed`, return code 0, 3206.964 s elapsed of the
        13500 s bound.
      - `reproduction.json`: `tuned_static` 2.458528200722326 and `tuned_static_in_sample`
        2.4571572385261105, each equal to the recorded mean over 200 replicates.
      - `dispatch.json`: 1000 runs, 0 failed, and 24000 of 24000 decisions `dispatched`, with
        0 `withheld_for_confidence`, 0 `guardrail_blocked` and 0 `untranslatable`, in every
        run. Session 12's E5 (run 41289052859) read 24000 of 24000 `untranslatable`.
      - `pathway-probe.json`: 3 observations, 0 replay-unstable, and the full-request buckets
        3 `dispatched`. `supplier_lead_time_history` changed the decision in 3 of 3 pairs,
        `on_order` in 0 of 3 and `demand_to_date` in 0 of 3, so `unresponsive_inputs` names
        `on_order` and `demand_to_date`.
      - `result.json`: headline -1.4462701894841465, interval [-1.4650256363019003,
        -1.4285948382085638] (a paired percentile bootstrap, 2000 resamples, alpha 0.05),
        `baseline_wins`, 1000 replicates per arm, comparator `tuned_static`. Objective means:
        consensus 3.9266, `tuned_static` 2.4804 and `tuned_static_in_sample` 2.4796.
        Consensus against E: fill rate 0.762 against 0.939, stockout rate 0.218 against
        0.036, on-hand units 837.5 against 846.6, and spoilage equal at 0.0586.
      - `uplift-truth.json`: C60 `unavailable`, for the reason "twin fidelity unavailable: no
        kl_divergence was recorded" (decision 1=a).
    - The predictions, read against the run: E0, E1, E2, E4 and E5 held. **MISS: E3.** Two of
      the probe's three inputs, `on_order` and `demand_to_date`, read unresponsive.
    - ADR-058's falsification items (this leaf's Demo), read against the artifact. Item 2,
      `dispatch.json` applying no reorder, did not fire: every decision was dispatched. Item
      3, more than 240 of 24000 withheld for confidence, did not fire: none was. Item 1 is a
      pathway-probe input unresponsive "while the Sentinel binds". Two inputs are
      unresponsive, and the probe report does not name the agent that bound each decision,
      so whether item 1 fired is not read yet. That the Sentinel bound them is inferred, not
      measured, in 31.12's claim; 31.13 measures it.
    - Labelled only after 31.10's report is committed and that commit's CI is green, so the
      Power_Report describes the revision E5 measures (task 17.3).
    - **SEQUENCE DEVIATION (measured), a miss of this session's own procedure.** The label
      went on at 21:27:28Z, 3 minutes before CI run 41350755590 at `4b659e6` completed
      (`updatedAt` 21:30:31Z, `success`). The condition the order protects held: CI was green
      on the revision E5 measured, and the Power_Report describes it (31.10). The order
      itself was not followed.
    - Sized by 31.7: 897.6 s of consensus wall projected at 1000 replicates, inside the
      13500 s supervisor bound.
    - Demo: ADR-058's falsification items, read from this run's own artifacts: `dispatch.json`
      applying no reorder; a pathway-probe input still unresponsive while the Sentinel binds;
      or more than 240 of 24000 decisions withheld for confidence.
    - _Requirements: 7.1, 7.2, 7.14, 7.18 (as 22.1 cites them)_

  - [x] 31.12 The repaired arm's claim, stated in this task and never in task 25
    - discharge: uplift.yml::uplift-proof (31.11's run; every number is read from its artifact)
    - **Pre-commitment, written before the number is known.**
      - The claim is denominated against the primary cell's tuned control E (ADR-055 D2.7) and
        worded "recommendations, if executed" (Q2=a). It carries its interval, the controls,
        the Power_Report that describes the revision, the dispatch and pathway facts, and every
        item unavailable by decision, as task 25's re-scope lists them.
      - A null or negative headline is reported as null or negative, with its cause beside it.
        It is never relabelled, and never re-run at another replicate count until it moves.
      - It cites no reproduction tolerance before finding 100's restatement in objective units.
    - **DISCHARGED, session 13: the claim below, every number read from SYNAPSE Uplift Proof
      run 41352100304 (sha `4b659e6`), job 124984324707 `success` (31.11), beside the
      Power_Report that describes `4b659e6` (31.10; `describes_revision` True, read locally).**
    - **THE REPAIRED ARM'S CLAIM.** On the primary world cell, unshocked, moving reorders only,
      with 24 hourly decisions per replicate and 1000 paired replicates per arm, the repaired
      consensus arm's recommendations, if executed (Q2=a), cost 3.9266 objective units on
      average, against 2.4804 for the tuned control E. The headline is **-1.4463, 95%
      interval [-1.4650, -1.4286]** (paired percentile bootstrap, 2000 resamples),
      **`baseline_wins`**: the arm is worse than E, and the whole interval lies below -0.4,
      the negative of the materiality margin. A negative result, reported as negative.
    - Beside it, measured, from the same artifact unless another run is named:
      - The arm acted on every decision: 24000 of 24000 dispatched, none withheld, blocked or
        untranslatable. The system task 25 measured applied none of its 24000.
      - Against E: fill rate 0.762 against 0.939, stockout rate 0.218 against 0.036, on-hand
        units 837 against 847, spoilage equal at 0.0586, CO2 estimate 1493 against 1841.
      - The controls (31.10, run 41343879850): negative `pass`, positive `detected`, agreement
        `harness_mis_measuring` (finding 117; conflict V is the operator's). The
        Power_Report's minimum detectable effect is 0.0235 objective units, and the headline
        is about 62 times it, so this is no underpowered null.
      - B-prime's comparator reproduced exactly in this run: arms E and E', 200 replicates
        each.
      - The pathway probe: `supplier_lead_time_history` changed the binding decision in 3 of
        3 pairs, `on_order` and `demand_to_date` in 0 of 3 each.
    - Unavailable by decision, and never filled in: twin fidelity (C60 `unavailable`, no KL
      divergence recorded; decision 1=a), so the number describes the declared world, not a
      measured store. No claim is made against the incumbent arm (ADR-055 D2.7).
    - **Its cause, as far as it is known.**
      - Read: an unshocked E5 request routes to Tier 2, whose fast path binds the
        highest-utility of the eight proposals (`orchestrator/consensus/protocol.py:654`). Of
        the eight payloads only the Inventory Sentinel's names stocked-SKU reorders, and 0 of
        24000 decisions were untranslatable. Inferred from both: the Sentinel bound every
        decision. No record names the binding agent; 31.13 measures it at the probe's states.
      - Read: both arms decide every stocked SKU every hour. Arm E orders up to tuned (s, S)
        levels per supplier group (sup_a 118/127, sup_b 155/163, sup_c 173/183; the B-prime
        record). The Sentinel orders up to an untuned newsvendor level, q* = mean + 1.22 sd
        (the 8/9 fractile), where mean = the run-average demand rate x (the mean landed lead
        time + 60 min), with a 1440-minute lead-time prior until an order lands
        (`agents/inventory_sentinel/inference/request_state.py`, `pipeline.py`).
      - Inferred, not measured: after the first hour that level sits well below E's (about
        0.4 to 0.55 of it), and a run-average rate trails the evening peak, so the arm's
        stockout rate is six times E's while it holds about the same stock. How much of the
        1.4463 each gap explains (the rate lag, the censored lead time, the prior, the normal
        quantile, the fixed fractile) is not measured.
    - **ADR-058's falsification item 1, as its rule states it:** an input unresponsive while
      the Sentinel binds falsifies the wiring. Two of three inputs were unresponsive, and the
      Sentinel bound (inferred above), so the item FIRES as written. The executor's reading
      beside it, inferred: a withheld input can move an order only where q* exceeds the stock
      it is compared with. At the probe's three states (seed 296; hours 10, 12 and 14; 25
      units of every SKU ordered every 3 h) the positions may sit above q* either way, and
      the order is then 0 with or without the input. That explains `demand_to_date` if the
      states are as estimated. An estimate of the states disagrees for `on_order`. 31.13's
      trace decides both.
    - The pre-commitment holds: this number is not re-run at another replicate count to move.
    - **Task 25's claim stands as stated.** It measured the system as wired before this
      parent's repairs, and it is never edited, relabelled or superseded. The two claims
      describe two systems, and both stay in the ledger.
    - Demo: each number in the claim equals a field of 31.11's artifact, and its
      Power_Report's harness revision equals the digest of the tree E5 measured. A claim stated
      before 31.10 reports, or against any arm but E, fails this leaf.
    - _Requirements: task 25's conditions, under S13.3=a_

  - [ ] 31.13 The pathway probe's decisions are traced, and ADR-058's item 1 is read by measurement
    - discharge: uplift-cost-probe.yml::cost-probe (the labelled `measure-uplift-cost` run, step
      "Trace the pathway probe's decisions (ADR-058 falsification item 1)")
    - **AUTHORED, SESSION 13 (`1c484fb`), on `feat/pathway-probe-trace` as PR #91 (draft, base
      `main`), stacked on PR #87's `4b659e6`.** `pathway_trace.py` runs the probe's own
      sampler, arm and `binding_fingerprint`. For each probed decision and each variant it
      records the binding agent, every proposal's utility, and each SKU's stock, forecast, q*
      and quantity. It refuses unless a fresh `run_pathway_probe` in the same process
      reproduces its per-input counts. A new blocking step in `uplift-cost-probe.yml` runs it,
      `blocking-steps.yaml` declares it, and `GATE_SURFACE.md` is regenerated (691 rows). No
      `POWER_SOURCE_SET` or `BPRIME_PHYSICS_SET` file changes, so the committed Power_Report
      still describes the tree (read: the commit's message).
    - Measured locally: ruff, ruff format and `mypy --strict` clean on the module, and the 17
      tests of `test_pathway_trace_verdicts.py` pass at `dev`.
    - Predictions T0 to T5 are in PR #91's body. The labelled run, SYNAPSE Uplift Cost Probe run
      43630594693, was in progress when this was written.
      Run 43630594693 concluded `success` on 2026-11-14 at `1c484fb`. Its `probe-trace.json`
      (sha256 `767a5f47ed39c31c...`) records the Inventory Sentinel binding 15 of 15 recorded
      decisions and its prediction P1 `held`; truth session 2 reproduced the trace byte for
      byte on a laptop (its LOG, M-16 and M-18). The reading against T0 to T5 was not
      recorded.
    - Files: `scripts/diagnostics/__init__.py` (new),
      `scripts/diagnostics/pathway_trace.py` (new),
      `tests/uplift/test_pathway_trace_verdicts.py` (new),
      `.github/workflows/uplift-cost-probe.yml`, `infrastructure/quality/blocking-steps.yaml`,
      `docs/state/GATE_SURFACE.md`
    - Demo: with `on_order` withheld the Sentinel's forecast does not change (ADR-058's wiring
      defect), or a quantity is positive where the probe saw no change (the trace refuses).
    - _Requirements: 7.21 (as 29.6 cites it); ADR-058_

- [ ] 32. Every Frontend CI red repaired honestly, in its own PR (S13.2=a)
  - **Adopted by operator decision S13.2=a in session 13.** Every PR to `main` read three reds:
    `audit-supply` (finding 105), `effectiveness-ratchet` (finding 88) and `fe-invariants`
    (finding 90). Stryker's seed-dependent red (finding 120) is repaired with them. Open
    decision (a) is answered by the operator's choice of a median of five legs (ADR-059). No
    tolerance is widened, no budget raised and no assertion removed.
  - **PR #89, `fix/frontend-gates`, draft:** `f167098` (zod 4.6.7, finding 120, zod's jitless
    config), `eeff96f` (finding 90), `4efa397` (a merge of `main`), `ab88ee2` (the lockfile,
    unedited), `1928306` (the spatial specs in CI, FE-INV-063 and FE-INV-020, and two product
    defects), `50deebc` (ADR-059, FE-INV-014's and FE-INV-031's enforcers, FE-INV-010's
    listing, stale comments), `d845b71` (finding 129), `d3b9dd2` (findings 130 and 131),
    `bb2d4ac` (findings 133 and 134), `acc7f6e` (finding 132), `5715cb0` (the FE-INV-013 and
    FE-INV-024 enforcers), `92bc954` (FE-INV-011's smoke matrix), `9c53859` (the LCP
    diagnostic), `59610a9` (finding 135) and `fb6340e` (run A's candidate, unedited). The
    Files lines of 32.15 to 32.19 are read from each commit's message and PR #89's worktree,
    not from a diff.
  - **SESSION 13 -- ROUND 1, Frontend CI run 41334119693 at `4efa397`, measured.**
    - Green: `audit-supply` (job 124930198511), `quality` (124930198590), `spec-typecheck`
      (124930198562), Stryker (124930603555; score 61.94, break 50), `build` (124930603601),
      `contract-fidelity` (124930603604), `e2e-harness` (124931155492), `e2e-visual`
      (124931155493) and `mobile-lighthouse` (124931155410).
    - `build`'s eager JS set: 231987 B gzip (226.5 KiB). Zod's chunk is 26.2 KiB gzip, against
      12.4 under zod 3.
    - Red: `e2e` (job 124931155351), on mobile-reality's Mission Control LCP, 2728 ms and then
      2672 ms on its retry, against 2500 (finding 114); and `effectiveness-ratchet` (job
      124931871190), by design (finding 88). `fe-invariants` was skipped.
    - **MISS, in the safe direction:** `f167098`'s message predicted type errors in `quality`
      and `spec-typecheck`, because `tsc` cannot run locally. Both passed.
    - **MISS:** `e2e`'s red on finding 114's LCP was not predicted (the local record
      `pred_89_r2.md`, read 2026-11-18).
    - Mission Control's LCP samples (ms): zod 3 builds 2100, 2292, 2300, 2356, 2428, 2496,
      2588, 2724, 2748, 2812 and 3100; the zod 4 build 2728 and 2672, both inside the zod 3
      spread. Decision (e) stays the operator's, and the budget is not raised.
    - The lockfile: Lockfile Regeneration run 41334142786 (label `regen-lockfile`) `success`,
      its artifact committed unedited as `ab88ee2`.
    - The repaired checker, run locally over round 1's own records: FE-INV-011, 022, 029, 056
      and 068 `attested`, FE-INV-063 `skipped_only`, and FE-INV-010 would have read `attested`
      (finding 124).
  - **The barrier on every `fe-invariants` discharge below (read in `frontend.yml`).** That
    job needs `quality`, `e2e`, `e2e-visual`, `e2e-harness` and `storybook-a11y`, and runs
    only when all five pass. `e2e` passing is a draw against runner variation (finding 114),
    and in round 2 `storybook-a11y` and `e2e-harness` failed too (findings 129 to 131). In
    round 3b `e2e` alone of the five failed (findings 114 and 137 to 139).
  - **SESSION 13 -- ROUND 2, Frontend CI run 41344870270 at `50deebc`, measured.**
    Predictions in comment 6563164922.
    - Green: `audit-supply` (job 124962437598), `sbom` (124962437740), `license-audit`
      (124962437766), `spec-typecheck` (124962437781), `quality` (124962437820), `build`
      (124963864767; its size step and the eager set are in 32.7), `contract-fidelity`
      (124963864772), Stryker (124963864777), `mobile-lighthouse` (124964207224) and
      `e2e-visual` (124964207349).
    - Red: `storybook-a11y` (job 124962437723), on its first run: 6 of 48 stories, every
      violation `color-contrast` (findings 130 and 131). `e2e` (124964207252), on
      mobile-reality's Mission Control LCP, 2556 ms and then 2608 ms on its retry, against
      2500 (finding 114). All five `e2e-harness` legs (124964207288, 124964207322,
      124964207259, 124964207267 and 124964207202), on Req 10.1's page-error check
      (finding 129).
    - Skipped: `effectiveness-ratchet` (124966013843), which needs `e2e-harness` (read in
      `frontend.yml`), and `fe-invariants` (124966014014), behind the barrier above.
    - **MISS: `e2e-harness`**, which comment 6563164922 predicted green (finding 129).
    - Finding 114's samples so far: the zod 4 build read 2728 and 2672 ms in round 1, and
      2556 and 2608 ms in round 2. The eleven zod 3 samples above have a median of 2496 ms,
      and all fifteen pooled a median of 2588 ms. Four zod 4 samples against eleven are weak
      evidence, so no shift between the builds is claimed. Decision (e) stays the
      operator's, and the budget is not raised.
  - **SESSION 13 -- ROUND 3, Frontend CI run 43575491177 at `9c53859`, measured.** The push
    carried `d845b71` to `9c53859`. Predictions R1 to R10 in comment 6874467160; the outcome
    in comment 6881277614.
    - Green: `quality` (job 132388688057), whose vitest record holds 849 tests, all passed,
      among them worker-reseed 4, english-only 8, pmtiles-only 5, Badge.contrast 10,
      ProposalConstellation.contrast 2, CouncilStrip 13 and chromatics 33. Also green:
      `spec-typecheck`, `build`, `contract-fidelity`, `sbom`, `license-audit`, `audit-supply`
      and `mobile-lighthouse`.
    - Red: every Playwright job failed at its install step, before any test ran: the five
      `e2e-harness` legs, `e2e`, `e2e-visual` and `storybook-a11y` (finding 135). Stryker (job
      132389746660) was cancelled at its 60-minute timeout (finding 136).
    - Held: R1 to R3, and R9 but for Stryker. **MISS: R9's Stryker part.** UNREAD: R4 to R8.
      R10's skip held, for another cause: `e2e` failed at its install step, not on R6's LCP.
    - SYNAPSE CI run 43575491280 at `9c53859`: fast shard 3/4 job 132388688606 `success`, with
      `test_fe_invariant_attestation.py` 38 PASSED and its property file 6 PASSED (32.18).
  - **SESSION 13 -- ROUND 3b, Frontend CI run 43620027327 at `59610a9`, measured.** R1 to R10
    stood, and R11 and R12 were added (comment 6881277614); the outcome in comment 6882507000.
    - `e2e-harness`: 26 of 26 in all five legs (jobs 132524606461, 132524606479,
      132524606497, 132524606552 and 132524606527), both Req 10.1 tests included.
      `storybook-a11y` (job 132523409463): 48 of 48. `e2e-visual` (job 132524606444): 3 of 3.
    - `effectiveness-ratchet` (job 132525738660) is ADR-059's run A. It read "Arrival: PROVEN
      -- legs 1..5 at f9c3395..." and "Agreement: every leg reports identical steps,
      errorRate, row seeds, row harness versions and interruptionPrecision", wrote the
      candidate, and was red on exactly `[one-run-format]`.
    - The candidate artifact: 4876 bytes, sha256
      `d62fef6e65c370d76e5bde84607091e1c7ee37938c05a98ff97be56be40569f0`, schemaVersion 2,
      legCount 5. MAD_b is above 0 on all five rows (10.9, 6.2, 22.1, 0.7 and 0.2 ms), so
      AK1, AK2 and AK4 held.
    - `e2e` (job 132524606458): 7 failed, 16 passed, 8 skipped.
      - Mobile-reality's Mission Control LCP read 3168 ms, then 2988 ms on its retry, against
        2500 (finding 114). `9c53859`'s diagnostic names the LCP element: the h1 "Mission
        Control", size 12505. Inferred: like run A, this job ran on a 2-vCPU private runner
        (finding 141), so these two samples are not comparable with rounds 1 and 2's.
      - Smoke `/`, `/markets`, `/cockpit`, `/twin`, `/decisions` and `/audit` failed axe
        (findings 137 to 139). The other five routes passed. Their repair is round 4 (32.20).
    - Stryker (job 132524291384) was cancelled at 60 minutes again. `fe-invariants` was
      skipped.
    - Held: R1 to R5, R7, R8, R10 and R11. **MISS: R6**: 6 of 11 smoke routes red, where 11 of
      11 were predicted green. **MISS: R9's Stryker part and R12**, one event.
    - Measured locally by the executor: the repaired checker over this run's five records reads
      67 invariants `attested`, 5 `out_of_suite`, and FE-INV-010, FE-INV-011 and FE-INV-068
      `violated`. FE-INV-011 and FE-INV-068 each passed and failed, finding 132's shape.
  - **SESSION 13 -- RUN B, Frontend CI run 43628798777 at `fb6340e`, measured.** Predictions
    AK3, B1 and B2 in comment 6882507000.
    - `effectiveness-ratchet` (job 132552277956) `success`. It read "Ratchet: PASS -- no job's
      steps, error-rate or median latency and no Interruption_Precision regressed beyond
      tolerance" and "Baseline: ACCEPTED -- 5 rows measured by 5 legs at commit f9c3395...".
    - Every row held, and each fresh median (med_f) fell below the baseline's (med_b). In ms,
      med_b -> med_f, with the allowance in parentheses:
      - resolve-escalation 182.20 -> 75.80 (48.48)
      - identify-degraded-agent 131.30 -> 68.50 (27.58)
      - reconstruct-decision-rationale 93.40 -> 57.50 (98.30)
      - adjust-steering-safely 5.10 -> 4.00 (3.11)
      - catch-disruption 3.70 -> 2.50 (0.89)
    - It read "The noise term is live (MAD_b > 0) on 5 of 5 row(s)."
    - AK3's precondition held: the baseline is the only file under `frontend/` that differs
      between run A's merge commit, `f9c3395`, and run B's, `cd7f876`, and `main` stayed at
      `d4f985c`.
    - **AK3 held as stated, and so did B1.** B2 held as far as read: `e2e` failed again on the
      same LCP and smoke defects (job 132551412689), and every other finished job passed.
    - What AK3's hold shows is narrower than ADR-059 designed, because runs A and B ran on
      different runner classes (finding 141).
  - **FINDING 124 (measured locally, on round 1's records). Finding 90's repair would have
    turned FE-INV-010's hollow listing into a false pass.**
    - FE-INV-010 (Web Vitals budgets) listed `smoke.spec.ts`, which asserts no vital. While
      finding 90 hid top-level specs, the listing read `not_executed`.
    - The repaired checker, run locally on Frontend CI run 41334119693's own records, would
      have read FE-INV-010 `attested` from smoke's 11 passing axe tests.
    - Repair `50deebc` (32.4): FE-INV-010 lists `mobile-reality.spec.ts`, the spec that
      asserts the budgets, and states its scope; on the same records it reads `violated`.
    - So a repair that lets a checker see more must re-read every listing it newly sees.
      FE-INV-011, attested from the same smoke matrix, is read in 32.5.
    - What would make it wrong: a vital asserted in `smoke.spec.ts`. None is (read).
  - **FINDING 125 (measured). FE-INV-014 was false as written, and nothing could fail on it.**
    - The size step's check named "gzip" measured brotli, its glob matched two chunks (the
      entry and a lazy one), and its `|| true` meant no reading could fail the job (read in
      the step's comment).
    - The eager JS set `dist/index.html` loads before the app renders read 211.5 KiB gzip on
      zod 3 builds (finding 114) and 226.5 KiB on zod 4 (build job 124930603601), both above
      the 180 KB FE-INV-014 named for "the entry route".
    - Repair `50deebc` (32.7): the claim is the entry chunk's, gzipped at level 9, read from a
      name only the entry chunk carries, and the step is blocking. The eager set is disclosed
      in FE-INV-014's description and bounded by nothing; whether to bound it is not decided
      here, and it bears on decision (e).
    - What would make it wrong: the old step printing "gzipped", or its glob matching one
      file.
  - **FINDING 126 (read). Zod 4 would file a CSP report on every page load.**
    - zod 4.6.7 probes `new Function("")` when it builds its first object schema, to decide
      whether it may compile a fast parser. `frontend/nginx.conf` serves `script-src 'self'`
      with a `report-uri`, so the refused probe files one report per load and buries a real
      violation.
    - Repair `f167098`: `frontend/src/lib/zod-config.ts` sets `jitless: true` and is imported
      first by `src/main.tsx` and `src/test/setup.ts`, so no probe runs, and vitest parses as
      production does.
    - No CI job serves the production CSP, so no check observes the report either way
      (inferred: `e2e` runs `pnpm preview`).
    - What would make it wrong: a `securitypolicyviolation` for `new Function` on a production
      page load with the config in place, or a schema module evaluated before `zod-config.ts`.
  - **FINDING 128 (read). The spatial surfaces' error and loading states were not the
    Universal_States Req 10.3 and 10.4 name.**
    - `SupplyNetworkGraph` caught Sigma's WebGL failure and left a blank canvas, so its
      `SpatialErrorBoundary` never saw the failure (Req 10.3).
    - LivingMap's and TwinLab's Suspense fallbacks were bare `aria-busy` skeletons, not the
      loading Universal_State (Req 10.4).
    - Neither state ran in CI: the spatial spec skipped there (FE-INV-063 read `skipped_only`
      on round 1's records).
    - Repaired in `1928306` (32.12).
    - What would make it wrong: Sigma reporting its WebGL failure through a path the boundary
      sees, which the code read does not show.
  - **FINDING 129 (measured; mechanism read; the Chromium step inferred). A reseed makes MSW's
    service worker unregister itself, and the floating `update()` rejection fails Req 10.1.**
    - Measured: `e2e-harness` leg 1 (job 124964207288) failed 2 tests and passed 24. Its page
      error read "Failed to update a ServiceWorker for scope ('http://localhost:3001/') with
      script ('http://localhost:3001/mockServiceWorker.js'): Not found". All five legs of
      round 2 failed on Req 10.1.
    - The mechanism, read: `frontend/spec/effectiveness/harness.ts`'s `reseedWorker` stops the
      worker and starts a new one. `worker.stop()` posts `CLIENT_CLOSED`, and
      `frontend/public/mockServiceWorker.js` (msw 2.14.6) unregisters itself when no other
      client remains. The next `start()` reuses msw's singleton, and its `getWorkerInstance`
      calls `existingRegistration.update()` with no `await` and no `catch`.
    - Inferred: Chromium rejects an update of a registration that is uninstalling with "Not
      found", and that unhandled rejection is the page error. Also inferred: every reseed in
      every harness spec does this, and only Req 10.1's tests listen for `pageerror`, so only
      they fail.
    - Repair `d845b71` (32.15): the harness reseeds in place through `worker.resetHandlers`,
      which replaces the handler list msw resolves each later request against, so each page
      starts one worker and none is stopped. `worker-reseed.test.ts` drives three
      `seedScenario` calls against a worker double and fails on a stop or a second start
      (read: the commit's message).
    - What would make it wrong: Req 10.1 failing on the same page error after a reseed that
      leaves the registration installed. The rejection would then come from somewhere else.
  - **FINDING 130 (measured; read). Four story files judged their components on Storybook's
    built-in backgrounds, not on a SYNAPSE surface.**
    - Measured: two of round 2's `storybook-a11y` failures come from it. OutcomeBand
      `with-sla`: signal-warning `#f57400` on `#333333`, 4.44:1. DivergenceTrace `drifting`:
      signal-danger `#eb4441` on `#333333`, 3.27:1.
    - Read: `DivergenceTrace.stories.tsx:7`, `OutcomeBand.stories.tsx:13`,
      `ParetoParallel.stories.tsx:18` and `Pulse.stories.tsx:9` set the background `"dark"`
      (`#333333`), and `Pulse.stories.tsx:65` sets `"light"` (`#F8F8F8`). All four files are
      in `frontend/src/design-system/compounds/`. The default in
      `frontend/.storybook/preview.ts`, `"synapse-dark"`, names no defined value.
    - Repair `d3b9dd2` (32.16): `preview.ts` offers canvas, surface and surface-raised as token
      values, canvas the default, and a story naming anything else throws. Each re-surfaced
      story sits on the surface its component sits on in the product (read: the commit's
      message).
    - What would make it wrong: the two stories still failing once they render on a SYNAPSE
      surface. The cause would then be the tokens, not the background.
  - **FINDING 131 (measured; cause inferred). The CouncilStrip glyph prints every agent's
    abbreviation in one ink, and on the Pricing Oracle's fill that ink is below 4.5:1.**
    - Read: `frontend/src/design-system/compounds/CouncilStrip.tsx:184` prints each
      abbreviation in `ink-inverse`. The fill is `color-mix(in oklab, agent p%, neutral-mix)`.
    - Measured, on the Pricing Oracle's glyph at 9.6 px bold: `#020407` on `#5c6b96`, 3.9:1
      (the resting-healthy and interactive stories); on `#4f64ab`, 3.65:1 (degraded); and on
      `#5f6d8f`, 3.97:1 (unknown).
    - Inferred cause: ADR-048's re-hue made pricing-oracle (oklch L 0.5) the only agent darker
      than the neutral mix (L 0.55), and the single ink predates the re-hue.
    - Repair `d3b9dd2` (32.16): `glyphInk` picks the ink token with the higher contrast against
      the cell's own fill, computed from the frozen tokens, never from an agent name.
      `mix-blend-luminosity` goes: axe measured the token, which the blend never painted
      (read: the commit's message).
    - Computed, in the light theme (the same message): no ink token clears 4.5:1 for 30 of 56
      (agent, share) cells. A token decision for the operator, and unrepaired.
    - What would make it wrong: another agent's fill below 4.5:1 against `ink-inverse`. The
      cause would then be wider than the re-hue.
  - **FINDING 132 (read). The FE-INV checker attests an invariant when one attributable test
    passed, even if another attributable test failed.**
    - Read in PR #89's worktree copy, `frontend/spec/check_fe_invariants.py:803-807`:
      `classify` tests `elif attesting:` (line 803) before `elif failed:` (line 806). So one
      passing attributable test returns `attested` whatever else failed, and `violated` is
      reached only when none passed. `evaluate_reports` fails an invariant on its
      classification alone (line 1183). Only a failure inside one of the five declared console
      property files fails the gate by another rule (its docstring's rule 6).
    - The module's own vocabulary disagrees with that order: line 133 defines `violated` as
      "attributable assertions ran and at least one failed".
    - The property pins the same rule, so it cannot catch it:
      `tests/verify/test_fe_invariant_attestation_property.py:916-918` asserts `attested` is
      "enforced and any attributable case passed".
    - The same order is in the main checkout's copy (`classify`, lines 687-691, on
      `fix/consensus-reads-request`, which carries `main` at `d4f985c`), so it predates
      finding 90's repair. Read in that working copy; that `main`'s own blob is identical is
      inferred.
    - Consequence, inferred: `fe-invariants` runs only after every job it needs has passed,
      so the failure that reaches it is one that did not fail its job. An example is a
      Playwright test that failed and then passed on a retry, which `_collapse_playwright_spec`
      reads as `failed` (line 463). Its invariant still reads `attested` if another
      attributable test passed. No run record has been read for such a case.
    - Reported by agents U2 and U3 in session 13; confirmed here by reading the code.
    - Repair `acc7f6e` (32.18): `classify` tests a failure first, its detail states every
      count, and a Playwright case that failed and then passed on its CI retry (`flaky`) is a
      failure (read: the commit's message).
    - What would make it wrong: a caller that refuses `attested` while `failed` is non-empty.
      None is in this module (read: `evaluate_reports` above).
  - **FINDING 133 (measured; read). ProposalConstellation drew agent tokens as text.**
    - Measured: the Pricing Oracle's token text read 3.15:1 on the dark canvas and 2.97:1 on
      the dark surface.
    - Read: a dimmed node, at opacity 0.28, stayed an enabled control.
    - Repair `bb2d4ac` (32.17): ink text, a token-dimmed placeholder, and a disabled node for
      a proposal not yet revealed.
    - What would make it wrong: the constellation's text failing contrast once it draws ink.
      The cause would then lie outside the token-as-text choice.
  - **FINDING 134 (measured, computed from `tokens.css`). Each tinted Badge tone drew its own
    colour as text.**
    - 36 of 81 tone x theme x surface pairings were at or below 4.5:1, among them TierBadge
      Tier 3 at 4.08:1 and Tier 4 at 2.60:1 on the dark canvas.
    - Round 2 had left these `incomplete`, because the gradient sat behind the tint.
    - Repair `bb2d4ac` (32.17): `text-ink` on every tinted tone, all 81 pairings above 4.5:1.
      The tier tints keep their order in lightness (ADR-025's orthogonal encoding).
    - What would make it wrong: any of the 81 pairings below 4.5:1 with `text-ink`, computed
      from `tokens.css`.
  - **FINDING 135 (measured). GitHub moved `ubuntu-latest` to ubuntu-26.04 (image
    ubuntu26/20261111.196), where Playwright 1.60.0 refuses to install Chromium.**
    - The error: "Playwright does not support chromium on ubuntu26.04-x64".
    - Every Playwright job of round 3 failed at its install step (ROUND 3 above). Round 2 ran
      on ubuntu-24.04.
    - Repair `59610a9` (32.19): every `frontend.yml` job, and `integration.yml`'s
      Real_Stack_Run, pinned to ubuntu-24.04. Rejected: upgrading Playwright, which would move
      the rendering under the visual baselines in the same change (read: the commit's message).
    - What would make it wrong: a Playwright install step failing on ubuntu-24.04. The cause
      would then not be the image.
  - **FINDING 136 (measured; one cause inferred). The repository went private, which first
    slowed CI and then stopped it.**
    - `gh api` read `private: true` on 2026-11-14; the repository's `updated_at` was
      2026-11-13T17:07Z.
    - Stryker was cancelled at its 60-minute timeout in rounds 3 and 3b (jobs 132389746660 and
      132524291384). Round 2's Stryker finished in 38 minutes (job 124963864777).
    - Fast shard 2/4 took 27.7 minutes in round 3b, against 17.9 in round 2.
    - At 17:42:20Z on 2026-11-14 GitHub refused to start CI job 132531211367: "The job was not
      started because recent account payments have failed or your spending limit needs to be
      increased".
    - The timing API read 0 billable ms for every run read.
    - Inferred: private repositories get 2-vCPU standard runners against 4 for public ones
      (`CLAUDE.md` E-DQP-09), which accounts for the timeouts.
    - Resolved by the operator, who made the repository public again on 2026-11-14 and said it
      stays public.
    - What would make it wrong: a Stryker timeout on a public runner.
  - **FINDING 137 (measured; its source read). The Shell's attention chip draws its severity
    colour as text on its own tint.**
    - Danger text `#eb4441` on `#2d1a1e` reads 4.25:1 on smoke `/`, `/markets`, `/cockpit` and
      `/twin` (round 3b, `e2e` job 132524606458).
    - Source: `frontend/src/design-system/compounds/AttentionBeacon.tsx:14-18`
      (`SEVERITY_TONE`) and `:46` (the all-clear chip). It is finding 134's class in a second
      component.
    - What would make it wrong: `color-contrast` still failing on those four routes once the
      chip draws ink. The failing node would then be another.
  - **FINDING 138 (measured; read). MapLibre's zoom buttons are interactive children of the
    map's `role="img"` container, so axe reports `nested-interactive` on `/`.**
    - Source: `frontend/src/visualization/maplibre/CityMap.tsx:51` (`addControl`) and `:72`
      (the role).
    - What would make it wrong: `nested-interactive` on `/` once the zoom buttons sit outside
      the `role="img"` element.
  - **FINDING 139 (measured; read). The Decision Theater and Audit Vault tables scroll inside a
    container that holds nothing focusable in their empty state, so a keyboard user cannot
    scroll them.**
    - axe reports `scrollable-region-focusable` on `/decisions` and `/audit`.
    - Source: `frontend/src/surfaces/decision-theater/DecisionTheater.tsx:101` and
      `frontend/src/surfaces/audit-vault/AuditVault.tsx:127`.
    - What would make it wrong: `scrollable-region-focusable` on either route once the
      container can take focus in its empty state.
  - **Findings 137 to 139 share one origin.** All three came out of the smoke matrix's first run
    that judged each route's own surface: finding 91's repair, `92bc954` (32.5). Their repair
    is round 4 (32.20).
  - **FINDING 140 (computed; read). No gate judges signal-coloured text in the light theme.**
    - Computed by the executor with a git-ignored local script, .tmp/s13/u10_contrast.py: on
      every light surface, light `signal-warning` text reads 3.46:1 to 3.75:1, and dark
      `signal-danger` on surface-raised reads 4.43:1.
    - Read: INV-CLR-002's pairs omit them, and the smoke and Storybook runs judge the dark
      theme only.
    - A token decision for the operator. Unrepaired.
    - What would make it wrong: those pairs at 4.5:1 or above when recomputed from
      `tokens.css`, or a gate that already judges them.
  - **FINDING 141 (measured; cause inferred). The A/A pair measured a change of runner class,
    not same-environment noise.**
    - Run A ran on a 2-vCPU private runner, before 18:33Z on 2026-11-14. Run B ran on a 4-vCPU
      public one, after the operator made the repository public (finding 136).
    - Every fresh median read 22% to 58% below the baseline's (RUN B above).
    - So AK3's hold is weaker evidence than ADR-059 designed: it shows no false regression when
      the environment got faster, and nothing about same-class noise. A baseline from the
      slower class also cannot see a regression smaller than the speed-up.
    - The repair: commit run B's candidate unedited (run B's report says the baseline may be
      advanced, Req 4.5), so run C, the next run of that head, is the A/A on one runner class
      (32.21).
    - What would make it wrong: run C naming a regression on one runner class, which would mean
      the band does not absorb same-code noise.
  - **PROCESS (measured; not a numbered finding).** B13's U16 dispatch was reported cancelled,
    yet it went on writing files hours later. Its files were created at 14:29 and 14:42, after
    the executor had measured "only `__init__.py`" at 08:34, so B14's resume note was wrong.
    Lesson: measure an agent's partial work immediately before re-dispatching it, never from
    an older reading.
  - _Requirements: -- (operator-commissioned, S13.2=a; the owners' requirements are named in
    findings 88, 90 and 105)_

  - [x] 32.1 The Console parses with zod 4.6.7, and `audit-supply` passes (finding 105)
    - discharge: frontend.yml::audit-supply (the advisory) and frontend.yml::quality (the
      port's unit and property tests). Two subjects; both must report.
    - **DISCHARGED, session 13: Frontend CI run 41334119693 (sha `4efa397`), `audit-supply` job
      124930198511 and `quality` job 124930198590 `success`.** `spec-typecheck` (124930198562)
      and `contract-fidelity` (124930603604) were green in the same run.
    - `audit-supply` installs with `--frozen-lockfile=false` (read in `frontend.yml`), so at
      `4efa397` it judged the resolve of `package.json`. The committed lockfile is Lockfile
      Regeneration run 41334142786's artifact, committed unedited as `ab88ee2`; that run read
      `success`.
    - The price, measured on the same run's `build` (job 124930603601): zod's chunk is 26.2 KiB
      gzip, against 12.4 under zod 3, and the eager JS set is 226.5 KiB.
    - Files: `frontend/package.json`, `frontend/pnpm-lock.yaml`, the schemas under
      `frontend/src/domain/` and `frontend/src/transport/`, `frontend/src/lib/zod-config.ts`
      (new), `frontend/spec/contract-fidelity/introspect.ts`,
      `frontend/spec/contract-fidelity/run.ts`
    - Demo: `pnpm audit --audit-level=high --prod` refusing GHSA-mrhx-c7xc-m3w5 again, or the
      contract-fidelity job naming a field that a ported schema stopped declaring.
    - _Requirements: -- (finding 105; S13.2=a)_

  - [x] 32.2 A prototype-named key is held to the safe outcome on every seed (finding 120)
    - discharge: frontend.yml::mutation (Stryker's dry run, which re-runs vitest under a fresh
      fast-check seed) and frontend.yml::quality
    - **DISCHARGED, session 13: Frontend CI run 41334119693 (sha `4efa397`), Stryker job
      124930603555 `success` (score 61.94, break 50) and `quality` job 124930198590
      `success`.**
    - The repair (`f167098`, read in the diff). zod 4.6.7 does not copy an undeclared own
      `__proto__` into its output, so for that key alone the property asserts that the parsed
      payload's prototype is still `Object.prototype`; `constructor` and `prototype` keep the
      round trip. Explicit cases meet all three names on every run.
    - What the green shows, and what it does not. The explicit cases make the key that failed
      at P5 (seed 931787931) and on PR #85 (seed -786450339) a fixed test in every vitest run.
      The random clause still depends on its seed: one green dry run is one draw, and shows
      that draw found no counterexample, not that none exists (engineering-learnings lesson
      17).
    - Files: `frontend/src/transport/__tests__/schema-boundary.property.test.ts`
    - Demo: a parser that lets a payload key set the prototype fails the explicit `__proto__`
      case on every run, whatever the seed.
    - _Requirements: -- (finding 120)_

  - [ ] 32.3 The FE-INV checker reads Playwright paths against the record's rootDir (finding 90)
    - discharge: frontend.yml::fe-invariants (the checker over real run records) and
      ci.yml::uplift-verify fast shard 3/4 (tests/verify a-o: the checker's two test files)
    - last-checked: run 43620027327 (Frontend CI, sha 59610a9) -- `fe-invariants` skipped,
      because `e2e` failed (findings 114 and 137 to 139). The ci.yml subject is green: SYNAPSE
      CI run 43575491280 (sha 9c53859), fast shard 3/4 job 132388688606 `success`, with
      `test_fe_invariant_attestation.py` 38 PASSED and its property file 6 PASSED.
    - **AUTHORED, SESSION 13 (`eeff96f`).** Each Playwright `file` is resolved against the
      record's `config.rootDir` before it is compared, and a record without a usable `rootDir`
      is refused. Measured locally: 36 passed at `dev`, the property 5 of 5 at `ci`, and a
      mutation that removes the resolution KILLED.
    - Unread in CI: `fe-invariants` was skipped in rounds 1 to 3b (parent 32's barrier).
    - Not touched by this repair: finding 132, in the same checker, repaired in `acc7f6e`
      (32.18).
    - Files: `frontend/spec/check_fe_invariants.py`,
      `tests/verify/test_fe_invariant_attestation.py`,
      `tests/verify/test_fe_invariant_attestation_property.py`
    - Demo: a top-level spec reading `not_executed` while its tests ran, as six invariants did
      on run 38293903740.
    - _Requirements: -- (finding 90; purpose-achievement-audit R8.7)_

  - [ ] 32.4 FE-INV-010 lists the spec that asserts its budget, and states its scope (finding 124)
    - discharge: frontend.yml::fe-invariants
    - last-checked: run 43620027327 (Frontend CI, sha 59610a9) -- `fe-invariants` skipped,
      because `e2e` failed. Over that run's records the repaired checker reads FE-INV-010
      `violated` (measured locally by the executor), as mobile-reality failed its LCP budget.
    - **AUTHORED, SESSION 13 (`50deebc`).** FE-INV-010 lists `mobile-reality.spec.ts` and
      states what it covers: Mission Control (`/`) only, with the other four key surfaces,
      `/cockpit` among them, at `test.fixme`. On round 1's records it reads `violated`
      (local), because mobile-reality failed its LCP budget there.
    - Files: `frontend/spec/fe_invariants.yaml`
    - Demo: FE-INV-010 reading `attested` from a spec that asserts no Web Vital, as it would
      have from smoke's eleven axe tests.
    - _Requirements: -- (finding 124)_

  - [ ] 32.5 FE-INV-011 is attested from the smoke matrix, and what that covers is stated
    - discharge: frontend.yml::fe-invariants
    - last-checked: run 43620027327 (Frontend CI, sha 59610a9) -- `fe-invariants` skipped,
      because `e2e` failed. Over that run's records the repaired checker reads FE-INV-011
      `violated` (measured locally by the executor): 5 smoke routes passed axe and 6 failed
      (findings 137 to 139), finding 132's shape.
    - **Read locally, on round 1's records:** the repaired checker attests FE-INV-011 from
      `smoke.spec.ts`'s passing axe tests.
    - What that proves: finding 90's mechanism no longer hides a top-level spec, on records a
      real CI run wrote.
    - What it does not prove: FE-INV-011's claim, zero axe violations on every route. Finding
      91 (read; inferred from code) found that `smoke.spec.ts` seeds no session, so under
      `pnpm preview` its routes may all end at `/login`. When this was written the spec was
      unchanged since then (`git log`, read), and that reading predated ADR-057's boot path.
      So this attestation may have finding 124's shape: a listing that attests what it never
      exercised. Finding 91 has since been re-read against ADR-057 (its dated correction).
    - **AUTHORED, SESSION 13 (`92bc954`), finding 91's repair.** Each smoke test seeds a
      reloaded admin session and emulates reduced motion. Before axe it asserts the surface's
      own h1 inside `<main>`, the path, and no splash; after axe, the h1 again. FE-INV-011's
      title and description state the scope: eleven routes, one access state, no backend, and
      axe's WCAG 2.0 A and AA rules (read: the commit's message). Its first run is round 3b.
    - Files: `frontend/tests/e2e/smoke.spec.ts`, `frontend/spec/fe_invariants.yaml`
    - Demo: the e2e job's Playwright report showing the smoke matrix's routes ending at
      `/login`, or `fe-invariants` reading FE-INV-011 as anything but `attested`.
    - _Requirements: -- (findings 90 and 91)_

  - [ ] 32.6 FE-INV-013 gets an enforcer: user-visible copy comes from the English catalog
    - discharge: frontend.yml::fe-invariants
    - last-checked: run 43620027327 (Frontend CI, sha 59610a9) -- `fe-invariants` skipped,
      because `e2e` failed. The enforcer's suite passed in round 3's `quality` (run
      43575491177, job 132388688057): `english-only.test.tsx` 8 passed.
    - **Not committed when registered** (read: `d4f985c...50deebc` changes no FE-INV-013 line).
      Uncommitted work was in the worktree when this was written (`git status`: a new
      `frontend/src/i18n/__tests__/`), not read here. Its registry entry names the registry
      gate itself as its test (`infrastructure/quality/fe-invariant-attestation.yaml`, read).
      The enforcer landed in `5715cb0` (below), so the `discharge:` line stays.
    - **AUTHORED, SESSION 13 (`5715cb0`).** `english-only.test.tsx` (8 tests) holds
      user-visible copy to the English catalog. The registry description says what the suite
      observes and what it does not, and the attestation's "deliberately not listed" block is
      now empty (read: the commit's message).
    - Files: `frontend/src/i18n/__tests__/english-only.test.tsx` (new),
      `frontend/spec/fe_invariants.yaml`, `infrastructure/quality/fe-invariant-attestation.yaml`
    - Demo: a user-visible string rendered from a component literal, not the catalog, that
      the enforcer lets through.
    - _Requirements: -- (FE-INV-013; S13.2=a)_

  - [ ] 32.7 FE-INV-014 is true as written, and the build job enforces it (finding 125)
    - discharge: frontend.yml::build ("Entry chunk <= 180 KB and react-vendor <= 70 KB,
      gzipped (FE-INV-014)") and frontend.yml::fe-invariants
    - last-checked: run 43620027327 (Frontend CI, sha 59610a9) -- the `build` subject green,
      as in round 3 (R3 held); `fe-invariants` skipped, because `e2e` failed.
    - previously: last-checked run 41344870270 (Frontend CI, sha 50deebc) -- the `build`
      subject green: job 124963864767 `success`, its size step reading the entry chunk at
      125.39 kB gzip against 180 kB and react-vendor at 67.76 kB against 70 kB. The eager set,
      from `check-entry-preloads`: entry 122.7 KiB, react-vendor 66.3, zod 26.2, query 10.4 and
      runtime 1.1, gzip. The `fe-invariants` subject was skipped (job 124966014014).
    - **AUTHORED, SESSION 13 (`50deebc`).** size-limit gzips at level 9 (`gzip: true`), runs no
      browser (`running: false`) and reads `dist/assets/entry-*.js`, a name `vite.config.ts`'s
      `entryFileNames` gives the entry chunk alone. The step has no `|| true` and is declared
      blocking, and FE-INV-014 is an `out_of_suite` entry enforced by `build`.
    - Files: `frontend/package.json`, `frontend/vite.config.ts`,
      `.github/workflows/frontend.yml`, `infrastructure/quality/blocking-steps.yaml`,
      `infrastructure/quality/fe-invariant-attestation.yaml`,
      `frontend/spec/fe_invariants.yaml`
    - Demo: the step printing "brotlied", a pattern that matches no file (size-limit then
      exits 1), or an entry chunk above 180,000 B gzip.
    - _Requirements: -- (FE-INV-014; finding 125)_

  - [ ] 32.8 FE-INV-020 is observed: the map loads its archive and nothing off the app's origin
    - discharge: frontend.yml::e2e-harness (`map-tile-egress.spec.ts` is in the harness set)
      and frontend.yml::fe-invariants
    - last-checked: run 43620027327 (Frontend CI, sha 59610a9) -- `e2e-harness` 26 of 26 in
      all five legs, `map-tile-egress.spec.ts` among them; `fe-invariants` skipped, because
      `e2e` failed.
    - previously: last-checked run 41344870270 (Frontend CI, sha 50deebc) -- `e2e-harness`
      failed in all five legs (finding 129); in leg 1 (job 124964207288),
      `map-tile-egress.spec.ts` passed. `fe-invariants` was skipped (job 124966014014).
    - **AUTHORED, SESSION 13 (`1928306`).** The spec records every request and socket while
      Mission Control's map loads, and requires a request for the self-hosted archive.
    - Files: `frontend/tests/e2e/map-tile-egress.spec.ts` (new),
      `frontend/playwright.config.ts`, `frontend/spec/fe_invariants.yaml`
    - Demo: a request or socket to an origin other than the app's; or no request for
      `/tiles/india.pmtiles` at all, which the spec's non-vacuity clause refuses.
    - _Requirements: -- (FE-INV-020)_

  - [ ] 32.9 FE-INV-024 gets an enforcer: the map registers only self-hosted PMTiles sources
    - discharge: frontend.yml::fe-invariants
    - last-checked: run 43620027327 (Frontend CI, sha 59610a9) -- `fe-invariants` skipped,
      because `e2e` failed. The enforcer's suite passed in round 3's `quality` (run
      43575491177, job 132388688057): `pmtiles-only.test.tsx` 5 passed.
    - **Not committed when registered.** Uncommitted work was in the worktree when this was
      written (`git status`: a new
      `frontend/src/visualization/maplibre/__tests__/pmtiles-only.test.tsx`), not read here.
      FE-INV-024's committed `tests:` names only `frontend.yml`, which names no job
      (`infrastructure/quality/fe-invariant-attestation.yaml`, read). `map-tile-egress.spec.ts`
      observes requests, not what the style registers, so it does not attest FE-INV-024 as
      written. The enforcer landed in `5715cb0` (below), so the `discharge:` line stays.
    - **AUTHORED, SESSION 13 (`5715cb0`).** `pmtiles-only.test.tsx` (5 tests) holds the map to
      self-hosted PMTiles sources, discloses the off-origin glyph URL, and fails if a symbol
      layer appears. The registry description says what the suite observes and what it does
      not (read: the commit's message).
    - Files: `frontend/src/visualization/maplibre/__tests__/pmtiles-only.test.tsx` (new),
      `frontend/spec/fe_invariants.yaml`, `infrastructure/quality/fe-invariant-attestation.yaml`
    - Demo: a remote tile source registered in the map style that the enforcer lets through.
    - _Requirements: -- (FE-INV-024; S13.2=a)_

  - [ ] 32.10 FE-INV-031 is enforced: every Storybook story has zero axe violations on its root
    - discharge: frontend.yml::storybook-a11y and frontend.yml::fe-invariants
    - last-checked: run 43620027327 (Frontend CI, sha 59610a9) -- `storybook-a11y` (job
      132523409463) 48 of 48; `fe-invariants` skipped, because `e2e` failed.
    - previously: last-checked run 41344870270 (Frontend CI, sha 50deebc) -- `storybook-a11y`
      (job 124962437723) failed on its first run: 6 of 48 stories, every violation
      `color-contrast` (findings 130 and 131). `fe-invariants` was skipped (job
      124966014014).
    - **AUTHORED, SESSION 13 (`50deebc`).** The `storybook-a11y` job runs
      `@storybook/test-runner` over the static Storybook build with an axe check in
      `postVisit`, and `fe-invariants` attests from its Jest record. It had never run when
      this was authored.
    - Not claimed, as the registry entry says: that axe judged every node. A check axe cannot
      decide is printed per story as `incomplete` and does not fail it.
    - Files: `frontend/.storybook/test-runner.ts` (new), `.github/workflows/frontend.yml`,
      `infrastructure/quality/blocking-steps.yaml`,
      `infrastructure/quality/fe-invariant-attestation.yaml`,
      `frontend/spec/fe_invariants.yaml`
    - Demo: a story with an axe violation and the job green; or a story whose root rendered
      nothing, which the hook refuses.
    - _Requirements: -- (FE-INV-031)_

  - [ ] 32.11 FE-INV-063 runs in CI: the spatial specs, under software WebGL, with no skip
    - discharge: frontend.yml::e2e-harness (`spatial-visualization.spec.ts`) and
      frontend.yml::fe-invariants
    - last-checked: run 43620027327 (Frontend CI, sha 59610a9) -- `e2e-harness` 26 of 26 in
      all five legs, the spatial spec's tests among them, Req 10.1's included; `fe-invariants`
      skipped, because `e2e` failed.
    - previously: last-checked run 41344870270 (Frontend CI, sha 50deebc) -- `e2e-harness`
      failed in all five legs (finding 129). In leg 1 (job 124964207288) the spatial spec's Req
      10.2 to 10.4 tests passed and its Req 10.1 tests failed. `fe-invariants` was skipped (job
      124966014014).
    - **AUTHORED, SESSION 13 (`1928306`).** The harness's Chromium project launches with
      `--use-gl=angle`, `--use-angle=swiftshader-webgl` and `--enable-unsafe-swiftshader`, and
      the spec carries no skip. On round 1's records FE-INV-063 read `skipped_only`.
    - Files: `frontend/playwright.harness.config.ts`,
      `frontend/tests/e2e/spatial-visualization.spec.ts`
    - Demo: any spatial test skipped in CI, or FE-INV-063 reading `skipped_only` again.
    - _Requirements: -- (FE-INV-063)_

  - [x] 32.12 The spatial surfaces show the error and loading Universal_States (finding 128)
    - discharge: frontend.yml::e2e-harness (the spatial spec's Req 10.3 and 10.4 tests)
    - **DISCHARGED, session 13: Frontend CI run 43620027327 (sha `59610a9`), `e2e-harness` 26
      of 26 in all five legs (jobs 132524606461, 132524606479, 132524606497, 132524606552 and
      132524606527), the spatial spec's Req 10.3 and 10.4 tests among them.** R4 held (parent
      32's ROUND 3b).
    - previously: last-checked run 41344870270 (Frontend CI, sha 50deebc) -- in `e2e-harness`
      leg 1 (job 124964207288), the Req 10.3 and 10.4 tests passed on both surfaces, the living
      map (`/`) and the supply-network graph (`/twin`). The job's conclusion was `failure` in
      all five legs (finding 129).
    - **AUTHORED, SESSION 13 (`1928306`).** `SupplyNetworkGraph` no longer swallows a WebGL
      failure, and LivingMap's and TwinLab's Suspense fallbacks render the loading
      Universal_State.
    - Files: `frontend/src/surfaces/twin-lab/SupplyNetworkGraph.tsx`,
      `frontend/src/surfaces/mission-control/LivingMap.tsx`,
      `frontend/src/surfaces/twin-lab/TwinLab.tsx`
    - Demo: a forced WebGL failure leaving a blank canvas with no error block; or a bare
      `aria-busy` placeholder visible while no loading Universal_State is.
    - _Requirements: -- (finding 128)_

  - [x] 32.13 The effectiveness ratchet judges latency by the median of five legs (ADR-059)
    - discharge: frontend.yml::effectiveness-ratchet (run A of ADR-059's A/A) and
      frontend.yml::quality (the ratchet's property files)
    - **DISCHARGED, session 13: both subjects reported.** Frontend CI run 43620027327 (sha
      `59610a9`), `effectiveness-ratchet` job 132525738660, ADR-059's run A: arrival PROVEN for
      legs 1 to 5 at `f9c3395`, every leg in agreement, the candidate written, and red on
      exactly `[one-run-format]`, by design (finding 88), as R8 predicted. Frontend CI run
      43575491177 (sha `9c53859`), `quality` job 132388688057 `success`, its vitest record 849
      of 849 passed. AK1, AK2 and AK4 held (parent 32's ROUND 3b).
    - previously: last-checked run 41344870270 (Frontend CI, sha 50deebc) --
      `effectiveness-ratchet` was skipped (job 124966013843). It needs `e2e-harness` (read in
      `frontend.yml`), which failed in all five legs (finding 129), so run A had not happened.
      The `quality` subject was green (job 124962437820).
    - **AUTHORED, SESSION 13 (`50deebc`).** `e2e-harness` runs five legs, each sealing its
      scorecard; the ratchet proves the five arrived from one commit and one harness, pools
      them and judges latency on medians. The rule, its constants and the A/A's predictions
      AK1 to AK4 are ADR-059's.
    - Decision (a) is answered by S13.2=a: `latencyPct` is not widened; the noise is met by
      k = 5.
    - Files: `frontend/src/lib/effectiveness-ratchet.ts`,
      `frontend/src/lib/effectiveness-baseline.ts`,
      `frontend/src/lib/effectiveness-scorecard.ts`,
      `frontend/spec/effectiveness/run-ratchet.ts`,
      `frontend/spec/effectiveness/scorecard-gate.ts`, `.github/workflows/frontend.yml`,
      `infrastructure/quality/blocking-steps.yaml`,
      `docs/adr/ADR-059-effectiveness-ratchet-judges-latency-by-the-median-of-five-legs.md` (new)
    - Demo: run A reporting an arrival or leg-agreement finding (AK1, AK2), or red on a
      finding its round-2 predictions (comment 6563164922) do not name.
    - _Requirements: -- (finding 88; purpose-achievement-audit R8.10)_

  - [x] 32.14 A median-of-five baseline committed unedited, then read with no regression (ADR-059)
    - discharge: frontend.yml::effectiveness-ratchet (run B, on the commit that carries run A's
      candidate unedited)
    - **DISCHARGED, session 13: Frontend CI run 43628798777 (sha `fb6340e`),
      `effectiveness-ratchet` job 132552277956 `success`: "Ratchet: PASS" and "Baseline:
      ACCEPTED", every row held, and MAD_b above 0 on 5 of 5 rows.** AK3 and B1 held (parent
      32's RUN B), so the Demo below did not fire.
    - **AUTHORED, SESSION 13 (`fb6340e`).** `scorecard.baseline.json` is run A's candidate
      artifact, byte for byte (its size and sha256 are in parent 32's ROUND 3b), and the commit
      changes no other file under `frontend/` (read: the commit's message).
    - What the hold shows is narrower than ADR-059 designed: runs A and B ran on different
      runner classes (finding 141), so 32.21 repeats the A/A on one class.
    - Files: `frontend/spec/effectiveness/scorecard.baseline.json` (run A's candidate, unedited)
    - Demo: run B naming a regressed row while nothing under `frontend/` but the baseline
      changed (AK3), or every committed row's MAD reading zero (AK4).
    - _Requirements: -- (finding 88)_

  - [x] 32.15 A reseed swaps the harness worker's fixtures and never stops it (finding 129)
    - discharge: frontend.yml::e2e-harness (Req 10.1's page-error tests, all five legs) and
      frontend.yml::quality (`worker-reseed.test.ts`)
    - **DISCHARGED, session 13: both subjects reported.** Frontend CI run 43620027327 (sha
      `59610a9`), `e2e-harness` 26 of 26 in all five legs, both Req 10.1 tests included (the
      jobs are in 32.12). Frontend CI run 43575491177 (sha `9c53859`), `quality` job
      132388688057 `success`, `worker-reseed.test.ts` 4 passed.
    - The repair is `d845b71` (finding 129's notes).
    - Files: `frontend/spec/effectiveness/harness.ts`,
      `frontend/spec/effectiveness/__tests__/worker-reseed.test.ts` (new)
    - Demo: a reseed that stops the worker or starts a second one, which
      `worker-reseed.test.ts` fails; or Req 10.1 failing on finding 129's page error again.
    - _Requirements: -- (finding 129)_

  - [x] 32.16 Stories sit on SYNAPSE surfaces, and CouncilStrip picks its ink (findings 130, 131)
    - discharge: frontend.yml::storybook-a11y (round 2's six failing stories among the 48) and
      frontend.yml::quality (the CouncilStrip and chromatics tests)
    - **DISCHARGED, session 13: both subjects reported.** Frontend CI run 43620027327 (sha
      `59610a9`), `storybook-a11y` job 132523409463, 48 of 48 stories. Frontend CI run
      43575491177 (sha `9c53859`), `quality` job 132388688057 `success`, CouncilStrip 13 and
      chromatics 33 passed.
    - The repair is `d3b9dd2` (the notes of findings 130 and 131). The light theme's 30 of 56
      cells with no ink token above 4.5:1 are not repaired (finding 131).
    - Files: `frontend/.storybook/preview.ts`,
      `frontend/src/design-system/compounds/DivergenceTrace.stories.tsx`,
      `frontend/src/design-system/compounds/OutcomeBand.stories.tsx`,
      `frontend/src/design-system/compounds/ParetoParallel.stories.tsx`,
      `frontend/src/design-system/compounds/Pulse.stories.tsx`,
      `frontend/src/design-system/compounds/CouncilStrip.tsx`, `frontend/src/lib/chromatics.ts`,
      `frontend/src/design-system/compounds/__tests__/CouncilStrip.test.tsx`,
      `frontend/src/lib/__tests__/chromatics.test.ts`
    - Demo: a story on a background other than the three token surfaces, which `preview.ts`
      throws on; or a dark-theme CouncilStrip glyph below 4.5:1 against its own fill.
    - _Requirements: -- (findings 130 and 131; FE-INV-031)_

  - [x] 32.17 Tinted Badges and constellation text draw ink, not a token colour (findings 133, 134)
    - discharge: frontend.yml::quality (the two contrast tests) and frontend.yml::storybook-a11y
    - **DISCHARGED, session 13: both subjects reported.** Frontend CI run 43575491177 (sha
      `9c53859`), `quality` job 132388688057 `success`, Badge.contrast 10 and
      ProposalConstellation.contrast 2 passed. Frontend CI run 43620027327 (sha `59610a9`),
      `storybook-a11y` job 132523409463, 48 of 48.
    - The repair is `bb2d4ac` (the notes of findings 133 and 134). `token-contrast.ts` reads
      `tokens.css` for both tests; it is a test oracle, kept apart from the shipped colour code
      (read: the commit's message).
    - Files: `frontend/src/design-system/primitives/Badge.tsx`,
      `frontend/src/design-system/compounds/ProposalConstellation.tsx`,
      `frontend/src/test/token-contrast.ts` (new),
      `frontend/src/design-system/primitives/__tests__/Badge.contrast.test.tsx` (new),
      `frontend/src/design-system/compounds/__tests__/ProposalConstellation.contrast.test.tsx` (new)
    - Demo: a tinted tone or a constellation label below 4.5:1 on a theme and surface the
      contrast tests compute; or a proposal not yet revealed that can still be selected.
    - _Requirements: -- (findings 133 and 134)_

  - [x] 32.18 One attributable failure makes an FE-INV invariant violated (finding 132)
    - discharge: ci.yml::uplift-verify fast shard 3/4 (tests/verify a-o: the checker's two test
      files)
    - **DISCHARGED, session 13: SYNAPSE CI run 43575491280 (sha `9c53859`), fast shard 3/4 job
      132388688606 `success`: `test_fe_invariant_attestation.py` 38 PASSED and
      `test_fe_invariant_attestation_property.py` 6 PASSED.**
    - The repair is `acc7f6e` (finding 132's notes). Measured locally by the executor (the
      commit's message): over round 1's records (Frontend CI run 41334119693) the repaired
      checker moves FE-INV-068 from `attested` to `violated`, because assistive-tech-flow
      passed 2 cases and mobile-reality failed 1 (finding 114's LCP). The checker at `50deebc`
      read it `attested`. The checker's tests: 44 pass at `dev`, and both properties at `ci`.
    - `fe-invariants` itself has not run on the repair: it was skipped in rounds 3 and 3b
      (32.3).
    - Files: `frontend/spec/check_fe_invariants.py`,
      `tests/verify/test_fe_invariant_attestation.py`,
      `tests/verify/test_fe_invariant_attestation_property.py`
    - Demo: FE-INV-068 reading `attested` on round 1's records again, or a Playwright case
      with status `flaky` counted as a pass.
    - _Requirements: -- (finding 132; purpose-achievement-audit R8.7)_

  - [x] 32.19 The frontend's runners are pinned to ubuntu-24.04 (finding 135)
    - discharge: frontend.yml::e2e-harness, e2e, e2e-visual and storybook-a11y (each job's
      Playwright install step)
    - **DISCHARGED, session 13: Frontend CI run 43620027327 (sha `59610a9`): every Playwright
      job passed its install step on ubuntu-24.04 (R11 held).** `integration.yml`'s
      Real_Stack_Run is pinned too, and is not read here.
    - The repair is `59610a9` (finding 135's notes).
    - Files: `.github/workflows/frontend.yml`, `.github/workflows/integration.yml`
    - Demo: a Playwright install step failing on the pinned image, or a frontend job back on
      `ubuntu-latest`.
    - _Requirements: -- (finding 135)_

  - [ ] 32.20 The attention chip, map controls and empty tables pass axe (findings 137 to 139)
    - discharge: frontend.yml::e2e (the smoke spec's 11 tests, read in its run record: the job
      also runs mobile-reality, whose LCP budget is finding 114's)
    - Round 4, in authoring when this was written; no commit yet.
      Round 4 has no commit: its edits sit uncommitted in the `frontend-gates` worktree (20
      changed or new paths, read 2026-11-18), so no Frontend CI run and no smoke results
      exist for it.
    - Files: the defect sites, `frontend/src/design-system/compounds/AttentionBeacon.tsx`,
      `frontend/src/visualization/maplibre/CityMap.tsx`,
      `frontend/src/surfaces/decision-theater/DecisionTheater.tsx` and
      `frontend/src/surfaces/audit-vault/AuditVault.tsx`. Round 4's own list is owed with its
      commit.
    - Demo: round 4's smoke spec naming any of findings 137 to 139's violations on its six
      routes, or a new violation on the other five.
    - _Requirements: -- (findings 137 to 139; FE-INV-011)_

  - [ ] 32.21 The baseline is measured on public runners, and the A/A repeated on one runner class
    - discharge: frontend.yml::effectiveness-ratchet (run C, the run of the commit that carries
      run B's candidate unedited)
    - Registered for finding 141: the effectiveness baseline becomes run B's candidate, measured
      on a public runner, and run C is the A/A on one runner class.
      The candidate commit is `9da8ceb`; run C is Frontend CI 43631919800 at `9da8ceb`, whose
      `effectiveness-ratchet` job 132562072978 reads `success` with all five harness legs
      green, the run red on `e2e` alone (read 2026-11-18). Whether run C meets the leaf's
      demo was not read.
    - Files: `frontend/spec/effectiveness/scorecard.baseline.json` (run B's candidate, unedited)
    - Demo: run C naming a regressed row while the baseline is the only file under `frontend/`
      that changed.
    - _Requirements: -- (findings 88 and 141; ADR-059)_

- [ ] 33. The gate defects owed from findings 53 and 119
  - **Registered in session 13 as owed work, under conflict X's resolution.** Session 12's
    `HANDOFF.md` listed them as owed work, not decisions; none is one of S13.1 to S13.3.
  - **No commit when registered (read).** The `fix/owed-gate-defects` worktree held no commit
    beyond `main` (`d4f985c`) when this was written. Uncommitted edits to `security.yml`,
    `uplift.yml`, `gate-mutations.yaml`, `uplift_truth.py` and `verify_claims.py` were in
    progress there (`git status`), not read here. Each leaf names the job that will judge it.
    Every leaf but 33.7 landed in PR #90 (below), so each keeps its `discharge:` line; 33.7 is
    deferred and carries none.
  - **PR #90, `fix/owed-gate-defects`, opened 2026-11-14, head `860c62e`:** `750cd36` (33.1),
    `8731115` (33.2), `9137c03` (33.3), `f36587b` (33.4), `ff7a32c` (33.5) and `860c62e`
    (33.6). Predictions S1 to S6 are in its body. Merging changes `main`, so it waits for the
    operator.
  - **SESSION 13 -- the runs at `860c62e`, measured.**
    - CI run 43575474162: quality-gates job 132388638604 `success`. Fast shard 4/4 job
      132388638632 `success`, 276 passed, of which the parity file 4, the registry-docstring
      file 7 and the property-inventory file 13 PASSED (read in its log). Fast shard 2/4 job
      132388638437 `success`, 396 passed, of which `test_uplift_admissibility_property.py` 39.
    - Truth Gates run 43575474166: truth-gates job 132388638242 and falsification-sweep job
      132388638525 `success`.
    - SYNAPSE Security Scan run 43575474224, dispatched on `fix/owed-gate-defects` at
      `860c62e` because the PR's path filter does not admit it: step 10, "No paid API imports
      (I-1)", `success`.
    - Read against the predictions: S1 to S3, S5 and S6 held, at the level of the jobs and the
      step above. S4, the G5 partition steps, is not recorded here.
  - **The rest of finding 119, for the record.** F-B4-1 is repaired with 31.7, and F-A3-2 and
    part of F-A3-1 in PR #87 (parent 31's notes). F-B3-2 and F-E-2 are 31.8. F-F-1, F-F-2 and
    F-Q1-4 have no leaf. Not recorded.
  - _Requirements: -- (owed defects; no requirement in this spec declares them)_

  - [x] 33.1 One I-1 deny-list in two workflows, and a test that holds them equal (finding 53)
    - discharge: ci.yml::uplift-verify fast shard 4/4 (the parity test), and
      security.yml::security ("No paid API imports (I-1)"), dispatched on the branch because
      the PR's path filter does not admit it
    - **DISCHARGED, session 13: both subjects reported.** SYNAPSE CI run 43575474162 (sha
      `860c62e`), fast shard 4/4 job 132388638632 `success`, the parity test's 4 PASSED (read
      in its log). SYNAPSE Security Scan run 43575474224 (`workflow_dispatch` on
      `fix/owed-gate-defects` at `860c62e`): step 10, "No paid API imports (I-1)", `success`.
    - `security.yml:98` greps three clients over `agents/ orchestrator/ packages/`, while
      `ci.yml:120` greps all four I-1 names over eight trees (read). The `security` job is
      path-filtered and filed `ineligible`, so the weaker list is the one that seldom runs.
    - **AUTHORED, SESSION 13 (`750cd36`).** Both greps now cover nine trees, because `uplift/`
      joined both. `ci.yml`'s comment had called its scope "EVERY Python source tree" while
      `uplift/` went unscanned. The parity test reads both steps with `workflow_shape_truth`'s
      own readers and fails naming both when either drifts (read: the commit's message).
      Measured locally: `git grep` over the nine trees finds no client import.
    - Files: `.github/workflows/security.yml`, `.github/workflows/ci.yml`,
      `tests/verify/test_paid_api_import_gate_parity.py` (new)
    - Demo: the test fails when either workflow's deny-list or scope differs from the other's,
      so dropping `replicate` from one of them turns CI red.
    - _Requirements: -- (I-1)_

  - [x] 33.2 `verify_claims.py` states its check-id range from the registry, or states none
    - discharge: ci.yml::uplift-verify fast shard 4/4 (tests/verify p-z), which collects
      `tests/verify/test_verify_claims_docstring_states_the_registry.py`
    - **DISCHARGED, session 13: SYNAPSE CI run 43575474162 (sha `860c62e`), fast shard 4/4 job
      132388638632 `success`, the registry-docstring test's 7 PASSED (read in its log).**
    - `scripts/audit/verify_claims.py:12` says the check ids are `C1..C25` (read). The registry
      holds 68 checks, the highest C76 (task 24.1's body). A range in prose that no gate
      derives is conflict P's class of defect, in the file whose job is to prevent it
      (`standard-of-work.md`).
    - **AUTHORED, SESSION 13 (`8731115`).** The docstring states the count, the range and the
      seven unregistered identifiers (68 checks, C2 to C76), and the new test derives all four
      from `_CHECKS` and fails naming each that differs. The same commit corrected C16's
      comment, C70's docstring, `ratchet_truth.py`'s R7.8 text, the account of that prose in
      `test_ratchet_monotonicity_property.py` (it called the prose C16's and said `doc_truth`
      reads it, which it does not), and `strategies.py`'s "C1..C61" (read: the commit's
      message). Measured locally: the ratchet property file passed 11 at the `ci` profile.
    - Files: `scripts/audit/verify_claims.py`, `scripts/audit/ratchet_truth.py`,
      `tests/verify/test_ratchet_monotonicity_property.py`, the `strategies.py` named above,
      `tests/verify/test_verify_claims_docstring_states_the_registry.py` (new)
    - Demo: registering a check beyond the stated range makes the test fail until the
      docstring moves.
    - _Requirements: --_

  - [x] 33.3 `gate-mutations.yaml` stops transcribing a ratchet count that no gate derives
    - discharge: truth-gates.yml::falsification-sweep (the job that reads `gate-mutations.yaml`)
    - **DISCHARGED, session 13: Truth Gates run 43575474166 (PR #90 at `860c62e`),
      falsification-sweep job 132388638525 `success`.**
    - `infrastructure/quality/gate-mutations.yaml:360` says 22 of its 26 ratchets carry no
      measurement (read); task 25's body records 23 of 27 at P5. The count is prose no gate
      derives (conflict P), so it drifts with every new ratchet.
    - **AUTHORED, SESSION 13 (`9137c03`).** Both counts now point to what states them: C70's
      `CURRENT.md` row and `ratchet_truth --json` for the ratchets, and `gate_fault_injection`
      for the checks that declare an operator (read: the commit's message). `declared_gates`
      stays 14, equal to the keys under `gates:` (read), which C72 holds.
    - Files: `infrastructure/quality/gate-mutations.yaml`
    - Demo: no integer count of ratchets left in that file's prose, or one pinned so that a new
      ratchet fails a gate until the prose moves.
    - _Requirements: --_

  - [x] 33.4 The property-inventory docstring drops the headline file's stale budget (F-A2a-8)
    - discharge: ci.yml::uplift-verify fast shard 4/4 (tests/verify p-z), which collects
      `tests/verify/test_property_inventory_consistency.py`
    - **DISCHARGED, session 13: SYNAPSE CI run 43575474162 (sha `860c62e`), fast shard 4/4 job
      132388638632 `success`, the property-inventory file's 13 PASSED (read in its log).**
    - Its docstring lists `tests/uplift/test_headline_artifact_roundtrip_property.py` with a
      budget of 200 (line 79, read), which finding 119 records as stale.
    - **AUTHORED, SESSION 13 (`f36587b`).** The docstring names no budget list. It points to
      the list the census test prints, 21 assignments in 15 files at that commit (read with
      `-s`). Its old list had opened with a file that has set no budget since `d8aafe6` (read:
      the commit's message).
    - Files: `tests/verify/test_property_inventory_consistency.py`
    - Demo: the docstring's list agrees with the budgets the file's own scan reports.
    - _Requirements: --_

  - [x] 33.5 The E5 cost comment in `uplift.yml` divides the right seconds by the right count
    - discharge: truth-gates.yml::truth-gates (the gate surface and the workflow shape read the
      edited workflow)
    - **DISCHARGED, session 13: Truth Gates run 43575474166 (PR #90 at `860c62e`), truth-gates
      job 132388638242 `success`.**
    - F-Q1-1 (finding 119): the `uplift-proof` header comment divides all of B-prime's
      `measure_seconds`, tuning included, by 1200 replicate-arms. Its second figure, 0.047 s
      per Tier-2 decision, carried finding 116's lookup; on E5's path the cost probe now reads
      0.0247 s (31.7).
    - PR #87 edits `uplift.yml` too (31.5, 31.8), so whichever PR merges second merges `main`
      first.
    - **AUTHORED, SESSION 13 (`ff7a32c`).** B-prime's `measure_seconds` spans the tuning search,
      the rechecks and the measured runs, 22200 replicates, not 1200. The projection is now
      1522 s (24000 x 0.047 s plus 3400 x 0.116 s, B-prime's `in_sample_recheck_seconds` over
      17 x 200). The comment cites the run that measured E5 since, 41289052859, at 3646.5 s.
      "PARALLEL WORKERS" goes: the pool falls back to sequential runs because three arms do not
      pickle (finding 110). Read: the commit's message.
    - Files: `.github/workflows/uplift.yml`
    - Demo: each figure in the comment can be recomputed from the artifact it cites.
    - _Requirements: --_

  - [x] 33.6 After a supervisor timeout, `uplift_truth` reads the supervisor's record (F-Q1-3)
    - discharge: ci.yml::uplift-verify fast shard 2/4 (tests/uplift p-z), which collects
      `tests/uplift/test_uplift_admissibility_property.py`, whose section 7 holds the repair
    - **DISCHARGED, session 13: SYNAPSE CI run 43575474162 (sha `860c62e`), fast shard 2/4 job
      132388638437 `success`: 396 passed, `test_uplift_admissibility_property.py` 39 of them.**
    - After a timeout, `uplift_truth` advises re-running and never reads
      `supervisor-status.json` (finding 119), so the one record that names how the run ended
      goes unread.
    - **AUTHORED, SESSION 13 (`860c62e`).** On the absent-artifact path the gate names the
      recorded state, seconds and bound, names an unreadable or malformed record as such, and
      lets no recorded state rescue a missing artifact (read: the commit's message). Measured
      locally: the 19 items of section 7 pass at the `ci` profile.
    - **Corrected, session 13:** this leaf's Files line had guessed
      `tests/uplift/test_uplift_truth_gate_property.py`. The tests are section 7 of
      `tests/uplift/test_uplift_admissibility_property.py`.
    - Files: `scripts/audit/uplift_truth.py`, `tests/uplift/test_uplift_admissibility_property.py`
    - Demo: given an `exceeded_wall_clock` record, the gate's report names that status and its
      bound; a report that only advises a re-run fails the test.
    - _Requirements: --_

  - [ ] 33.7 CI's ruff step lints `uplift/` and `tests/` (F-B4-5)
    - deferred: ruff over uplift/ reports about 42 findings (measured, session 13), renames
      among them (N801 three times, N802, N803, N818), and the renames are invasive.
      Deferred by the executor, for the operator to confirm.
    - CI's ruff step covers only `packages/synapse_common/`, `agents/` and `orchestrator/`
      (finding 119), so `uplift/` and `tests/` are linted nowhere in CI.
    - _Requirements: --_

## Notes

- **The census is a command, not a paragraph.**
  `python -m scripts.audit.spec_ledger_census --next 40` derives the leaf total, the three mark
  buckets, the CI-gated set and the next authorable batch from this file. Add `--files` at session
  start: it reports open tasks whose named artifacts already exist, which is the session-1 failure
  mode. Its `absent-artifact` and `prior-art` lines are **informational** — this file legitimately
  names paths in order to reject them (tasks 7.1, 7.3, 8.2 each explain a rejected path), and a
  task that modifies an existing module will always show prior art.
- **`task_claim_truth` already reads this file, and it will bite at task 20.3.** That gate fails
  any record marked `[x]` that asserts a landed `published_checkpoints.json` entry the registry
  does not hold. Task 20.3's title matches its `lands-registry-entry` pattern and its body names
  the registry file, so 20.3 is already a *detected, pending* claim: ticking it requires the
  registry to hold a real validated non-placeholder entry. A `[~]` mark reads as unchecked there
  and is explicitly not a finding, which is why this ledger's third state is safe.
- Sub-tasks marked `*` are optional and can be skipped for a faster path; core implementation
  sub-tasks are never marked optional. Note that task 8.3 (the extractor-resolution mechanism)
  is **not** optional even though its property test at 8.4 is: skipping the mechanism leaves
  every threshold this phase commits pinned by a comparison that may compare nothing.
- Nothing in this plan is executed on the dev box (I-0). Every measurement, sweep, browser and
  container workload names its CI job. Authoring-and-diagnostics-clean is a legitimate reported
  result; "should pass" reported as "passes" is not (I-7). **A task in that state is `[~]` with a
  `discharge:` line, never `[x]`.**
- **Two checkpoints are operator actions, not authoring sessions.** Checkpoint A (tasks 6, 10.4,
  11) runs before task 12 is authored; checkpoint B (task 14) runs after task 13.7 lands and
  before E3 is authored. Both exist because tasks 11 and 14 can end this spec early, and a gate
  that fires after the work it guards is not a gate. `SESSION_PROTOCOL.md` carries the runbook.
- Slow-marked properties are placed only under the four paths `ci.yml::uplift-verify`'s slow
  step collects (`tests/uplift`, `tests/verify`, `orchestrator/tests/consensus`,
  `digital_twin/tests`), because `-m "slow"` is a selector and not a path filter.
- Two conflicts are surfaced rather than resolved: the Property 47/48 extractor-clause
  attribution (task 4.5), and CF-13's disagreement between the I-0 steering file's "three
  pre-existing violations" and the tree's count (task 1.4 makes the gate produce the number
  instead of asserting one).
- Three same-commit couplings are load-bearing and each is stated in its own task: the
  `blocking-steps.yaml` step rename (3.2), the `blocking-steps.yaml` + `required-checks.yaml`
  declaration of the new sweep job (5.6), and the inventory gate's contradictory budget clauses
  (1.3 with 1.4).
- **Every new CI job in phases 3-5 carries the same coupling**, each stated in its own task:
  `uplift.yml::uplift-controls` (16.7), the `--gate C60` step inside `uplift-proof` (17.9), the
  checkpoint materialisation job (20.4), `uplift-proof`'s own overdue declaration (22.2),
  `integration.yml::chain-export` (23.9), and `publish-audit-anchor.yml`'s producing job (23.10).
  Because `uplift.yml` and `publish-audit-anchor.yml` carry only `schedule` and
  `workflow_dispatch`, their jobs are **structurally ineligible** for `required:` and are declared
  under `ineligible` with reason `post-merge` — the declaration, not branch protection, is what
  makes the gap visible.
- **Three schema changes move their pins in the same commit**, and each is a wide-but-shallow
  edit rather than a deep one: `UpliftArtifact`'s `schema_version` + `interval` moves the
  round-trip property's key set and every `tests/uplift/` fixture (15.1); `PoweredProof`'s
  interval moves both floor tests (17.2, 17.5); and C46's re-pointing moves the test that pins
  `evaluate` (18.3).
- **Two more conflicts surfaced rather than resolved**, joining the first half's two: R6.15 reads
  a repetition count and a rate tolerance from the Decision_Relevance_Record that task 8.1's
  content list does not include (16.3 amends ADR-055); and the design's committed-configuration
  list names no file for the R6.3 oracle tolerance or the `0.80` detection probability, so 16.2's
  path is this plan's choice and is flagged as such.
- **E4a's paths are reconciled, not re-implemented** (19.1). Task 7 derived them from neighbouring
  convention and said so; the design names different ones. One move, one implementation.
- Registration precedes generation, always (task 24). A ledger written before the last
  `@register` lands is a projection of a registry that no longer exists.

## Two open questions this plan does not resolve

**This plan assumes OQ-1 Answer A — the full sequence.** Answer A changes nothing in this
document; the ordering above is written for it, and Dependency-order item 4 ("R8 precedes R9")
holds inside E4 as written.

**Under Answer B — R1-R4 plus R9, deferring R5-R8 — four things change, none optional.**

1. **Phase 4 splits and E4's R8 half is deferred, not skipped** (I-7). R8.3, R8.4, R8.5 and R8.6
   become recorded deferrals with the reason stated. Tasks 19.4-19.8 and the M5 half of 19.1 move
   out of the near-term plan; task 18 and task 20 stay, because R9's mechanism defects are real
   independent of the training data.
2. **Task 20.3's registry entry publishes a synthetic-trained checkpoint**, so C46's detail must
   distinguish "a published model" from "a published model scored against a published
   leaderboard". Without that distinction the gate flip **over-claims**, which is the failure mode
   R8.18 exists to prevent in the benchmark's own reporting.
3. **Task 17.3 becomes the binding constraint, and task 25's pre-commitment hardens.** The short
   path must carry an explicit commitment to publish **no** headline uplift number at all —
   without E5's measurement resting on E2c's twin and E3's validated instrument, publishing
   produces exactly the meaningless zero Finding 4 predicts. Task 22.3's ratchet does not run.
4. **Task 10.5 and the first half's task 11 are still owed and still first.** Deferring R5
   wholesale would defer the falsification test for the very finding R5 exists to fix.

**OQ-4 must be answered before task 23.10 — E5's publication step — and task 23.1 is where the
answer lands.** The design narrows the field to Rekor or OpenTimestamps, because GitHub Releases
(ADR-033's decision) fails R10.1's independent-timestamp clause: a release asset carries no
timestamp the log itself asserts and can be deleted or replaced. Whichever is chosen, the
superseding **ADR-056** is committed **before the first anchor is published**, not after. The
disclosure question task 23.5 records — whether the chain presentation is attached to a public
release, given that it carries operational decision content — is the operator's and is
deliberately left open beside it.

**Preconditions this half inherits, and must confirm before task 15 begins:** the first half's
task 11 did not falsify Finding 4 (else R5 **and E3's scope** are re-cut first), and task 14 found
no Pareto-optimal single-objective policy (else the consensus experiment has no room to win and
**E3 must not run at all**).

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1", "3.1", "4.1"] },
    { "id": 1, "tasks": ["1.2", "1.3", "2.1", "3.2"] },
    { "id": 2, "tasks": ["1.4", "2.2", "3.3", "4.2"] },
    { "id": 3, "tasks": ["1.5", "1.6", "2.3", "3.4", "3.5", "4.3"] },
    { "id": 4, "tasks": ["4.4", "4.5", "5.1", "5.2"] },
    { "id": 5, "tasks": ["5.3", "5.4"] },
    { "id": 6, "tasks": ["5.5", "5.6"] },
    { "id": 7, "tasks": ["5.7", "5.8", "5.9", "5.10", "7.1", "8.1"] },
    { "id": 8, "tasks": ["7.2", "7.3", "8.2"] },
    { "id": 9, "tasks": ["7.4", "7.5", "8.3", "8.4", "9.1"] },
    { "id": 10, "tasks": ["9.2"] },
    { "id": 11, "tasks": ["9.3"] },
    { "id": 12, "tasks": ["9.4"] },
    { "id": 13, "tasks": ["9.5"] },
    { "id": 14, "tasks": ["9.6", "9.7"] },
    { "id": 15, "tasks": ["9.8", "9.9", "9.10", "9.11", "9.12", "10.1"] },
    { "id": 16, "tasks": ["10.2", "10.3"] },
    { "id": 17, "tasks": ["10.4", "10.5"] },
    { "id": 18, "tasks": ["10.6", "12.1"] },
    { "id": 19, "tasks": ["12.2", "12.3"] },
    { "id": 20, "tasks": ["12.4", "13.1"] },
    { "id": 21, "tasks": ["13.2", "13.3"] },
    { "id": 22, "tasks": ["13.4", "13.5"] },
    { "id": 23, "tasks": ["13.6", "13.7"] },
    { "id": 24, "tasks": ["15.1", "16.2", "16.3", "18.1", "19.1"] },
    { "id": 25, "tasks": ["15.2", "18.2", "19.2", "19.3", "20.1"] },
    { "id": 26, "tasks": ["15.5", "18.3", "20.2", "20.3"] },
    { "id": 27, "tasks": ["15.3", "15.4", "15.6", "16.1", "18.4", "18.5", "18.6", "19.4", "20.5"] },
    { "id": 28, "tasks": ["16.4", "19.5", "20.6", "20.7"] },
    { "id": 29, "tasks": ["16.5", "16.6", "17.1", "19.6", "20.8"] },
    { "id": 30, "tasks": ["16.7", "17.2", "19.7", "19.8"] },
    { "id": 31, "tasks": ["17.3", "17.4", "20.4"] },
    { "id": 32, "tasks": ["17.5", "17.7"] },
    { "id": 33, "tasks": ["17.6", "17.8", "17.9"] },
    { "id": 34, "tasks": ["22.1", "23.1", "23.2", "23.5"] },
    { "id": 35, "tasks": ["22.2", "23.3", "23.6"] },
    { "id": 36, "tasks": ["22.3", "23.4", "23.7", "23.8"] },
    { "id": 37, "tasks": ["23.9"] },
    { "id": 38, "tasks": ["23.10", "23.11"] },
    { "id": 39, "tasks": ["24.1"] },
    { "id": 40, "tasks": ["24.2"] }
  ]
}
```
