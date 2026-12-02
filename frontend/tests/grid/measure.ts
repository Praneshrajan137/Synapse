/**
 * The perceptual grid's measurements (ADR-065 section 3.13).
 *
 * Each runs in the rendered page and reports a count together with the evidence
 * behind it. None fails a test: the comparator judges the totals. A check that
 * cannot run throws, and the cell then has no record, which the comparator refuses
 * (absence of proof is never a pass, I-7).
 *
 * Every function passed to `page.evaluate` is self-contained, because Playwright
 * serialises its source into the page.
 */

import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";

import type { AxeViolation } from "./record";

/** WCAG 2.2 AA, as axe tags it. `wcag21aa` and `wcag22aa` are missing from the smoke suite. */
export const AXE_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"] as const;

export interface AxeResult {
  readonly nodes: number;
  readonly rules: number;
  readonly incomplete: number;
  readonly violations: readonly AxeViolation[];
}

export async function measureAxe(page: Page): Promise<AxeResult> {
  const results = await new AxeBuilder({ page }).withTags([...AXE_TAGS]).analyze();
  const violations: AxeViolation[] = results.violations.map((v) => ({
    id: v.id,
    impact: v.impact ?? null,
    nodes: v.nodes.length,
    targets: v.nodes.slice(0, 5).map((n) => String(n.target)),
  }));
  return {
    nodes: violations.reduce((sum, v) => sum + v.nodes, 0),
    rules: violations.length,
    incomplete: results.incomplete.length,
    violations,
  };
}

export interface TextResult {
  /** Elements whose own visible text renders below `minPx`. */
  readonly count: number;
  readonly minPx: number | null;
  readonly samples: ReadonlyArray<{
    readonly px: number;
    readonly tag: string;
    readonly text: string;
  }>;
}

/**
 * Rendered text size. SVG text is scaled by its screen transform, so 8 px text in a
 * chart drawn at 45% of its viewBox counts as the 3.6 px it renders at.
 */
export async function measureText(page: Page, minPx: number): Promise<TextResult> {
  return page.evaluate((min) => {
    const round = (n: number): number => Math.round(n * 100) / 100;
    const samples: Array<{ px: number; tag: string; text: string }> = [];
    const seen = new Set<Element>();
    let count = 0;
    let smallest = Number.POSITIVE_INFINITY;
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      const node = walker.currentNode as Text;
      if (node.data.trim().length === 0) continue;
      const el = node.parentElement;
      if (el === null || seen.has(el)) continue;
      seen.add(el);
      const style = getComputedStyle(el);
      if (style.visibility === "hidden" || style.display === "none") continue;
      const rect = el.getBoundingClientRect();
      // Collapsed and visually-hidden (sr-only, 1x1) text is not seen, so it is not counted.
      if (rect.width <= 1 || rect.height <= 1) continue;
      let px = Number.parseFloat(style.fontSize);
      if (!Number.isFinite(px)) continue;
      if (el instanceof SVGGraphicsElement) {
        const ctm = el.getScreenCTM();
        if (ctm !== null) px *= Math.sqrt(Math.abs(ctm.a * ctm.d - ctm.b * ctm.c));
      }
      smallest = Math.min(smallest, px);
      if (px < min - 0.01) {
        count += 1;
        if (samples.length < 15) {
          samples.push({
            px: round(px),
            tag: el.tagName.toLowerCase(),
            text: node.data.trim().slice(0, 40),
          });
        }
      }
    }
    return { count, minPx: Number.isFinite(smallest) ? round(smallest) : null, samples };
  }, minPx);
}

export interface TargetResult {
  /** Undersized targets that the WCAG 2.5.8 spacing exception does not rescue. */
  readonly count: number;
  readonly undersized: number;
  readonly targets: number;
  readonly samples: readonly string[];
}

