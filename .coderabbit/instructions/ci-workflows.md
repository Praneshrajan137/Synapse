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
