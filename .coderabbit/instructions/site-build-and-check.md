---
id: site-build-and-check
name: Building and checking the browser site
paths:
  - "scripts/web/**"
  - "synapse_web/**"
  - "synapse_contest/**"
---

- `scripts/web/assemble.py` builds the browser site from git objects.
- `scripts/web/verify_served.py` checks a served site from outside, file by file, against the
  commit its manifest names.
- `scripts/web/serve.py` is the test server.
- `scripts/web/vendor.py` fetches the third-party files that `web/vendor.lock.json` pins.
- `synapse_web/` and `synapse_contest/` are the Python the pages run, in Pyodide and natively.

Check in particular:

- **A commit is judged by its own rules.** A build or check of a commit runs that commit's own
  assembler or verifier, exported from git objects. The checkout's own rules apply to HEAD only.
  Flag code that applies the working tree's rules, groups or lists to another commit, or reads a
  working-tree file where the committed blob is meant (E-TP-38).
- **Git names are data.** A revision taken from a manifest or an argument must name a commit:
  check its object type, then resolve `<name>^{commit}`. Refuse a name that starts with `-`
  before git sees it. Exports extract with tar's `data` filter, which needs Python 3.11.4 or
  later.
- **Hash as the checker reads.** The sealed lists hold each file's canonical digest, with CR LF
  read as LF (E-TP-37). `docs/truth/proof/SHA256SUMS-BLIND` is not a freeze: two of its files
  change by design (E-TP-44).
- **Frozen code stays frozen.** `synapse_kernel/release/integrity.py` is frozen. Code that must
  run on Python 3.12 or later uses `synapse_web/frozen.py` beside it (E-TP-36, E-TP-45).
- **Groups follow the import closure** (E-TP-46). Each page boots its own group of Python files.
  `tests/web/test_groups.py` holds each group to its worker's import closure, in both directions.
  A new page declares its entry modules there and its Python in `assemble.PYTHON`.
- **Results are exact** (E-TP-35). Inside the scanned import closure, a float `sum()`, a `math`
  call or any other libm function needs its entry in `tests/kernel/test_exactness_closure.py`.
- **The outside check reports what it saw.** `verify_served.py` must check the URLs visitors
  load. Treat as findings, never as passes:
  - a redirect;
  - an unexpected status;
  - an unbounded body.

  It names itself in its user agent, so a host can answer it differently from visitors. State
  that limit wherever its result is claimed.
- **The test server is asked, never copied** (E-TP-49). It answers which file a request reached
  (`POST /served`) from the mapping it serves by, and tests ask it rather than copy its rules.
  Each concurrent run takes its own port (E-TP-41).
