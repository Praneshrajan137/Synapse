---
id: attack-pass
name: Review from the attacker's side
paths:
  - "**/*.py"
  - "**/*.mjs"
  - "**/*.js"
  - "**/*.ts"
  - "**/*.tsx"
  - "**/*.sh"
  - "**/*.html"
  - ".github/**"
  - "web/_headers"
---

Read each change twice. First for what it is meant to do. Then as someone who wants it to pass
something false, or to fail something true. The classes below are the ones this repository has
met; each names where. Report a finding in one of them only with the concrete input or sequence
that triggers it, and mark it "unverified" when you could not trace it end to end.

1. **A reference taken from the thing it checks.** A check whose expected value comes from the
   object under check proves nothing: a digest read from the site it verifies, a protected-path
   list kept in a file the change can edit, a manifest that names its own contents. The
   reference must come from somewhere the checked thing cannot write.
2. **A rule applied at a version other than the one that made the thing.** On a `pull_request`
   event, GitHub runs the pull request's own copy of the workflow and of every script it runs,
   so a pull request can edit a check and the thing it checks together. A build or check of
   another commit runs that commit's own code, read from git objects, not the working tree's.
3. **A check that passes when it did not run.** An empty input, a missing file, a skipped or
   blocked job, an exception caught and turned into success, `continue-on-error`, `|| true`, a
   loop over nothing. A check fails closed, and says what it checked and how many.
4. **The object checked is not the object used.** Verify the bytes you then use, not a copy:
   fetch with integrity and use those bytes; hash the blob git stores, read as the checker reads
   it (E-TP-24, E-TP-37, E-TP-38); after `loadPackage`, check what actually loaded (E-TP-40).
5. **Two readers, two readings.** A path, URL, HTML page, JavaScript module, YAML value, glob or
   version string that the check reads one way and its user reads another: path spellings on
   Windows (E-TP-49), HTML script parsing (E-TP-50), JavaScript read by a pattern instead of a
   parser (E-TP-50), YAML plain scalars (E-TP-23), git pathspecs (E-TP-34), line endings
   (E-TP-10), header rules matched by file path in one server and by URL path in another.
6. **An incomplete enumeration.** A list that must name every member (pages, imported modules,
   workflow triggers, sealed files, jobs) chosen by folder or by name pattern instead of by what
   actually runs (E-TP-35, E-TP-46). A list that must be complete has a test that fails on an
   unlisted member.
7. **A boundary fault.** A lost answer, a retry that acts twice, a partial write, a stalled or
   dead worker, a refused, missing, slow or endless response (E-TP-26, E-TP-27, E-TP-47). A read
   of untrusted data is bounded, or its limit is stated.
8. **The software-update attacks.** For anything that fetches code or data and then trusts it:
   rollback to an older valid version, a version frozen indefinitely, files mixed from two valid
   versions, endless data, the wrong software under a right name (The Update Framework's list).
   And split view: a host can show a checker one answer and everyone else another, so a check
   that identifies itself, by user agent or by path, may be shown a different site.
9. **An environment that differs.** Windows and Linux; Python 3.11 and 3.12 or later (E-TP-36);
   three browser engines (E-TP-42, E-TP-48); library versions (E-TP-18); install order
   (E-TP-32).

For every new check, guard or refusal, ask two questions. What input makes it pass wrongly? Is
there a test that plants that input, sees the refusal by name, and fails when the guard is
removed?
