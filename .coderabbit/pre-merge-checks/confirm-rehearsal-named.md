---
id: confirm-rehearsal-named
name: Confirmatory workflow change names its rehearsal
mode: warning
paths:
  - ".github/workflows/confirm.yml"
  - ".github/confirm/**"
---

This check concerns changes to `.github/workflows/confirm.yml` or to a file under
`.github/confirm/`. Such a change alters what the confirmatory workflow ran when it was rehearsed.

Pass if both hold:

1. Each changed file under `.github/confirm/` has its new sha256 in `HELPER_SHA256`, in
   `scripts/check_run/checks.py`, in the same pull request.
2. The description names the rehearsal that must run on main before the attempt (`rehearse`,
   `dry-run` or both). It also says the rehearsed workflow digest that the run checker is told to
   expect will change.

Fail otherwise. Name the file and the missing item.
