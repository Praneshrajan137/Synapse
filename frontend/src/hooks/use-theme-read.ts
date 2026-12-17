import { onThemeChange } from "@lib/css-tokens";
import { useEffect, useState } from "react";

/**
 * A value read from the colour roles, for renderers that cannot read CSS variables
 * (deck.gl, MapLibre, Sigma). `read` runs on mount and again each time
 * `<html data-theme>` changes, and its result is state, so the caller re-renders with
 * the colours of the theme now applied.
 *
 * Both reads happen while React renders, so a `TokenUnavailableError` reaches the
 * nearest error boundary instead of leaving the old theme's colours on screen. Pass
 * a module-level function: a new `read` on every render would resubscribe on every
 * render.
 */
export function useThemeRead<T>(read: () => T): T {
  const [value, setValue] = useState<T>(read);
  useEffect(() => onThemeChange(() => setValue(() => read())), [read]);
  return value;
}

/** The theme `<html data-theme>` names now, or null before one is applied. */
export function readThemeAttribute(): string | null {
  return typeof document === "undefined"
    ? null
    : document.documentElement.getAttribute("data-theme");
}
