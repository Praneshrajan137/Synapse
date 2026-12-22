# Third-party files the site serves

Every one is pinned by SHA-256 in [`vendor.lock.json`](vendor.lock.json), downloaded from its
official source by `python -m scripts.web.vendor`, and verified byte for byte before it is served.
None is committed to this repository. Session 8's truth record (`docs/truth/log/session-08.md`,
S8-M-11) records each download.

| Component | Version | Licence | Source |
|---|---|---|---|
| Pyodide (CPython compiled to WebAssembly, its standard library and loader) | 314.0.8 | MPL-2.0 (Pyodide); PSF (CPython and its standard library) | <https://github.com/pyodide/pyodide/releases/tag/314.0.8>, source at <https://github.com/pyodide/pyodide> |
| NumPy, Pyodide's build | 2.4.6 | BSD-3-Clause (its licence texts travel inside the wheel) | <https://cdn.jsdelivr.net/pyodide/v314.0.8/full/>, source at <https://github.com/numpy/numpy> |
| @noble/hashes (SHA-1 and SHA-256 in JavaScript) | 2.3.0 | MIT (`vendor/noble-hashes/LICENSE` is served with it) | <https://registry.npmjs.org/@noble/hashes/-/hashes-2.3.0.tgz>, source at <https://github.com/paulmillr/noble-hashes> |
| @noble/curves (BLS12-381 signatures, for the beacon verifier on the contest page) | 2.3.0 | MIT (`vendor/noble-curves/LICENSE` is served with it) | <https://registry.npmjs.org/@noble/curves/-/curves-2.3.0.tgz>, source at <https://github.com/paulmillr/noble-curves> |

MPL-2.0 asks that the source of the covered files be available. The source of Pyodide 314.0.8 is
public at the tag above, and its files are served unmodified.
