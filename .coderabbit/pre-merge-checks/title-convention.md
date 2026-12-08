---
id: title-convention
name: Title convention
mode: warning
---

Read the pull request's title.

Pass if the title has the form `type(scope): summary` or `type: summary`, where:

- `type` is one of feat, fix, docs, chore, ci, test, refactor, perf, build or revert;
- `scope`, when present, is lowercase letters, digits and hyphens;
- `summary` starts with a lowercase letter or a digit and says what changed. It may continue after
  " - " with the reason or the effect.

Fail otherwise. Quote the title, and name the part that does not match.
