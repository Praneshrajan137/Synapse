---
id: sealed-files
name: Sealed and closed files
---

Some files are sealed by their exact bytes: every path that `docs/truth/sealed/SHA256SUMS`,
`SHA256SUMS-W`, `SHA256SUMS-D1` or `SHA256SUMS-C` lists (the second column of each line). Each sums
file's digest is anchored in Bitcoin by the OpenTimestamps proof (`.ots`) beside it. The checkers
`docs/truth/sealed/check_*.py` and the workflow `.github/workflows/seals.yml` refuse a change.

- A change to a sealed file is a critical defect whatever its intent, and so is its rename or
  deletion. Name the sums file that lists it.
- The only permitted change is an upgraded `.ots` proof that still commits to the same digest.
- Freeze C closed four trees: `synapse_kernel/challengers/`, `synapse_kernel/proof/`,
  `scripts/challengers/` and `scripts/confirm/`. Flag a file added to any of them.
- When a finding concerns a sealed file, report the finding but never suggest an edit inside the
  file. The remedy is new code elsewhere or a recorded deviation, and
  `docs/truth/sealed/DEVIATIONS.md` lists the deviations.
- The files that `docs/truth/proof/SHA256SUMS-BLIND` lists are blind-listed. A change to one is
  high risk and needs the operator, except for the two files that the list's writer says change
  by design after the round (E-TP-44).
