import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { brotliDecompressSync } from "node:zlib";
import { describe, expect, it } from "vitest";

// ADR-066 3.4 and 3.12 (task 2.7): the console's two faces, checked from the very files
// it serves rather than from anyone's description of them. A WOFF2 file is a table
// directory followed by one brotli stream, so node's own zlib can open it.
//
// Each check names what would make the typeface wrong for this console: more bytes than
// a first render may fetch, figures that cannot line up in a column, a mono face that is
// not monospaced, or a zero that reads as the letter O in a decision id.

const SELF = fileURLToPath(import.meta.url);
const FRONTEND = join(dirname(SELF), "..", "..", "..");
const FONTS = join(FRONTEND, "public", "fonts");
const FONTS_CSS = join(FRONTEND, "src", "styles", "fonts.css");

/** ADR-066 3.12: at most 120 KB of fonts on first render. Every declared face counts. */
const FIRST_RENDER_BUDGET_BYTES = 120_000;

const TEXT_FACE = "AtkinsonHyperlegibleNext-wght.woff2";
const MONO_FACE = "AtkinsonHyperlegibleMono-wght.woff2";

/** The table tags WOFF2 encodes by index 0 to 62 (W3C WOFF2, section 5.1). */
const KNOWN_TAGS = [
  "cmap",
  "head",
  "hhea",
  "hmtx",
  "maxp",
  "name",
  "OS/2",
  "post",
  "cvt ",
  "fpgm",
  "glyf",
  "loca",
  "prep",
  "CFF ",
  "VORG",
  "EBDT",
  "EBLC",
  "gasp",
  "hdmx",
  "kern",
  "LTSH",
  "PCLT",
  "VDMX",
  "vhea",
  "vmtx",
  "BASE",
  "GDEF",
  "GPOS",
  "GSUB",
  "EBSC",
  "JSTF",
  "MATH",
  "CBDT",
  "CBLC",
  "COLR",
  "CPAL",
  "SVG ",
  "sbix",
  "acnt",
  "avar",
  "bdat",
  "bloc",
  "bsln",
  "cvar",
  "fdsc",
  "feat",
  "fmtx",
  "fvar",
  "gvar",
  "hsty",
  "just",
  "lcar",
  "mort",
  "morx",
  "opbd",
  "prop",
  "trak",
  "Zapf",
  "Silf",
  "Glat",
  "Gloc",
  "Feat",
  "Sill",
] as const;

interface Table {
  readonly transformed: boolean;
  readonly bytes: Buffer;
}

type Font = ReadonlyMap<string, Table>;

function byteAt(buf: Buffer, at: number): number {
  const value = buf[at];
  if (value === undefined) throw new RangeError(`read past the end of the font at ${at}`);
  return value;
}

function readBase128(buf: Buffer, cursor: { at: number }): number {
  let value = 0;
  for (let i = 0; i < 5; i += 1) {
    const byte = byteAt(buf, cursor.at);
    cursor.at += 1;
    value = value * 128 + (byte & 0x7f);
    if ((byte & 0x80) === 0) return value;
  }
  throw new Error("a UIntBase128 longer than five bytes");
}

/** The decompressed tables of a WOFF2 file, by tag. */
function readWoff2(path: string): Font {
  const buf = readFileSync(path);
  if (buf.toString("latin1", 0, 4) !== "wOF2") throw new Error(`${path} is not WOFF2`);
  const numTables = buf.readUInt16BE(12);
  const compressedSize = buf.readUInt32BE(20);
  const cursor = { at: 48 };
  const directory: Array<{ tag: string; transformed: boolean; length: number }> = [];
  for (let i = 0; i < numTables; i += 1) {
    const flags = byteAt(buf, cursor.at);
    cursor.at += 1;
    let tag: string | undefined = KNOWN_TAGS[flags & 0x3f];
    if ((flags & 0x3f) === 63) {
      tag = buf.toString("latin1", cursor.at, cursor.at + 4);
      cursor.at += 4;
    }
    if (tag === undefined) throw new Error(`unknown table index ${flags & 0x3f}`);
    const version = flags >> 6;
    // glyf and loca are transformed unless marked 3; every other table only when marked.
    const transformed = tag === "glyf" || tag === "loca" ? version === 0 : version !== 0;
    const origLength = readBase128(buf, cursor);
    const length = transformed ? readBase128(buf, cursor) : origLength;
    directory.push({ tag, transformed, length });
  }
  const stream = brotliDecompressSync(buf.subarray(cursor.at, cursor.at + compressedSize));
  const tables = new Map<string, Table>();
  let offset = 0;
  for (const { tag, transformed, length } of directory) {
    tables.set(tag, { transformed, bytes: stream.subarray(offset, offset + length) });
    offset += length;
  }
  return tables;
}

function table(font: Font, tag: string): Table {
  const found = font.get(tag);
  if (found === undefined) throw new Error(`the font has no ${tag} table`);
  return found;
}

/** The GSUB feature tags, so `tnum` can be looked for. */
function substitutionFeatures(font: Font): Set<string> {
  const gsub = table(font, "GSUB").bytes;
  const list = gsub.readUInt16BE(6);
  const count = gsub.readUInt16BE(list);
  const tags = new Set<string>();
  for (let i = 0; i < count; i += 1) {
    const at = list + 2 + i * 6;
    tags.add(gsub.toString("latin1", at, at + 4));
  }
  return tags;
}

function isFixedPitch(font: Font): boolean {
  return table(font, "post").bytes.readUInt32BE(12) !== 0;
}

