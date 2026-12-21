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

- **A commit is judged by its own rules.** A build or check of a commit must run that commit's
  own assembler or verifier, exported from git objects, and only for a commit in the history
  checked out here (HEAD's). The checkout's own rules apply to HEAD only. Flag code that applies
  the working tree's rules, groups or lists to another commit, runs code of a commit that HEAD's
  history does not hold, or reads a working-tree file where the committed blob is meant
  (E-TP-38).
- **Git names are data.** A revision taken from a manifest or an argument must name a commit:
  check its object type, then resolve `<name>^{commit}`. Refuse a name that starts with `-`
  before git sees it. Exports extract with tar's `data` filter, which needs Python 3.11.4 or
  later.
- **Hash as the checker reads.** `SHA256SUMS-W`, `-C` and `-D1` in `docs/truth/sealed/`, and
  `docs/truth/proof/SHA256SUMS-BLIND`, hold each file's canonical digest, with CR LF read as LF
  (E-TP-37). `docs/truth/sealed/SHA256SUMS`, the preregistration's seal, holds raw-byte digests,
  and `check_prereg.py` reads raw bytes. `SHA256SUMS-BLIND` is not a freeze: two of its files
  change by design (E-TP-44).
- **Frozen code stays frozen.** `synapse_kernel/release/integrity.py` is frozen. Code that must
  run on Python 3.12 or later uses `synapse_web/frozen.py` beside it (E-TP-36, E-TP-45).
- **Groups follow the import closure** (E-TP-46). Each page boots its own group of Python files.
  `tests/web/test_groups.py` holds each group to its worker's import closure, in both directions.
  A new page declares its entry modules there and its Python in `assemble.PYTHON`.
- **Results are exact** (E-TP-35). Inside the scanned import closure,
  `tests/kernel/test_exactness_closure.py` refuses libm's transcendental functions (through
  `math`, `cmath` or numpy), two-argument `pow`, `**` unless both operands are integer literals
  or the left one is an exact `Decimal` or `Fraction`, random generators and the built-in
  `sum()`. `sqrt`, `floor`, `ceil`, `ldexp`, `frexp` and `math.fsum` are exact and allowed. New
  code (`synapse_web`, `synapse_contest`, `scripts/web`) gets no allowlist: fix the operation,
  with `math.fsum` or exact types. Only a frozen line may have an entry, by path, line, exact
  text and reason.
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
