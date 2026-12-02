/**
 * The perceptual grid's comparator (ADR-065 section 3.13; tasks 1.1 and 1.5).
 *
 *     pnpm grid:compare        (from frontend/, after pnpm test:grid)
 *
 * It refuses three things, each with exit 1:
 *
 * 1. A run that is not the planned partition (G5). Every cell in `cells.ts` must have
 *    exactly one record, and no record may name an unplanned cell. A cell whose test
 *    failed writes no record, so a failure can never be averaged away.
 * 2. No committed baseline. The candidate this run wrote is the measurement to commit,
 *    unedited, as `spec/grid/baseline.json`. Nobody types a total.
 * 3. A total that rose. For each measure, the sum over the cells present in both the
 *    baseline and this run must not exceed the baseline's sum. A new cell starts
 *    counting once a candidate that includes it is committed. Totals may only fall.
 *
 * Every run writes `artifacts/grid/baseline.candidate.json`, so a fall can be locked
 * in by committing it. Console output is ASCII (E-S13-07).
 */

import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";

import { CELLS, GRID_PROCEDURE_VERSION, TOTAL_KEYS, type TotalKey } from "./cells";
import { type CellRecord, GRID_OUT, RECORD_DIR, canonicalJson } from "./record";

const BASELINE_PATH = join(process.cwd(), "spec", "grid", "baseline.json");
const CANDIDATE_PATH = join(GRID_OUT, "baseline.candidate.json");

type Metrics = Partial<Record<TotalKey, number>>;

interface Baseline {
  readonly version: 1;
  /** Absent in the first baseline, which procedure 1 measured. */
  readonly procedure?: number;
  readonly planned: number;
  readonly source: Readonly<Record<string, string>>;
  readonly totals: Readonly<Record<TotalKey, number>>;
  readonly cells: Readonly<Record<string, Metrics>>;
}

const log = (line: string): void => {
  process.stdout.write(`${line}\n`);
};

function readRecords(): Map<string, CellRecord> {
  const records = new Map<string, CellRecord>();
  if (!existsSync(RECORD_DIR)) return records;
  for (const name of readdirSync(RECORD_DIR).sort()) {
    if (!name.endsWith(".json")) continue;
    const record = JSON.parse(readFileSync(join(RECORD_DIR, name), "utf8")) as CellRecord;
    if (records.has(record.id)) throw new Error(`two records claim cell ${record.id}`);
    records.set(record.id, record);
  }
  return records;
}

function sumOver(
  cells: Readonly<Record<string, Metrics>>,
  ids: readonly string[],
  key: TotalKey,
): number {
  return ids.reduce((sum, id) => sum + (cells[id]?.[key] ?? 0), 0);
}