/**
 * WCAG 2.5.8 Target Size (Minimum), approximated. A target is undersized below
 * 24x24 CSS px. It still passes if a 24 px circle centred on it meets no other
 * target and no other undersized target's circle. Inline links inside a run of
 * text are exempt. Disabled controls are not targets.
 */
export async function measureTargets(page: Page): Promise<TargetResult> {
  return page.evaluate(() => {
    const SELECTOR = [
      "a[href]",
      "button",
      'input:not([type="hidden"])',
      "select",
      "textarea",
      "summary",
      '[role="button"]',
      '[role="link"]',
      '[role="checkbox"]',
      '[role="radio"]',
      '[role="switch"]',
      '[role="tab"]',
      '[role="menuitem"]',
      '[role="option"]',
      '[role="slider"]',
      '[tabindex]:not([tabindex="-1"])',
    ].join(",");
    const describe = (el: Element): string => {
      const name = el.getAttribute("aria-label") ?? (el.textContent ?? "").trim().slice(0, 30);
      return `${el.tagName.toLowerCase()}${el.id ? `#${el.id}` : ""} "${name}"`;
    };
    interface Target {
      readonly el: Element;
      readonly r: DOMRect;
      readonly small: boolean;
    }
    const targets: Target[] = [];
    for (const el of Array.from(document.querySelectorAll(SELECTOR))) {
      if ((el as HTMLButtonElement).disabled === true) continue;
      if (el.getAttribute("aria-disabled") === "true") continue;
      const style = getComputedStyle(el);
      if (style.visibility === "hidden" || style.display === "none") continue;
      if (style.pointerEvents === "none") continue;
      const r = el.getBoundingClientRect();
      if (r.width <= 1 || r.height <= 1) continue;
      if (el.tagName === "A" && style.display === "inline") {
        const parentText = (el.parentElement?.textContent ?? "").trim().length;
        const ownText = (el.textContent ?? "").trim().length;
        if (parentText > ownText + 10) continue;
      }
      targets.push({ el, r, small: r.width < 23.99 || r.height < 23.99 });
    }
    const centre = (r: DOMRect): { x: number; y: number } => ({
      x: r.left + r.width / 2,
      y: r.top + r.height / 2,
    });
    const circleMeetsRect = (c: { x: number; y: number }, radius: number, r: DOMRect): boolean => {
      const dx = Math.max(r.left - c.x, 0, c.x - r.right);
      const dy = Math.max(r.top - c.y, 0, c.y - r.bottom);
      return dx * dx + dy * dy < radius * radius;
    };
    let count = 0;
    let undersized = 0;
    const samples: string[] = [];
    for (const t of targets) {
      if (!t.small) continue;
      undersized += 1;
      const c = centre(t.r);
      let fails = false;
      for (const o of targets) {
        if (o === t || o.el.contains(t.el) || t.el.contains(o.el)) continue;
        if (circleMeetsRect(c, 12, o.r)) {
          fails = true;
          break;
        }
        if (o.small) {
          const oc = centre(o.r);
          if (Math.hypot(c.x - oc.x, c.y - oc.y) < 24) {
            fails = true;
            break;
          }
        }
      }
      if (fails) {
        count += 1;
        if (samples.length < 15) {
          samples.push(`${describe(t.el)} ${Math.round(t.r.width)}x${Math.round(t.r.height)}`);
        }
      }
    }
    return { count, undersized, targets: targets.length, samples };
  });
}

export interface ReflowResult {
  /** Regions that scroll horizontally, other than data tables and maps (WCAG 1.4.10). */
  readonly regions: number;
  readonly offenders: readonly string[];
}

