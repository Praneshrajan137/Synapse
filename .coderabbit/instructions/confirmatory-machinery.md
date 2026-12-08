---
id: confirmatory-machinery
name: The confirmatory run's machinery
paths:
  - ".github/workflows/confirm.yml"
  - ".github/confirm/**"
  - "scripts/check_run/**"
  - "scripts/attempt_ops/**"
  - "scripts/beacon/**"
  - "tests/confirm_workflow/**"
  - "tests/check_run/**"
  - "tests/attempt_ops/**"
---

These files run, guard and check the pre-registered confirmatory run. The run takes its seeds from
drand quicknet round 34714612. Only the attempt's own workflow run reads that round.

- Nothing outside that workflow run may ask a relay for round 34714612 or a later round, or for
  the latest round. Flag:
  - a new request to a drand relay;
  - round arithmetic that reaches that round;
  - a verifier that fetches a round instead of reading a committed signature.
- The modes `rehearse`, `dry-run` and `attempt` share every step. Flag a step whose behaviour
  depends on the mode, apart from the plan job's checks and the launcher's mode argument.
- Actions are pinned by full commit SHA. `confirm.yml`'s permissions are exactly
  `contents: read`, `actions: read`, `id-token: write` and `attestations: write`.
- `HELPER_SHA256` in `scripts/check_run/checks.py` pins `.github/confirm/plan.py`, `relays.py` and
  `requirements.txt`. A change to one of them changes its pin in the same pull request.
  - A change to `confirm.yml` changes its sha256, the digest the run checker is told to expect.
  - Either change alters what was rehearsed. The pull request must name the rehearsal to run on
    main before the attempt.
- Retries follow CLAUDE.md:
  - Full Jitter delays and a bounded number of tries.
  - Only transient failures are retried: HTTP 5xx, 429, timeouts and refused or reset
    connections.
  - A 404 is an answer and is not retried.
  - An HTTP 5xx answer to a call that changes state may have taken effect. Such calls are a
    dispatch, a re-run and creating a pull request. The code looks before it retries (E-TP-27).
- A whole re-run of a `confirm.yml` run deletes artifacts of its earlier attempt (F-65 in session
  7's record). Only failed jobs are re-run, with `gh run rerun --failed` through
  `scripts/attempt_ops/rerun_failed.sh`. Flag any whole re-run.
- One unreadable record must not end a whole check: name it and go on (F-67). A record here is a
  log or an artifact.
- Each new refusal or guard has a test that fails when the guard is removed. Flag a guard without
  one.
