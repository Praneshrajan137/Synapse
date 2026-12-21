---
id: gates-and-checks
name: Gates and the records they generate
paths:
  - "scripts/audit/**"
  - "scripts/verdict/**"
  - "infrastructure/quality/**"
  - "docs/state/**"
---

These files decide whether a change may merge, and what the repository claims about itself. A
defect here passes something false on every later pull request. Review each change to them as an
attack on the gate (the attack pass applies), and check in particular:

- **Fail closed.** A gate that cannot read its input, finds nothing to check, or meets an error
  fails. It reports what it checked and how many. Flag a gate that passes on an empty set, a
  missing file, a skipped step or an exception.
- **A guard has a negative control.** Each refusal has a test that plants the violation, sees
  the refusal by name, and fails when the guard is removed. Flag a guard without one.
- **The rules in force are the base branch's.** On a `pull_request` event, a pull request runs
  its own copy of a gate. A gate that must bind pull requests therefore also runs from the base
  branch's copy, which reads the pull request as data only.
- **Never weaken a check to make it pass.** Floors, thresholds and allowlists move only in the
  safe direction:
  - coverage floors ratchet up;
  - spec coverage is held at 99;
  - mutation survival ceilings stay where they are.

  Flag a change that does any of these without a stated reason:
  - lowers a threshold;
  - widens an allowlist;
  - adds a skip, `continue-on-error` or `|| true`;
  - moves a step from blocking to warning.
- **Generated records are regenerated, never edited.** `docs/state/GATE_SURFACE.md` comes from
  `scripts/audit/gate_surface.py --write`, and the README's counts from
  `scripts/audit/readme_gen.py`. Flag a hand edit.
- **A claim needs its gate.** A new row in `docs/state/CURRENT.md` names the `verify_claims.py`
  check that holds it (CLAUDE.md's Documentation Discipline).
