---
id: verification-stated
name: Verification stated
mode: warning
---

Read the pull request's description.

Pass if the description says how the change was verified. It names the commands, tests or gates
that were run and their outcome, for example "pytest tests/check_run: 101 passed". A description
that states plainly that nothing was run, and why, also passes.

Fail in either of these cases. Name what is missing.

- The description reports a result such as "passes", "green", "verified" or "works" without naming
  what produced it.
- The description says nothing about verification.
