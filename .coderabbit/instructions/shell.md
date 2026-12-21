---
id: shell
name: Shell scripts
paths:
  - "**/*.sh"
---

- GitHub runs a step that names no `shell:` as `bash -e`. To capture a failing command's status,
  say `set +e` first, or write `code=0; cmd || code=$?`. Save evidence before a check that may
  fail (E-TP-31).
- An inline variable assignment (`A=1 cmd`) applies to that one command only (E-S12-13).
- Quote every expansion, and never `eval` data.
- Never print a token. A token never stays in a URL, a git config or a log.
- Retries use Full Jitter and a bounded number of tries, and retry only transient failures. A
  call that changes state and answered HTTP 5xx may have taken effect: look before retrying it
  (E-TP-26, E-TP-27).
- In Git Bash on Windows, `git show <rev>:<path>` needs `MSYS_NO_PATHCONV=1` (E-TP-29).