export async function measureReflow(page: Page): Promise<ReflowResult> {
  return page.evaluate(() => {
    const describe = (el: Element): string => {
      const cls = (el.getAttribute("class") ?? "")
        .split(/\s+/)
        .filter(Boolean)
        .slice(0, 3)
        .join(".");
      const label = el.getAttribute("aria-label");
      return `${el.tagName.toLowerCase()}${cls ? `.${cls}` : ""}${label ? ` "${label}"` : ""}`;
    };
    const offenders: string[] = [];
    let regions = 0;
    const docOverflow = document.documentElement.scrollWidth - document.documentElement.clientWidth;
    if (docOverflow > 1) {
      regions += 1;
      offenders.push(`document +${docOverflow}px`);
    }
    for (const el of Array.from(document.querySelectorAll<HTMLElement>("body *"))) {
      const overflowX = getComputedStyle(el).overflowX;
      if (overflowX !== "auto" && overflowX !== "scroll") continue;
      const extra = el.scrollWidth - el.clientWidth;
      if (extra <= 1) continue;
      if (el.closest("[data-reflow-exempt]") !== null) continue;
      if (el.querySelector("table, canvas") !== null) continue;
      regions += 1;
      if (offenders.length < 10) offenders.push(`${describe(el)} +${extra}px`);
    }
    return { regions, offenders };
  });
}

export interface MotionResult {
  /** Running animations whose iteration count is infinite. */
  readonly infiniteAnimations: number;
  readonly infiniteNames: readonly string[];
  /** Elements whose opacity, transform or filter changed while nothing happened. */
  readonly idleMovers: number;
  readonly movers: readonly string[];
  readonly sampledMs: number;
}

/**
 * Motion while idle. Call `startMotionSample`, wait with nothing driven, then call
 * `endMotionSample`. JavaScript-driven loops, such as framer-motion's, are invisible
 * to `document.getAnimations()`, so the sample compares computed styles as well.
 */
export async function startMotionSample(page: Page): Promise<void> {
  await page.evaluate(() => {
    const snapshot: Array<[Element, string]> = [];
    for (const el of Array.from(document.querySelectorAll("body *")).slice(0, 8000)) {
      if (el.closest("canvas") !== null) continue;
      const s = getComputedStyle(el);
      snapshot.push([el, `${s.opacity}|${s.transform}|${s.filter}`]);
    }
    (window as unknown as { __gridMotion?: Array<[Element, string]> }).__gridMotion = snapshot;
  });
}

export async function endMotionSample(page: Page, sampledMs: number): Promise<MotionResult> {
  const result = await page.evaluate(() => {
    const describe = (el: Element): string => {
      const cls = (el.getAttribute("class") ?? "")
        .split(/\s+/)
        .filter(Boolean)
        .slice(0, 3)
        .join(".");
      return `${el.tagName.toLowerCase()}${cls ? `.${cls}` : ""}`;
    };
    const snapshot = (window as unknown as { __gridMotion?: Array<[Element, string]> })
      .__gridMotion;
    if (snapshot === undefined)
      throw new Error("perceptual grid: endMotionSample before startMotionSample");
    const movers: string[] = [];
    let idleMovers = 0;
    for (const [el, before] of snapshot) {
      if (!el.isConnected) continue;
      const s = getComputedStyle(el);
      if (`${s.opacity}|${s.transform}|${s.filter}` !== before) {
        idleMovers += 1;
        if (movers.length < 15) movers.push(describe(el));
      }
    }
    const infinite = document.getAnimations().filter((a) => {
      if (a.playState !== "running") return false;
      const timing = a.effect?.getComputedTiming();
      return timing !== undefined && timing.iterations === Number.POSITIVE_INFINITY;
    });
    const infiniteNames = infinite
      .map((a) =>
        "animationName" in a ? String((a as CSSAnimation).animationName) : a.constructor.name,
      )
      .slice(0, 15);
    return { infiniteAnimations: infinite.length, infiniteNames, idleMovers, movers };
  });
  return { ...result, sampledMs };
}

/** Every `data-universal-state` value on the page, so a state cell's record says what rendered. */
export async function observedStates(page: Page): Promise<string[]> {
  return page.$$eval("[data-universal-state]", (els) =>
    els.map((el) => el.getAttribute("data-universal-state") ?? "").filter((s) => s.length > 0),
  );
}
