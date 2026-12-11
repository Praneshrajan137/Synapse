// ============================================================================
// SYNAPSE Chromatic System - colour-literal detector (INV-CLR-009, ADR-066 3.11)
//
// Colour reaches the console only through a token. In .js, .jsx, .ts, .tsx and
// .css source this flags:
//   hex        #rgb, #rgba, #rrggbb, #rrggbbaa
//   function   rgb() rgba() hsl() hsla() hwb() lab() lch() oklab() oklch()
//              color(), unless the first argument is a token variable, as in
//              rgb(var(--color-fault-base) / 0.4)
//   color-mix  color-mix() with a colour argument that is not var(...), a
//              token-wrapped function, transparent, currentColor, a nested
//              color-mix() or a template interpolation ${...}
//   named      white black red green blue gray grey orange yellow purple,
//              when quoted ("white") or declared (color: white; border: 1px
//              solid black)
// Hex and colour functions are flagged anywhere, comments included: they are
// literals wherever they sit. Colour names and color-mix arguments are read
// with comments blanked out, because in a comment they are English or a
// placeholder, not a colour.
//
// A line containing `chromatic-allow` is an audited exception. Generated
// files (*.generated.ts, *.generated.css) and the node_modules, dist,
// coverage and .git directories are not scanned.
//
// Used by the no-raw-hex hook and CI (CLI mode below) and by
// tests/invariants.test.mjs (INV-CLR-009 fixtures).
// ============================================================================
import { readdirSync, readFileSync, statSync } from "node:fs";
import { extname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HEX = /#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})\b/g;
const COLOR_FUNCTIONS = "rgba?|hsla?|hwb|lab|lch|oklab|oklch|color";
const FUNC = new RegExp(`\\b(?:${COLOR_FUNCTIONS})\\s*\\(`, "g");
const TOKEN_FUNCTION_ARG = /^\s*var\(--(?:syn|color)-[A-Za-z0-9_-]+\)/;
const MIX = /\bcolor-mix\s*\(/g;
const ALLOW = /chromatic-allow/;

const NAMES = "white|black|red|green|blue|gray|grey|orange|yellow|purple";
const QUOTED_NAME = new RegExp(`(["'\`])\\s*(${NAMES})\\s*\\1`, "gi");
// A declaration whose property can carry a colour, and its value up to ; { } or
// the end of the line. Custom properties (--x) count.
const COLOUR_DECLARATION =
  /(?<![\w$-])(--[\w-]+|[a-z-]*(?:color|colour|background|border|outline|shadow|fill|stroke|caret|accent|decoration|rule|emphasis)[a-z-]*)\s*:(?!:)([^;{}\n]*)/gi;
// A name as a whole word: not part of an identifier, a class, a path, a
// property access or a custom-property name.
const NAME_IN_VALUE = new RegExp(`(?<![\\w$.#@/\\\\-])(?:${NAMES})(?![\\w-])`, "gi");

const MIX_ARGUMENT_OK = [
  /^var\(/i,
  new RegExp(`^(?:${COLOR_FUNCTIONS})\\(\\s*var\\(--(?:syn|color)-[A-Za-z0-9_-]+\\)`),
  /^(?:transparent|currentcolor)$/i,
  /^color-mix\(/i,
  /^\$\{[\s\S]*\}$/,
];
const PERCENTAGE = /^(?:[+-]?(?:\d+(?:\.\d*)?|\.\d+)|\$\{[\s\S]*\})%$/;

/**
 * The source with its comments replaced by spaces, so every offset and line
 * number is unchanged. Strings are kept. CSS has only block comments.
 */
export function codeView(source, { css = false } = {}) {
  let out = "";
  let mode = "code";
  let quote = "";
  for (let i = 0; i < source.length; ) {
    const ch = source[i];
    const next = source[i + 1];
    if (mode === "code") {
      if (ch === "/" && next === "*") {
        mode = "block";
        out += "  ";
        i += 2;
      } else if (!css && ch === "/" && next === "/") {
        mode = "line";
        out += "  ";
        i += 2;
      } else {
        if (ch === '"' || ch === "'" || ch === "`") {
          mode = "string";
          quote = ch;
        }
        out += ch;
        i += 1;
      }
    } else if (mode === "line") {
      if (ch === "\n") mode = "code";
      out += ch === "\n" || ch === "\r" ? ch : " ";
      i += 1;
    } else if (mode === "block") {
      if (ch === "*" && next === "/") {
        mode = "code";
        out += "  ";
        i += 2;
      } else {
        out += ch === "\n" || ch === "\r" ? ch : " ";
        i += 1;
      }
    } else {
      if (ch === "\\") {
        out += source.slice(i, i + 2);
        i += 2;
        continue;
      }
      // A quote or apostrophe string never spans a line: recover at the newline.
      if (ch === quote || (ch === "\n" && quote !== "`")) mode = "code";
      out += ch;
      i += 1;
    }
  }
  return out;
}

function closingParen(text, open) {
  let depth = 0;
  for (let i = open; i < text.length; i++) {
    if (text[i] === "(") depth += 1;
    else if (text[i] === ")") {
      depth -= 1;
      if (depth === 0) return i;
    }
  }
  return -1;
}

/** Split at a separator that is outside every (), [] and {} (so ${...} is one piece). */
function splitTopLevel(text, isSeparator) {
  const parts = [];
  let depth = 0;
  let start = 0;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (c === "(" || c === "[" || c === "{") depth += 1;
    else if (c === ")" || c === "]" || c === "}") depth = Math.max(0, depth - 1);
    else if (depth === 0 && isSeparator(c)) {
      parts.push(text.slice(start, i));
      start = i + 1;
    }
  }
  parts.push(text.slice(start));
  return parts;
}

/** The colour arguments of one color-mix() body that are literals. */
function literalMixArguments(body) {
  const args = splitTopLevel(body, (c) => c === ",");
  // The first argument is the interpolation method ("in oklab"), not a colour.
  const colours = /^\s*in\s/i.test(args[0]) ? args.slice(1) : args;
  return colours.filter((arg) => {
    const tokens = splitTopLevel(arg, (c) => /\s/.test(c))
      .filter(Boolean)
      .filter((t) => !PERCENTAGE.test(t) && !/^calc\(/i.test(t));
    return tokens.length !== 1 || !MIX_ARGUMENT_OK.some((re) => re.test(tokens[0]));
  });
}

/**
 * Find colour literals in a source string. Returns [{ line, column, match, rule }],
 * where rule is "hex", "function", "color-mix" or "named". Pass { css: true }
 * for a stylesheet, whose comments are block comments only.
 */
export function findHexLiterals(source, { css = false } = {}) {
  const lines = source.split(/\r?\n/);
  const allowed = (lineNo) => ALLOW.test(lines[lineNo - 1] ?? "");
  const findings = [];

  lines.forEach((text, i) => {
    if (ALLOW.test(text)) return;
    for (const m of text.matchAll(HEX)) {
      findings.push({ line: i + 1, column: m.index + 1, match: m[0], rule: "hex" });
    }
    for (const m of text.matchAll(FUNC)) {
      if (!TOKEN_FUNCTION_ARG.test(text.slice(m.index + m[0].length))) {
        findings.push({ line: i + 1, column: m.index + 1, match: m[0], rule: "function" });
      }
    }
  });

  const code = codeView(source, { css });
  const starts = [0];
  for (let i = 0; i < code.length; i++) if (code[i] === "\n") starts.push(i + 1);
  const where = (index) => {
    let lo = 0;
    let hi = starts.length - 1;
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1;
      if (starts[mid] <= index) lo = mid;
      else hi = mid - 1;
    }
    return { line: lo + 1, column: index - starts[lo] + 1 };
  };

  for (const m of code.matchAll(MIX)) {
    const { line, column } = where(m.index);
    if (allowed(line)) continue;
    const open = m.index + m[0].length - 1;
    const close = closingParen(code, open);
    if (close === -1) {
      findings.push({ line, column, match: "color-mix( without a closing parenthesis", rule: "color-mix" });
      continue;
    }
    for (const arg of literalMixArguments(code.slice(open + 1, close))) {
      findings.push({ line, column, match: `color-mix(... ${arg.trim()} ...)`, rule: "color-mix" });
    }
  }

  const named = new Map();
  for (const m of code.matchAll(QUOTED_NAME)) {
    const index = m.index + m[0].indexOf(m[2]);
    named.set(index, m[2]);
  }
  for (const m of code.matchAll(COLOUR_DECLARATION)) {
    const valueStart = m.index + m[0].length - m[2].length;
    for (const n of m[2].matchAll(NAME_IN_VALUE)) named.set(valueStart + n.index, n[0]);
  }
  for (const [index, name] of named) {
    const { line, column } = where(index);
    if (!allowed(line)) findings.push({ line, column, match: name, rule: "named" });
  }

  return findings.sort((a, b) => a.line - b.line || a.column - b.column);
}

const SCAN_EXT = new Set([".js", ".jsx", ".ts", ".tsx", ".css"]);
const SKIP_DIR = new Set(["node_modules", "dist", ".git", "coverage"]);
const GENERATED = /\.generated\.(?:ts|css)$/;

/** Whether a file of this name is scanned (its directories are judged by the walk). */
export const isScannedFile = (name) => SCAN_EXT.has(extname(name)) && !GENERATED.test(name);

function walk(dir, out = []) {
  for (const entry of readdirSync(dir)) {
    const full = join(dir, entry);
    if (statSync(full).isDirectory()) {
      if (!SKIP_DIR.has(entry)) walk(full, out);
    } else if (isScannedFile(entry)) {
      out.push(full);
    }
  }
  return out;
}

/** Scan a directory tree; returns [{ file, line, column, match, rule }]. */
export function scanDir(dir) {
  const violations = [];
  for (const file of walk(dir)) {
    const css = extname(file) === ".css";
    for (const f of findHexLiterals(readFileSync(file, "utf8"), { css })) {
      violations.push({ file, ...f });
    }
  }
  return violations;
}

// CLI: node scripts/lint-hex.mjs <dir> [<dir> ...]
const isMain = process.argv[1] && resolve(process.argv[1]) === resolve(fileURLToPath(import.meta.url));
if (isMain) {
  const dirs = process.argv.slice(2);
  if (dirs.length === 0) {
    process.stderr.write("usage: lint-hex.mjs <dir> [<dir> ...]\n");
    process.exit(2);
  }
  let total = 0;
  for (const dir of dirs) {
    for (const v of scanDir(dir)) {
      total += 1;
      process.stdout.write(`INV-CLR-009  ${v.file}:${v.line}:${v.column}  ${v.rule} colour literal "${v.match}"\n`);
    }
  }
  if (total > 0) {
    process.stdout.write(
      `\nFAIL: ${total} colour literal(s) - use a chromatic token (rgb(var(--color-*))), or mark an audited exception chromatic-allow.\n`,
    );
    process.exit(1);
  }
  process.stdout.write("OK: no colour literals.\n");
}
