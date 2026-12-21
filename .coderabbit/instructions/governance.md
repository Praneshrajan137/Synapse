---
id: governance
name: Governance and its lessons
paths:
  - "CLAUDE.md"
  - ".claude/skills/**"
  - "docs/adr/**"
---

- **The lessons are a ledger.** A new entry in CLAUDE.md's Accumulated Error Patterns:
  - continues its sequence and keeps the list in number order;
  - states the trap, the rule and the evidence (a finding, a measurement, a run or a pull
    request);
  - is never renumbered.

  Flag a duplicate number, a gap, an entry out of order, or an entry without evidence.
- **A load-bearing fact needs a gate.** Flag a new rule or claim that a mechanical check could
  hold but none does (CLAUDE.md's Documentation Discipline).
- **ADR numbers** are taken free of `main` and of every open pull request (E-TP-28).
- **One source of truth.** CLAUDE.md and `.claude/skills/` are not mirrored: flag a generated
  copy such as an `AGENTS.md`.
- **Nothing private.** Flag an account name written as a person's name, a home-directory path,
  and an email address.
