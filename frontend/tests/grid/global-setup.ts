import { rmSync } from "node:fs";

import { GRID_OUT } from "./record";

/**
 * Start every grid run from an empty output tree. A record left over from an earlier
 * run would otherwise count as collected, and the comparator's partition check (G5)
 * could pass on evidence this run never produced.
 */
export default function globalSetup(): void {
  rmSync(GRID_OUT, { recursive: true, force: true });
}
