---
id: evidence-labelled
name: Evidence labelled in docs/truth
mode: warning
paths:
  - "docs/truth/**"
exclude:
  - "docs/truth/sealed/**"
  - "docs/truth/confirm/**/archive/**"
  - "docs/truth/proof/map/**"
---

Check the lines the pull request adds to Markdown files under `docs/truth/`.

A reported result is a count, a duration, a digest, a test or gate outcome, a run ID or a time
something happened. For each reported result the added lines contain, look in the same bullet or
sentence for how it was obtained. That is one of these labels: measured, read, checked, snippet,
reported, recalled, inferred or unknown. An identifier whose entry gives the label also counts: an
`S<n>-M-<nn>` measurement, an `S<n>-D-<nn>` decision or an `F-<nn>` finding.

Pass if every reported result has one.

Fail otherwise. Quote up to five results that have neither, with their file and line.
