// ============================================================================
// SYNAPSE Chromatic - contrast + CVD audit report (Chromatic v3.0.0).
//
// Prints the WCAG/APCA audit of every contrast pair and non-text mark, the
// agent and meaning-role distinctness minima, for each of the four themes,
// and writes dist/contrast-report.html: a swatch sheet in normal vision and
// under deuteranopia / protanopia / tritanopia simulation, for the human
// review automation cannot certify. The pairs and roles come from
// tests/_load.mjs, the same definitions the suite gates on.
// ============================================================================
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { formatHex } from "culori";
import { wcag, apca } from "../build/contrast.mjs";
import { deltaEOK, simulateCvd, CVD_TYPES } from "../build/cvd.mjs";
import {
  AGENTS,
  CONTRAST_PAIRS,
  DISTINCT_ROLES,
  MEANINGS,
  NON_TEXT_PAIRS,
  ROOT,
  THEMES,
  rendered,
} from "../tests/_load.mjs";

const short = (p) => p.replace(/^color\./, "");
const minPairwise = (cols) => {
  let min = Infinity;
  for (let i = 0; i < cols.length; i++) for (let j = i + 1; j < cols.length; j++) min = Math.min(min, deltaEOK(cols[i], cols[j]));
  return min;
};

let out = "SYNAPSE Chromatic System - contrast + CVD audit\n";
out += "=".repeat(64) + "\n";

for (const theme of THEMES) {
  out += `\n[${theme}] text on background - WCAG ratio / APCA Lc (tier)\n`;
  for (const { text, surface, tier, themes } of CONTRAST_PAIRS) {
    if (!themes.includes(theme)) continue;
    const fg = rendered(text, theme);
    const bg = rendered(surface, theme);
    out += `  ${short(text).padEnd(22)} on ${short(surface).padEnd(22)} WCAG ${wcag(fg, bg).toFixed(2).padStart(6)}   APCA ${Math.abs(apca(fg, bg)).toFixed(1).padStart(6)} (${tier})\n`;
  }
  out += `[${theme}] non-text marks - WCAG ratio\n`;
  for (const { mark, surface } of NON_TEXT_PAIRS) {
    out += `  ${short(mark).padEnd(28)} on ${short(surface).padEnd(16)} ${wcag(rendered(mark, theme), rendered(surface, theme)).toFixed(2).padStart(6)}\n`;
  }
  for (const [label, paths] of [
    ["agent palette", AGENTS.map((a) => `color.agent.${a}`)],
    ["meaning roles", DISTINCT_ROLES],
  ]) {
    const cols = paths.map((p) => rendered(p, theme));
    out += `[${theme}] ${label} - min pairwise deltaEOK\n  normal       ${minPairwise(cols).toFixed(4)}\n`;
    for (const cvd of CVD_TYPES) out += `  ${cvd.padEnd(13)}${minPairwise(cols.map((c) => simulateCvd(c, cvd))).toFixed(4)}\n`;
  }
}
process.stdout.write(out);

// --- HTML swatch sheet ------------------------------------------------------
const swatch = (label, colour) => {
  const cells = [["normal", formatHex(colour)], ...CVD_TYPES.map((cvd) => [cvd, formatHex(simulateCvd(colour, cvd))])];
  const chips = cells
    .map(([n, hex]) => `<div class="chip"><span style="background:${hex}"></span><code>${n}</code></div>`)
    .join("");
  return `<tr><th>${label}</th><td><div class="row">${chips}</div></td></tr>`;
};
const section = (title, paths, theme) =>
  `<h2>${title} <small>(${theme})</small></h2><table>` +
  paths.map((p) => swatch(short(p), rendered(p, theme))).join("") +
  "</table>";

const agentPaths = [...AGENTS.map((a) => `color.agent.${a}`), "color.agent.rest"];
const meaningPaths = ["color.interactive.base", ...MEANINGS.flatMap((m) => [`color.${m}.fg`, `color.${m}.base`])];
const tierPaths = [1, 2, 3, 4].map((n) => `color.tier.${n}`);

const html = `<!doctype html>
<meta charset="utf-8"><title>SYNAPSE Chromatic - CVD swatch sheet</title>
<style>
 body{font:14px system-ui;margin:24px}
 h1{font-size:18px} h2{font-size:14px;margin-top:28px}
 small{opacity:.6}
 table{border-collapse:collapse;width:100%} th{text-align:left;padding:6px 12px 6px 0;font-weight:600;white-space:nowrap}
 td{padding:4px 0} .row{display:flex;gap:14px;flex-wrap:wrap}
 .chip{display:flex;flex-direction:column;align-items:center;gap:4px}
 .chip span{width:72px;height:40px;border-radius:6px;display:block;outline:1px solid #8888}
 code{font-size:12px;opacity:.65}
</style>
<h1>SYNAPSE Chromatic System - colour-vision-deficiency review sheet</h1>
<p>Each colour is shown in normal vision and under deuteranopia, protanopia and
tritanopia simulation, in each of the four themes. The 8 agents and the
meaning roles must stay tellable apart in every column. Colour is never the
sole channel (INV-CLR-011).</p>
${THEMES.map((t) => section("Agents", agentPaths, t) + section("Meaning roles", meaningPaths, t) + section("Decision tiers", tierPaths, t)).join("\n")}
`;
writeFileSync(join(ROOT, "dist", "contrast-report.html"), html, "utf8");
process.stdout.write("\nwrote dist/contrast-report.html (CVD swatch sheet)\n");
