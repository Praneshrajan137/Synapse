import { existsSync, readFileSync, readdirSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";
import ts from "typescript";
import { describe, expect, it } from "vitest";

// ADR-066 3.8 (task 2.6): internal identifiers (FE-INV ids, invariant numbers such
// as I-4, endpoint paths, INV-* ids) belong in an "Engineering details" disclosure,
// not in the copy a reader sees. This counts them in what the reader sees:
//   - every string value of the en catalogs (src/i18n/en/*.json);
//   - JSX text, and the literal text of aria-label and title attributes, in the
//     shipped .tsx files of src. Tests and stories are not shipped, so they are not
//     copy. Comments are not copy: the TypeScript parser drops them.
//
// The count is a ratchet. Its baseline is grammar-copy.ratchet.json, committed from
// the count a CI run measured and never typed in: until that file exists this test
// fails and prints the count. A later count above the baseline fails.

const SELF = fileURLToPath(import.meta.url);
const SRC = join(dirname(SELF), "..", "..");
const FRONTEND = join(SRC, "..");
const CATALOGS = join(SRC, "i18n", "en");
const RATCHET = join(dirname(SELF), "grammar-copy.ratchet.json");

const INTERNAL_IDS: ReadonlyArray<{ readonly name: string; readonly pattern: RegExp }> = [
  { name: "FE-INV id", pattern: /FE-INV-\d+/g },
  { name: "invariant number", pattern: /\bI-\d{1,2}\b/g },
  { name: "WebSocket path", pattern: /\/ws\//g },
  { name: "INV id", pattern: /\bINV-[A-Z]+-\d+/g },
];

const COPY_ATTRIBUTES = new Set(["aria-label", "title"]);

interface Copy {
  readonly where: string;
  readonly text: string;
}

/** How many internal ids `text` carries, by pattern name. */
function idsIn(text: string): Map<string, number> {
  const counts = new Map<string, number>();
  for (const { name, pattern } of INTERNAL_IDS) {
    const found = text.match(pattern)?.length ?? 0;
    if (found > 0) counts.set(name, found);
  }
  return counts;
}

function stringLeaves(value: unknown, where: string, out: Copy[]): void {
  if (typeof value === "string") {
    out.push({ where, text: value });
  } else if (Array.isArray(value)) {
    for (const [index, item] of value.entries()) stringLeaves(item, `${where}[${index}]`, out);
  } else if (typeof value === "object" && value !== null) {
    for (const [key, item] of Object.entries(value)) stringLeaves(item, `${where} ${key}`, out);
  }
}

/** The reader-facing text of one .tsx source: JSX text and literal aria-label and title text. */
function jsxCopy(fileName: string, sourceText: string): Copy[] {
  const source = ts.createSourceFile(
    fileName,
    sourceText,
    ts.ScriptTarget.Latest,
    true,
    ts.ScriptKind.TSX,
  );
  const found: Copy[] = [];
  const add = (node: ts.Node, text: string): void => {
    if (text.trim() === "") return;
    const { line } = source.getLineAndCharacterOfPosition(node.getStart(source));
    found.push({ where: `${fileName}:${line + 1}`, text });
  };
  // The literal text inside an attribute value or a JSX expression. A call's
  // arguments are keys or data, not copy; nested JSX and functions are walked on
  // their own.
  const literals = (node: ts.Node): void => {
    if (ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node)) {
      add(node, node.text);
      return;
    }
    if (ts.isTemplateExpression(node)) {
      add(node, node.head.text);
      for (const span of node.templateSpans) add(span, span.literal.text);
    }
    if (
      ts.isCallExpression(node) ||
      ts.isJsxElement(node) ||
      ts.isJsxSelfClosingElement(node) ||
      ts.isJsxFragment(node) ||
      ts.isFunctionLike(node)
    ) {
      return;
    }
    ts.forEachChild(node, literals);
  };
  const visit = (node: ts.Node): void => {
    if (ts.isJsxText(node)) {
      add(node, node.text);
    } else if (ts.isJsxAttribute(node) && COPY_ATTRIBUTES.has(node.name.getText(source))) {
      if (node.initializer) literals(node.initializer);
    } else if (
      ts.isJsxExpression(node) &&
      node.expression &&
      (ts.isJsxElement(node.parent) || ts.isJsxFragment(node.parent))
    ) {
      literals(node.expression);
    }
    ts.forEachChild(node, visit);
  };
  visit(source);
  return found;
}

function isShippedTsx(file: string): boolean {
  return (
    file.endsWith(".tsx") &&
    !file.endsWith(".test.tsx") &&
    !file.endsWith(".stories.tsx") &&
    !file.split(/[\\/]/).includes("__tests__")
  );
}

function collectFiles(dir: string, keep: (file: string) => boolean): string[] {
  const found: string[] = [];
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const abs = join(dir, entry.name);
    if (entry.isDirectory()) {
      found.push(...collectFiles(abs, keep));
    } else if (keep(abs)) {
      found.push(abs);
    }
  }
  return found;
}

