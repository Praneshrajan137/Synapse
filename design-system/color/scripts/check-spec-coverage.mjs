// ============================================================================
// SYNAPSE Chromatic - SDD coverage gate (testing layer 1).
//
// Every INV-CLR / MR-CLR id in color-system.spec.yml must name a runnable test:
// the id must appear in the title of an it() or test() call in a tests/*.test.mjs
// file. A mention in a comment, a describe() title, or an it.todo / it.skip
// stub is not a test (E-S13-04: substring matching reported 100% coverage over
// 13.8% of real assertions). Exit 1 on a gap.
// ============================================================================
import { readFileSync, readdirSync } from "node:fs";
import { join, dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { codeView } from "./lint-hex.mjs";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");

/** The INV-CLR and MR-CLR ids a spec declares, in order. */
export function specIds(specText) {
  return [...specText.matchAll(/id:[ \t]*"((?:INV|MR)-CLR-\d+)"/g)].map((m) => m[1]);
}

// it( / test( with only these modifiers, then a quoted first argument. it.todo,
// it.skip, it.fails, it.skipIf(...) and describe() do not match.
const TEST_CALL = /(?<![\w$.])(?:it|test)(?:\.(?:only|concurrent|sequential))*\s*\(\s*(["'`])((?:\\[\s\S]|(?!\1)[\s\S])*?)\1/g;

/** The titles of the runnable tests in a test source, comments excluded. */
export function testTitles(source) {
  return [...codeView(source).matchAll(TEST_CALL)].map((m) => m[2]);
}

/** The spec ids that no runnable test names. */
export function uncoveredIds(specText, testSources) {
  const titles = testSources.flatMap(testTitles);
  return specIds(specText).filter((id) => {
    const named = new RegExp(`(?<![\\w-])${id}(?![\\w-])`);
    return !titles.some((title) => named.test(title));
  });
}

/** The test sources of this package. */
export function packageTestSources(root = ROOT) {
  const dir = join(root, "tests");
  return readdirSync(dir)
    .filter((f) => f.endsWith(".test.mjs"))
    .sort()
    .map((f) => readFileSync(join(dir, f), "utf8"));
}

const isMain = process.argv[1] && resolve(process.argv[1]) === resolve(fileURLToPath(import.meta.url));
if (isMain) {
  const spec = readFileSync(join(ROOT, "color-system.spec.yml"), "utf8");
  const ids = specIds(spec);
  const missing = uncoveredIds(spec, packageTestSources());
  if (ids.length === 0) {
    process.stdout.write("FAIL spec-coverage: the spec declares no INV-CLR or MR-CLR ids.\n");
    process.exit(1);
  }
  if (missing.length > 0) {
    process.stdout.write(`FAIL spec-coverage: ${missing.length} id(s) name no runnable test:\n`);
    for (const id of missing) process.stdout.write(`  - ${id}\n`);
    process.exit(1);
  }
  process.stdout.write(`OK spec-coverage: all ${ids.length} spec ids name a runnable test.\n`);
}
