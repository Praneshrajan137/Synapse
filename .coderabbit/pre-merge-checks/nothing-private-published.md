---
id: nothing-private-published
name: Nothing private published
mode: warning
---

The repository is public, so every added line is published. Check the lines the pull request
adds, in every file.

Fail if an added line contains any of these. Name the file and line, and do not repeat the value.

- A credential: a token, password, private key, API key or connection string with a password.
  This includes a `VITE_` variable, a compose default such as `${X:-value}` and an example env file
  (CLAUDE.md's Code Quality Rules; ADR-057). Placeholders that are plainly not credentials pass,
  such as `<token>` or `changeme-not-a-secret`.
- A local absolute path that contains a person's home directory, such as `C:\Users\<name>\` or
  `/home/<name>/`.
- A GitHub account name written as a person's name, such as "approved by <login>". An account name
  inside a repository path or URL, such as `owner/repo`, is not one.
- A personal email address.
- The text of a session prompt for a coding agent. A session prompt is kept locally and never
  committed.

Pass otherwise.
