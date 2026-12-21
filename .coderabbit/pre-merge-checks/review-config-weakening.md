---
id: review-config-weakening
name: Review configuration not weakened unannounced
mode: warning
paths:
  - ".coderabbit.yaml"
  - ".coderabbit/**"
---

Compare the pull request's `.coderabbit.yaml` and `.coderabbit/` documents with the base
branch's. A weakening is any of these:

- a deleted document, or one set to `enabled: false`;
- narrowed `paths`, or a new or wider `exclude`;
- a new exclusion in `path_filters`;
- a lower `profile` (assertive, then chill, then quiet);
- a check's `mode` lowered (error, then warning, then off);
- a tool turned off;
- `fail_on_error` turned off;
- a risk instruction, the tone instruction or a document's body shortened so that a rule is gone.

Pass if there is no weakening, or if the description names each one and gives its reason.

Fail otherwise. Name each weakening that the description does not.
