---
id: guard-tested
name: New guards are tested by a plant
mode: warning
---

Look at the refusals the pull request adds or changes. A refusal is code that rejects an input, a
file, a state or a pull request: a new `raise`, error exit or refusal message in a check, gate,
guard or validation, and a new assertion in a gate.

Pass if there is none. Pass also if, for each refusal, both of these hold:

1. A test in the same pull request plants the violation the refusal is for, and asserts the
   refusal by its message or its name.
2. The description shows that the test failed before the fix, by a red commit or run, or says
   why nothing could fail it before, such as a new file with nothing to refuse yet.

Fail otherwise. Name each refusal without such a test, by file and line.