interface Measurement {
  readonly catalogs: number;
  readonly tsxFiles: number;
  readonly strings: number;
  readonly total: number;
  readonly byPattern: Map<string, number>;
  readonly locations: string[];
}

function measure(): Measurement {
  const catalogFiles = collectFiles(CATALOGS, (file) => file.endsWith(".json"));
  const tsxFiles = collectFiles(SRC, isShippedTsx);
  const copy: Copy[] = [];
  for (const file of catalogFiles) {
    const catalog: unknown = JSON.parse(readFileSync(file, "utf8"));
    stringLeaves(catalog, relative(FRONTEND, file), copy);
  }
  for (const file of tsxFiles) {
    copy.push(...jsxCopy(relative(FRONTEND, file), readFileSync(file, "utf8")));
  }
  const byPattern = new Map<string, number>();
  const locations: string[] = [];
  let total = 0;
  for (const { where, text } of copy) {
    for (const [name, count] of idsIn(text)) {
      byPattern.set(name, (byPattern.get(name) ?? 0) + count);
      locations.push(`${where}: ${count} ${name}`);
      total += count;
    }
  }
  return {
    catalogs: catalogFiles.length,
    tsxFiles: tsxFiles.length,
    strings: copy.length,
    total,
    byPattern,
    locations,
  };
}

function readRatchet(): number {
  const ratchet: unknown = JSON.parse(readFileSync(RATCHET, "utf8"));
  const count =
    typeof ratchet === "object" && ratchet !== null && "count" in ratchet
      ? ratchet.count
      : undefined;
  if (typeof count !== "number" || !Number.isInteger(count) || count < 0) {
    throw new Error(`${relative(FRONTEND, RATCHET)} has no non-negative integer "count"`);
  }
  return count;
}

describe("copy grammar: internal ids stay out of reader-facing copy", () => {
  it("can fail: it counts planted ids in copy, and none in comments or call arguments", () => {
    expect(idsIn("FE-INV-012, I-5, /ws/firehose and INV-CLR-009")).toEqual(
      new Map([
        ["FE-INV id", 1],
        ["invariant number", 1],
        ["WebSocket path", 1],
        ["INV id", 1],
      ]),
    );
    const planted = [
      "// FE-INV-901 in a comment",
      '<p title="FE-INV-902">',
      "  Gated by I-5 {/* FE-INV-903 in a JSX comment */}",
      '  {"/ws/stream/"}',
      '  <b aria-label={t("FE-INV-904")} />',
      "</p>;",
    ].join("\n");
    const texts = jsxCopy("planted.tsx", planted).map((copy) => copy.text.trim());
    expect(texts).toEqual(["FE-INV-902", "Gated by I-5", "/ws/stream/"]);
  });

  it("reads every en catalog and the shipped .tsx files", () => {
    const measured = measure();
    expect(measured.catalogs).toBeGreaterThan(0);
    expect(measured.tsxFiles).toBeGreaterThan(0);
    expect(measured.strings).toBeGreaterThan(0);
  });

  it("holds the count at or below the baseline a CI run measured", () => {
    const measured = measure();
    const breakdown = [...measured.byPattern].map(([name, n]) => `${n} ${name}`).join(", ");
    const report = [
      `Measured ${measured.total} internal ids in copy (${breakdown || "none"}):`,
      ...measured.locations,
    ].join("\n");
    if (!existsSync(RATCHET)) {
      throw new Error(
        `${relative(FRONTEND, RATCHET)} is absent. Commit {"count": ${measured.total}} from this CI run's measurement; never type a target.\n${report}`,
      );
    }
    expect(measured.total, report).toBeLessThanOrEqual(readRatchet());
  });
});
