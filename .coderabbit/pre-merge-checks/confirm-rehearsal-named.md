---
id: confirm-rehearsal-named
name: Confirmatory workflow change names its rehearsal
mode: warning
paths:
  - ".github/workflows/confirm.yml"
  - ".github/confirm/plan.py"
  - ".github/confirm/relays.py"
  - ".github/confirm/requirements.txt"
---

This check concerns changes to `.github/workflows/confirm.yml` and to the three helpers that the
workflow runs: `.github/confirm/plan.py`, `relays.py` and `requirements.txt`. Such a change alters
what the confirmatory workflow ran when it was rehearsed.

Pass if all of these hold:

1. For each of the three helpers that changed, `HELPER_SHA256` in `scripts/check_run/checks.py`
   holds its new sha256, in the same pull request.
2. The description names the rehearsal that must run on main before the attempt: `rehearse`,
   `dry-run` or both.
3. If `confirm.yml` changed, the description also says that its digest changes. That digest is the
   one the run checker is told to expect.

Fail otherwise. Name the file and the missing item.
