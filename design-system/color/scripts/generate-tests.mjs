// ============================================================================
// SYNAPSE Chromatic - SDD test scaffolder.
//
// Spec-first workflow (ADR-014 / ADR-025): write the spec, scaffold RED stubs,
// fill them in, go GREEN. Mirrors scripts/generate_tests_from_spec.py. For any
// INV-CLR or MR-CLR id that names no runnable test (the rule of
// check-spec-coverage.mjs), this writes an `it.todo` stub to
// tests/spec-stubs.test.mjs. A stub is not coverage: the gate stays red until
// a real test names the id. No-op when every id is covered.
// ============================================================================
import { readFileSync, writeFileSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { packageTestSources, uncoveredIds } from "./check-spec-coverage.mjs";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const spec = readFileSync(join(ROOT, "color-system.spec.yml"), "utf8");

/** The description that follows an id in the spec, quoted or plain. */
function descriptionOf(id) {
  const at = spec.indexOf(`"${id}"`);
  const m = spec.slice(at).match(/\n[ \t]*description:[ \t]*(?:"([^"]*)"|(.+))/);
  return m ? (m[1] ?? m[2]).trim() : "";
}

const uncovered = uncoveredIds(spec, packageTestSources());

if (uncovered.length === 0) {
  process.stdout.write("OK: every spec id already names a runnable test - nothing to scaffold.\n");
} else {
  const body = uncovered
    .map((id) => `  it.todo(${JSON.stringify(`${id} - ${descriptionOf(id)}`)});`)
    .join("\n");
  const file = `// GENERATED RED stubs - implement each in a real test file, then delete.
import { describe, it } from "vitest";

describe("SYNAPSE Chromatic - unimplemented spec ids", () => {
${body}
});
`;
  writeFileSync(join(ROOT, "tests", "spec-stubs.test.mjs"), file, "utf8");
  process.stdout.write(`Scaffolded ${uncovered.length} RED stub(s) -> tests/spec-stubs.test.mjs\n`);
}