/** The glyph a character maps to, from a cmap subtable of format 4 or 12. */
function glyphOf(font: Font, char: string): number {
  const code = char.codePointAt(0) ?? 0;
  const cmap = table(font, "cmap").bytes;
  for (let i = 0; i < cmap.readUInt16BE(2); i += 1) {
    const sub = cmap.readUInt32BE(4 + i * 8 + 4);
    const format = cmap.readUInt16BE(sub);
    if (format === 4) {
      const segments = cmap.readUInt16BE(sub + 6) / 2;
      const ends = sub + 14;
      const starts = ends + segments * 2 + 2;
      const deltas = starts + segments * 2;
      const ranges = deltas + segments * 2;
      for (let s = 0; s < segments; s += 1) {
        const start = cmap.readUInt16BE(starts + s * 2);
        if (code < start || code > cmap.readUInt16BE(ends + s * 2)) continue;
        const delta = cmap.readInt16BE(deltas + s * 2);
        const rangeOffset = cmap.readUInt16BE(ranges + s * 2);
        if (rangeOffset === 0) return (code + delta) & 0xffff;
        const glyph = cmap.readUInt16BE(ranges + s * 2 + rangeOffset + (code - start) * 2);
        return glyph === 0 ? 0 : (glyph + delta) & 0xffff;
      }
    } else if (format === 12) {
      for (let g = 0; g < cmap.readUInt32BE(sub + 12); g += 1) {
        const group = sub + 16 + g * 12;
        const start = cmap.readUInt32BE(group);
        if (code >= start && code <= cmap.readUInt32BE(group + 4)) {
          return cmap.readUInt32BE(group + 8) + (code - start);
        }
      }
    }
  }
  throw new Error(`the font maps no glyph to ${JSON.stringify(char)}`);
}

/**
 * A glyph's contour count, from the transformed glyf table's nContour stream, which
 * follows its 36-byte header (W3C WOFF2, section 5.1). A variable font's contours do
 * not vary with weight, so one count holds at every weight.
 */
function contours(font: Font, char: string): number {
  const glyf = table(font, "glyf");
  if (!glyf.transformed) throw new Error("the glyf table is not transformed; read it another way");
  const glyph = glyphOf(font, char);
  if (glyph >= glyf.bytes.readUInt16BE(4)) throw new RangeError(`glyph ${glyph} is out of range`);
  return glyf.bytes.readInt16BE(36 + glyph * 2);
}

/** A copy of `font` whose `tag` table has been changed, to show a check can fail. */
function withTable(font: Font, tag: string, change: (bytes: Buffer) => void): Font {
  const original = table(font, tag);
  const bytes = Buffer.from(original.bytes);
  change(bytes);
  return new Map([...font, [tag, { transformed: original.transformed, bytes }]]);
}

function declaredFiles(): Set<string> {
  const css = readFileSync(FONTS_CSS, "utf8");
  return new Set([...css.matchAll(/url\("\/fonts\/([^"]+)"\)/g)].map((m) => m[1] ?? ""));
}

const text = readWoff2(join(FONTS, TEXT_FACE));
const mono = readWoff2(join(FONTS, MONO_FACE));

describe("the console's typefaces (ADR-066 3.4)", () => {
  it("declares exactly the font files it serves, so no face is shipped unused or missing", () => {
    const served = readdirSync(FONTS).filter((name) => /\.(?:woff2?|ttf|otf)$/.test(name));
    expect([...declaredFiles()].sort()).toEqual(served.sort());
    expect(declaredFiles()).toEqual(new Set([TEXT_FACE, MONO_FACE]));
  });

  it("keeps every declared face, together, within the 120 KB a first render may fetch", () => {
    const bytes = [...declaredFiles()].reduce(
      (sum, name) => sum + statSync(join(FONTS, name)).size,
      0,
    );
    expect(bytes).toBeGreaterThan(0);
    expect(bytes).toBeLessThanOrEqual(FIRST_RENDER_BUDGET_BYTES);
  });

  it("gives the text face tabular figures, which tabular-nums turns on for every number", () => {
    expect(substitutionFeatures(text).has("tnum")).toBe(true);
  });

  it("makes the mono face fixed-pitch, and the text face proportional", () => {
    expect(isFixedPitch(mono)).toBe(true);
    expect(isFixedPitch(text)).toBe(false);
  });

  it("draws a zero that cannot be read as the letter O, in both faces", () => {
    for (const [name, font] of [
      [TEXT_FACE, text],
      [MONO_FACE, mono],
    ] as const) {
      expect(contours(font, "O"), name).toBe(2);
      expect(contours(font, "0"), name).toBeGreaterThan(contours(font, "O"));
    }
  });

  it("ships each family's OFL licence beside its font", () => {
    for (const family of ["AtkinsonHyperlegibleNext", "AtkinsonHyperlegibleMono"]) {
      const licence = join(FONTS, `OFL-${family}.txt`);
      expect(existsSync(licence), licence).toBe(true);
      expect(readFileSync(licence, "utf8")).toContain(
        "licensed under the SIL Open Font License, Version 1.1",
      );
    }
  });

  it("can fail: a face without tnum, a proportional mono face and an O-shaped zero are each caught", () => {
    const tnumAt = table(text, "GSUB").bytes.indexOf("tnum", 0, "latin1");
    expect(tnumAt).toBeGreaterThan(0);
    const noTabular = withTable(text, "GSUB", (bytes) => bytes.write("xnum", tnumAt, "latin1"));
    expect(substitutionFeatures(noTabular).has("tnum")).toBe(false);

    const proportional = withTable(mono, "post", (bytes) => bytes.writeUInt32BE(0, 12));
    expect(isFixedPitch(proportional)).toBe(false);

    const zero = glyphOf(text, "0");
    const plainZero = withTable(text, "glyf", (bytes) => bytes.writeInt16BE(2, 36 + zero * 2));
    expect(contours(plainZero, "0")).toBe(contours(plainZero, "O"));
  });
});