function main(): number {
  const plannedIds = CELLS.map((c) => c.id);
  const planned = new Set(plannedIds);
  if (planned.size !== plannedIds.length) {
    log("FAIL: cells.ts plans the same cell id twice");
    return 1;
  }
  const records = readRecords();
  log(`perceptual grid: planned ${planned.size} cells, collected ${records.size} records`);

  const missing = plannedIds.filter((id) => !records.has(id));
  const unplanned = [...records.keys()].filter((id) => !planned.has(id));
  if (missing.length > 0 || unplanned.length > 0) {
    for (const id of missing.slice(0, 25)) log(`  missing: ${id}`);
    if (missing.length > 25) log(`  ... and ${missing.length - 25} more missing`);
    for (const id of unplanned.slice(0, 25)) log(`  unplanned: ${id}`);
    log(
      `FAIL: the run is not the planned partition (${missing.length} missing, ` +
        `${unplanned.length} unplanned). A missing cell is a cell whose test failed: read its error.`,
    );
    return 1;
  }

  const cells: Record<string, Metrics> = {};
  const totals = Object.fromEntries(TOTAL_KEYS.map((k) => [k, 0])) as Record<TotalKey, number>;
  for (const id of plannedIds) {
    const record = records.get(id);
    if (record === undefined || record.group === "selftest") continue;
    cells[id] = record.metrics;
    for (const key of TOTAL_KEYS) totals[key] += record.metrics[key] ?? 0;
  }

  log("totals this run:");
  for (const key of TOTAL_KEYS) {
    const top = Object.entries(cells)
      .filter(([, m]) => (m[key] ?? 0) > 0)
      .sort(([, a], [, b]) => (b[key] ?? 0) - (a[key] ?? 0))
      .slice(0, 3)
      .map(([id, m]) => `${id}=${m[key]}`)
      .join(", ");
    log(`  ${key.padEnd(20)} ${String(totals[key]).padStart(7)}${top ? `   top: ${top}` : ""}`);
  }

  const candidate: Baseline = {
    version: 1,
    procedure: GRID_PROCEDURE_VERSION,
    planned: planned.size,
    source: {
      run_id: process.env.GITHUB_RUN_ID ?? "local",
      sha: process.env.GITHUB_SHA ?? "unknown",
      ref: process.env.GITHUB_REF ?? "unknown",
    },
    totals,
    cells,
  };
  mkdirSync(GRID_OUT, { recursive: true });
  writeFileSync(CANDIDATE_PATH, canonicalJson(candidate), "utf8");
  log(`wrote ${CANDIDATE_PATH}`);

  if (!existsSync(BASELINE_PATH)) {
    log(
      "FAIL: no committed baseline at frontend/spec/grid/baseline.json. Commit this run's " +
        "baseline.candidate.json from the perceptual-grid artifact, unedited. Never type its numbers.",
    );
    return 1;
  }

  const baseline = JSON.parse(readFileSync(BASELINE_PATH, "utf8")) as Baseline;
  const baselineProcedure = baseline.procedure ?? 1;
  if (baselineProcedure !== GRID_PROCEDURE_VERSION) {
    log(
      `FAIL: the committed baseline was measured by procedure ${baselineProcedure}; this run used ` +
        `procedure ${GRID_PROCEDURE_VERSION}, so the two are not comparable. Commit this run's ` +
        "baseline.candidate.json, unedited, and review the change in totals in the PR diff.",
    );
    return 1;
  }
  const common = Object.keys(baseline.cells).filter((id) => id in cells);
  const added = Object.keys(cells).filter((id) => !(id in baseline.cells));
  const dropped = Object.keys(baseline.cells).filter((id) => !(id in cells));
  log(`compared over ${common.length} cells in both; ${added.length} new, ${dropped.length} gone`);
  if (dropped.length > 0) log(`  gone from the matrix: ${dropped.slice(0, 10).join(", ")}`);

  let rose = false;
  let fell = false;
  for (const key of TOTAL_KEYS) {
    const before = sumOver(baseline.cells, common, key);
    const now = sumOver(cells, common, key);
    const sign = now > before ? "ROSE" : now < before ? "fell" : "same";
    log(
      `  ${key.padEnd(20)} baseline ${String(before).padStart(7)}   now ${String(now).padStart(7)}   ${sign}`,
    );
    if (now > before) {
      rose = true;
      const risers = common
        .map((id) => ({ id, delta: (cells[id]?.[key] ?? 0) - (baseline.cells[id]?.[key] ?? 0) }))
        .filter((r) => r.delta > 0)
        .sort((a, b) => b.delta - a.delta)
        .slice(0, 8);
      for (const r of risers) log(`      +${r.delta}  ${r.id}`);
    }
    if (now < before) fell = true;
  }
  if (rose) {
    log(
      "FAIL: a total rose against the committed baseline. Read the cells above and their records.",
    );
    return 1;
  }
  if (fell || added.length > 0 || dropped.length > 0) {
    log("OK, and the measurement moved: commit baseline.candidate.json to lock it in.");
  } else {
    log("OK: no total rose.");
  }
  return 0;
}

process.exitCode = main();
