/**
 * Where the perceptual grid writes, and the shape of one cell's record.
 *
 * Every script runs from `frontend/` (the `pnpm test:grid` and `pnpm grid:compare`
 * scripts), so paths resolve from `process.cwd()`. `import.meta.url` would also work
 * under Playwright, but `process.cwd()` gives the same answer under tsx too.
 * `artifacts/` is gitignored. The one committed file is `spec/grid/baseline.json`, and
 * it is copied from a CI run's candidate, never typed.
 */

import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";

import type { GridCell, TotalKey } from "./cells";

export const GRID_OUT = join(process.cwd(), "artifacts", "grid");
export const RECORD_DIR = join(GRID_OUT, "cells");
export const SHOT_DIR = join(GRID_OUT, "shots");

export interface AxeViolation {
  readonly id: string;
  readonly impact: string | null;
  readonly nodes: number;
  readonly targets: readonly string[];
}

export interface CellRecord {
  readonly id: string;
  readonly group: GridCell["group"];
  readonly surfaceId: string;
  readonly path: string;
  readonly theme: string;
  readonly width: number;
  readonly emulation: string;
  /** The URL the page ended on; differs from `path` when the app redirected. */
  readonly finalUrl: string;
  /** `<html data-theme>` as read after boot. */
  readonly dataTheme: string | null;
  /** Every `data-universal-state` value present when measured. */
  readonly observedStates: readonly string[];
  /** The totals this cell contributes (only for the checks the cell runs). */
  readonly metrics: Partial<Record<TotalKey, number>>;
  /** Diagnostics behind each metric. Read when a total moves. */
  readonly details: Readonly<Record<string, unknown>>;
  readonly consoleErrors: readonly string[];
  readonly harnessDiagnostics: readonly string[];
}

export function writeRecord(record: CellRecord): void {
  mkdirSync(RECORD_DIR, { recursive: true });
  writeFileSync(
    join(RECORD_DIR, `${record.id}.json`),
    `${JSON.stringify(record, null, 2)}\n`,
    "utf8",
  );
}

export function shotPath(cellId: string): string {
  mkdirSync(SHOT_DIR, { recursive: true });
  return join(SHOT_DIR, `${cellId}.png`);
}

/** Deterministic JSON: object keys sorted at every depth, two-space indent, final newline. */
export function canonicalJson(value: unknown): string {
  const sort = (v: unknown): unknown => {
    if (Array.isArray(v)) return v.map(sort);
    if (v !== null && typeof v === "object") {
      return Object.fromEntries(
        Object.keys(v as Record<string, unknown>)
          .sort()
          .map((k) => [k, sort((v as Record<string, unknown>)[k])]),
      );
    }
    return v;
  };
  return `${JSON.stringify(sort(value), null, 2)}\n`;
}
