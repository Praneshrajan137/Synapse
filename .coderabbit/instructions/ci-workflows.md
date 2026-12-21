---
id: ci-workflows
name: CI workflows and hooks
paths:
  - ".github/workflows/**"
  - ".pre-commit-config.yaml"
  - "scripts/hooks/**"
---

- Third-party actions are pinned by full commit SHA, with the version in a comment.
- Each job holds the least permission it needs. `id-token: write` appears only where the job uses
  OIDC: cosign signing, artifact attestations and Workload Identity Federation.
- A hook that repeats a CI step runs that step's own text through `scripts/hooks/run_ci_step.py`
  (E-TP-08). A change to such a step must keep the hook and the step the same.
- An inline shell gate (a grep, say) needs anchors, so one name cannot match another (E-TP-07).
- Alerting on a build failure is a job of its own, with `needs:` on every job and `if: failure()`
  (E-S14-02).
- Re-running an older run of a workflow whose concurrency group is keyed by pull request cancels
  the newer run's jobs (E-DQP-07).
- `cd-gcp.yml` ends with two blocking verify steps and an issue on failure (CLAUDE.md's Deploy
  Truth Rules, C47). Never make them warn-only.
- On a `pull_request` event, GitHub runs the pull request's own copy of the workflow and of every
  script it runs. A rule that must bind pull requests also runs from the base branch's copy.
- A workflow on `pull_request_target` runs the base branch's copy, with the repository's token
  and its secrets. It must:
  - declare `permissions: contents: read`;
  - name no secret;
  - check out with `persist-credentials: false`;
  - pass event values through `env:`, never into `run:` text;
  - run no code from the pull request until a check has read the pull request as data.
- Since 2026-12-02, GitHub blocks `pull_request_target` in public repositories unless an Actions
  policy allows it. A blocked run creates no job and no check on the pull request, so its
  absence is the only sign. Make such a check required only after it has been seen running.
- A `run:` value that holds `: ` is a block scalar (`run: |`). Otherwise the file fails to parse
  and none of its jobs runs (E-TP-23).
- A step that judges other jobs' results names each result, and reads `cancelled` and `skipped`
  as failures.
- A path-filtered workflow's triggers list every file its tests load (E-TP-46).
