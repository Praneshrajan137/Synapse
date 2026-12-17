// The bridge from the generated colour roles to code that cannot read CSS.
//
// deck.gl takes numeric RGBA tuples, the MapLibre style takes colour strings in its
// paint JSON, and Sigma's WebGL programs parse only hex or comma-separated channel
// strings. None of them can resolve a CSS variable. This module reads a role's computed
// value on <html> at call time, so the result follows `<html data-theme>`, and it
// refuses rather than guesses: a role that is missing or malformed throws a typed
// `TokenUnavailableError`, and no colour is ever invented here (I-7).
//
// The roles are the colour variables of `src/styles/tokens.generated.css` (ADR-066
// 3.2). Each holds sRGB channels "R G B"; CSS uses it as rgb(var(--color-surface-canvas)).

/** Every colour role the generated token file declares in each theme block. */
export const COLOR_ROLES = [
  "surface-canvas",
  "surface-panel",
  "surface-raised",
  "surface-sunken",
  "text-primary",
  "text-secondary",
  "text-tertiary",
  "text-inverse",
  "border-subtle",
  "border-strong",
  "tier-1",
  "tier-2",
  "tier-3",
  "tier-4",
  "interactive-base",
  "interactive-subtle",
  "focus-ring",
  "attention-fg",
  "attention-base",
  "attention-subtle",
  "fault-fg",
  "fault-base",
  "fault-subtle",
  "verified-fg",
  "verified-base",
  "verified-subtle",
  "degraded-fg",
  "degraded-base",
  "degraded-subtle",
  "agent-demand-prophet",
  "agent-routing-navigator",
  "agent-inventory-sentinel",
  "agent-freshness-guardian",
  "agent-pricing-oracle",
  "agent-disruption-shield",
  "agent-supplier-trust",
  "agent-sustainability-agent",
  "agent-rest",
] as const;

export type ColorRole = (typeof COLOR_ROLES)[number];

/** sRGB channels, each in [0, 255]. */
export type Rgb = [number, number, number];

/** Why a role could not be read: it is not set, or it is not three channels. */
export type TokenFailure = "missing" | "unparseable";

/** The CSS variable that holds a role: `surface-canvas` is `--color-surface-canvas`. */
export function roleVariable(role: ColorRole): string {
  return `--color-${role}`;
}

/**
 * A colour role that cannot be read. The caller has no colour to draw with, so the
 * honest outcome is a loud failure, not a default.
 */
export class TokenUnavailableError extends Error {
  readonly role: ColorRole;
  readonly variable: string;
  readonly failure: TokenFailure;
  readonly value: string;

  constructor(role: ColorRole, failure: TokenFailure, value: string) {
    const variable = roleVariable(role);
    super(
      failure === "missing"
        ? `${variable} is not set on <html>: tokens.generated.css is not loaded`
        : `${variable} is "${value}", not three sRGB channels "R G B"`,
    );
    this.name = "TokenUnavailableError";
    this.role = role;
    this.variable = variable;
    this.failure = failure;
    this.value = value;
  }
}

const CHANNEL = /^\d{1,3}(?:\.\d+)?$/;

function channel(text: string | undefined): number | null {
  if (text === undefined || !CHANNEL.test(text)) return null;
  const value = Number(text);
  return value <= 255 ? value : null;
}

function parseChannels(value: string): Rgb | null {
  const parts = value.split(/\s+/);
  if (parts.length !== 3) return null;
  const r = channel(parts[0]);
  const g = channel(parts[1]);
  const b = channel(parts[2]);
  return r === null || g === null || b === null ? null : [r, g, b];
}

function readVariable(name: string): string {
  if (typeof document === "undefined") return "";
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

/**
 * The sRGB channels a role holds right now, read from the computed style of <html>.
 * Throws `TokenUnavailableError` when the variable is missing or is not "R G B".
 */
export function readRoleRgb(role: ColorRole): Rgb {
  const value = readVariable(roleVariable(role));
  if (value === "") throw new TokenUnavailableError(role, "missing", value);
  const rgb = parseChannels(value);
  if (rgb === null) throw new TokenUnavailableError(role, "unparseable", value);
  return rgb;
}

function hexByte(value: number): string {
  if (!Number.isFinite(value) || value < 0 || value > 255) {
    throw new RangeError(`colour channel ${value} is outside [0, 255]`);
  }
  return Math.round(value).toString(16).padStart(2, "0");
}

/** Channels as a `#rrggbb` string, the form both MapLibre and Sigma's WebGL programs parse. */
export function hexColor(rgb: Readonly<Rgb>): string {
  return `#${hexByte(rgb[0])}${hexByte(rgb[1])}${hexByte(rgb[2])}`;
}

/** Channels plus an opacity in [0, 1], as a `#rrggbbaa` string. */
export function hexColorWithAlpha(rgb: Readonly<Rgb>, alpha: number): string {
  if (!Number.isFinite(alpha) || alpha < 0 || alpha > 1) {
    throw new RangeError(`opacity ${alpha} is outside [0, 1]`);
  }
  return `${hexColor(rgb)}${hexByte(alpha * 255)}`;
}

/**
 * Calls `callback` each time `<html data-theme>` changes to a different value, so a
 * caller holding colours read through `readRoleRgb` knows to read them again. Setting
 * the attribute to the value it already has is not a change. Returns the function that
 * stops listening.
 */
export function onThemeChange(callback: (theme: string | null) => void): () => void {
  if (typeof document === "undefined" || typeof MutationObserver === "undefined") {
    return () => undefined;
  }
  const root = document.documentElement;
  let current = root.getAttribute("data-theme");
  const observer = new MutationObserver(() => {
    const next = root.getAttribute("data-theme");
    if (next === current) return;
    current = next;
    callback(next);
  });
  observer.observe(root, { attributes: true, attributeFilter: ["data-theme"] });
  return () => observer.disconnect();
}
