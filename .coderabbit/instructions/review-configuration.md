---
id: review-configuration
name: This review configuration
paths:
  - ".coderabbit.yaml"
  - ".coderabbit/**"
---

These files tell CodeRabbit how to review this repository. They are a control, like any gate.

- **A pull request may be reviewed with its own copy.** While CodeRabbit's configuration source
  is "Auto", it reviews a pull request from a branch of this repository with that branch's own
  `.coderabbit.yaml` and `.coderabbit/` documents. So a change that weakens them also weakens
  the review of that same change. Name every weakening:
  - a deleted or disabled document;
  - narrowed `paths`, or a new `exclude`;
  - a new `path_filters` exclusion;
  - a lower `profile`;
  - a check's `mode` lowered, or set to `off`;
  - a tool turned off;
  - a shortened risk instruction.

  Each needs its reason in the description.
- **Cite, never copy.** CLAUDE.md, `.claude/skills/` and `.kiro/steering/` hold the rules. A
  document names a rule, by its identifier where it has one, and adds only what a reviewer needs
  to apply it.
- **Version 3.** Version 3 has no `path_instructions`: path guidance lives in
  `.coderabbit/instructions/`, one document per area.
- **Alive and valid.** `tests/verify/test_review_configuration.py` holds these files to four
  rules:
  - the version-3 keys and limits;
  - each document's front matter;
  - each `paths` pattern matching at least one tracked file;
  - each cited lesson existing in CLAUDE.md.

  It also holds the areas that drew most findings to their documents.
