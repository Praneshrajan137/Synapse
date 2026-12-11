---
id: evidence-record
name: The evidence record in docs/truth
paths:
  - "docs/truth/**"
exclude:
  - "docs/truth/sealed/**"
  - "docs/truth/confirm/**/archive/**"
  - "docs/truth/proof/map/**"
---

docs/truth/ is the project's evidence record. It holds each session's record
(`log/session-NN.md`), the plan, the findings and the proof page's content. Review it as a ledger of
claims, not as prose.

- Every reported result says how it was obtained. A result is a count, a duration, a digest, a test
  or gate outcome, a run ID or a time. It needs one of the record's labels (measured, read, checked,
  snippet, reported, recalled, inferred, unknown) or an identifier whose entry gives that label:
  S7-M-nn for a measurement, S7-D-nn for an operator's decision, F-nn for a finding, with the
  session's own number in place of 7. Flag a result with neither.
- Identifiers are never reused or renumbered. A new one continues its sequence. Flag a duplicate or
  a gap.
- The record is corrected in the open. An edit that changes what an earlier entry says must state
  what changed and why. Flag a silent rewrite.
- Times are absolute: a date, and a UTC time ending in Z, with IST after it if given. Flag a
  relative time ("yesterday", "in two days") with no date beside it.
- Check numbers against the code and tests the same pull request changes: test counts, pinned
  digests, file counts and run IDs. Flag a mismatch.
- An operator's decision quotes the operator verbatim where it says it does. Do not suggest
  rewording a quotation.
- Where `docs/truth/proof/` reports the confirmatory run's result, it uses the words fixed before
  the run, in `docs/truth/proof/sentences.json`. `tests/proof_map/test_words.py` refuses phrases
  that overclaim a null or a success: "no effect", "does nothing", "proves", "significant" and
  "useless". Flag any of them used of the run's result anywhere in `docs/truth/`.
- Do not comment on British or American spelling, sentence length or stylistic preference.
