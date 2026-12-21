---
id: tests
name: Tests
paths:
  - "**/tests/**"
  - "**/test_*.py"
  - "**/*.test.ts"
  - "**/*.test.tsx"
---

A test here is evidence. Review it for whether it can fail.

- **A guard's test plants the violation.** It asserts the refusal by name, and it fails when the
  guard is removed. Flag a test that passes either way, for example one with:
  - an assertion on a stand-in the test configured itself;
  - a `try` that swallows the assertion;
  - a `skip`, or an early `return`, when an input is missing;
  - a condition that makes the check vacuous.
- **Committed bytes come from git** (`git show HEAD:path`), never from a Windows working copy,
  which `core.autocrlf` writes with CR LF (E-TP-38).
- **No network.** No call to GitHub, to a drand relay or to a CDN. Never request drand round
  34714612 or a later round. Use stand-ins on `PATH`, a local server, or monkeypatch.
- **Deterministic.** Seeded generators (E-S5-12). No dependence on wall-clock time, on test
  order, or on a mutable fixture that tests share (E-DQP-03, E-TP-45). Timers are flushed before
  an exact count (E-DQP-05). A property test's generator excludes what the code does not handle,
  or the code handles it (E-DQP-04).
- **The environment apart from the logic.** A test of pure logic does not read the environment's
  library versions (E-TP-18).
- **Browser tests:**
  - run in each engine and pin each engine's measured behaviour;
  - never reuse a server already listening on their port (E-TP-41);
  - hold a fetch that must be caught in flight at the test server, not with Playwright's route
    (E-TP-51).
- **Fixtures obey the rules they test** (E-TP-50), and a plant is labelled as a plant.
- **Text files** are read and written with `encoding="utf-8"`, and a file that is digested is
  written with `newline="\n"` (E-TP-10).
