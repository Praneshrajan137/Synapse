---
id: browser-site
name: The browser site
paths:
  - "web/**"
---

`web/` is a static site that runs SYNAPSE's frozen kernel in a visitor's browser:

- the pages: `index.html`, and `budget/`, `contest/`, `parity/`, `play/` and `proof/`;
- the engine that boots Python in a Web Worker and checks what it loads (`web/engine/`);
- the security headers (`web/_headers`);
- the pins of the third-party files the pages load (`web/vendor.lock.json`);
- the Playwright tests (`web/tests/`).

The site has no server code. A visitor's browser runs what it serves, so a defect here reaches
strangers. Check in particular:

- **Nothing a page imports runs before it is checked.** A page imports a third-party module
  only by `import()`, after its engine's check (E-TP-42); `tests/web/test_page_imports.py` holds
  every page to this. The worker checks every repository file a page loads against the
  manifest, fetches each noble module a verifying page imports with the lock's SRI hash before
  the page imports it, and checks that the NumPy wheel loaded (E-TP-40). The worker's own
  bootstrap runs before all of that: its modules, the hash library they check with
  (`web/engine/provenance.mjs`, `hash.mjs` and its noble imports) and Pyodide's loader. Only a
  check from outside the page, `scripts/web/verify_served.py`, which compares every served file
  with git and the lock, covers them. Flag:
  - a static import of a third-party module in a page, or a new one in the worker's bootstrap;
  - a `<script src>`;
  - a fetch of a third-party file without its integrity hash;
  - an `import()` that can run before `await engine.boot()`;
  - a file a page loads that the lock or the manifest does not pin.
- **A served value never vouches for itself.** The host serves the manifest, the groups and
  every page. A value the page reads from the host decides nothing unless it is checked in one
  of three ways: recomputed into the commit id, pinned in the page, or equal to a checked file.
  Flag a served value used as its own reference, and a label used to make a decision. A page
  cannot vouch for itself: only a check run from beyond the host's reach, such as from the
  visitor's own clone, is independent of the host.
- **No write path and no third party.** The site sends nothing. Play's two forms
  (`web/play/index.html`) are handled on the page (`preventDefault`). The site has no analytics
  or telemetry, makes no request to another origin and sets no cookie, and what it stores stays
  on the device. Flag a form or request that sends data, analytics, telemetry, a request to
  another origin, a cookie, or storage that leaves the device: each needs the operator's
  decision.
- **Refuse by name.** Every refusal names what it refused and why, on the page and in the
  console. Flag:
  - a silent fallback;
  - a refusal that only stops a script;
  - served text written with `innerHTML`.
- **A request that changes state is safe to repeat** (E-TP-47). The page resends exactly what
  it sent and locks its inputs until the answer comes. The worker answers a repeated request
  without acting twice. A test of such a protocol plants a lost answer at the message boundary.
- **Three engines.** Chromium, Firefox and WebKit differ in import-map integrity, resource timing
  and HTML parsing (E-TP-42, E-TP-48, E-TP-50, E-TP-51). Behaviour measured in one engine is not
  evidence for another, and the tests pin each engine's measured behaviour.
- **Headers.** `web/_headers` holds the content security policy, with a hash for each inline
  script and import map, so a changed inline script or import map needs its new hash. A rule's
  pattern must mean the same in the test server, which matches file paths, and on the host,
  which matches URL paths. Today every rule is `/*`.
- **Words.** The pages claim no more than the checks show. Where a page states the confirmatory
  run's result, it uses the sealed sentences in `docs/truth/proof/sentences.json`.
- **English only.**
