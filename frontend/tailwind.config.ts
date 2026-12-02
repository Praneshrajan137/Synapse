import type { Config } from "tailwindcss";

// Tailwind bound to the console's perceptual language (ADR-065; the class table is
// section 2.0 of .kiro/specs/perceptual-language/tasks.md).
//
// Every colour, radius, shadow, duration and easing below is a variable that
// src/styles/tokens.generated.css declares; the colour build writes that file with
// one block per theme (`[data-theme="light"]`, `"dark"`, `"light-hc"`, `"dark-hc"`).
// A colour variable holds sRGB channels, so `<alpha-value>` works with every role.
//
// The scales are REPLACED, not extended: a class outside the language generates no
// CSS. The grammar tests in src/lib/__tests__ fail on the retired names, because
// Tailwind ignores an unknown class silently.

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx,mdx}"],
  // `dark:` applies under both dark themes.
  darkMode: [
    "variant",
    '&:where([data-theme="dark"], [data-theme="dark"] *, [data-theme="dark-hc"], [data-theme="dark-hc"] *)',
  ],
  theme: {
    colors: {
      transparent: "transparent",
      current: "currentColor",
      inherit: "inherit",
      canvas: "rgb(var(--color-surface-canvas) / <alpha-value>)",
      surface: {
        DEFAULT: "rgb(var(--color-surface-panel) / <alpha-value>)",
        // Overlays only: dialogs, popovers, menus, the palette, toasts.
        raised: "rgb(var(--color-surface-raised) / <alpha-value>)",
        sunken: "rgb(var(--color-surface-sunken) / <alpha-value>)",
      },
      ink: {
        DEFAULT: "rgb(var(--color-text-primary) / <alpha-value>)",
        muted: "rgb(var(--color-text-secondary) / <alpha-value>)",
        subtle: "rgb(var(--color-text-tertiary) / <alpha-value>)",
        inverse: "rgb(var(--color-text-inverse) / <alpha-value>)",
      },
      border: {
        DEFAULT: "rgb(var(--color-border-subtle) / <alpha-value>)",
        strong: "rgb(var(--color-border-strong) / <alpha-value>)",
      },
      // Ordinal lightness, one neutral ramp (I-8; tier_router.py: 1 fast, 4 Monte Carlo).
      tier: {
        1: "rgb(var(--color-tier-1) / <alpha-value>)",
        2: "rgb(var(--color-tier-2) / <alpha-value>)",
        3: "rgb(var(--color-tier-3) / <alpha-value>)",
        4: "rgb(var(--color-tier-4) / <alpha-value>)",
      },
      // What the reader can act on: links, the primary action, selection.
      interactive: {
        DEFAULT: "rgb(var(--color-interactive-base) / <alpha-value>)",
        subtle: "rgb(var(--color-interactive-subtle) / <alpha-value>)",
      },
      focus: "rgb(var(--color-focus-ring) / <alpha-value>)",
      // The four meanings that earn colour. The plain name is the `.base` role, for
      // fills, dots and borders; `-fg` is text on canvas, panel or sunken surfaces;
      // `-subtle` is a tinted background.
      attention: {
        DEFAULT: "rgb(var(--color-attention-base) / <alpha-value>)",
        fg: "rgb(var(--color-attention-fg) / <alpha-value>)",
        subtle: "rgb(var(--color-attention-subtle) / <alpha-value>)",
      },
      fault: {
        DEFAULT: "rgb(var(--color-fault-base) / <alpha-value>)",
        fg: "rgb(var(--color-fault-fg) / <alpha-value>)",
        subtle: "rgb(var(--color-fault-subtle) / <alpha-value>)",
      },
      verified: {
        DEFAULT: "rgb(var(--color-verified-base) / <alpha-value>)",
        fg: "rgb(var(--color-verified-fg) / <alpha-value>)",
        subtle: "rgb(var(--color-verified-subtle) / <alpha-value>)",
      },
      degraded: {
        DEFAULT: "rgb(var(--color-degraded-base) / <alpha-value>)",
        fg: "rgb(var(--color-degraded-fg) / <alpha-value>)",
        subtle: "rgb(var(--color-degraded-subtle) / <alpha-value>)",
      },
      // Agent identity, rationed (INV-CLR-012: the hues are frozen).
      agent: {
        "demand-prophet": "rgb(var(--color-agent-demand-prophet) / <alpha-value>)",
        "routing-navigator": "rgb(var(--color-agent-routing-navigator) / <alpha-value>)",
        "inventory-sentinel": "rgb(var(--color-agent-inventory-sentinel) / <alpha-value>)",
        "freshness-guardian": "rgb(var(--color-agent-freshness-guardian) / <alpha-value>)",
        "pricing-oracle": "rgb(var(--color-agent-pricing-oracle) / <alpha-value>)",
        "disruption-shield": "rgb(var(--color-agent-disruption-shield) / <alpha-value>)",
        "supplier-trust": "rgb(var(--color-agent-supplier-trust) / <alpha-value>)",
        "sustainability-agent": "rgb(var(--color-agent-sustainability-agent) / <alpha-value>)",
        rest: "rgb(var(--color-agent-rest) / <alpha-value>)",
      },
    },
    // ADR-065 3.4: one text face and one mono face, self-hosted (public/fonts/FONTS.md).
    // Family names match the @font-face rules of styles/fonts.css. The fallback face is
    // a metric-matched local face that holds the text face's line boxes while its file
    // downloads.
    fontFamily: {
      sans: [
        '"Atkinson Hyperlegible Next"',
        '"Atkinson Hyperlegible Next Fallback"',
        "ui-sans-serif",
        "system-ui",
        "sans-serif",
      ],
      mono: ['"Atkinson Hyperlegible Mono"', "ui-monospace", "SFMono-Regular", "monospace"],
    },
    // ADR-065 3.4: two weights. Any other weight class generates no CSS.
    fontWeight: {
      normal: "400",
      semibold: "600",
    },
    // ADR-065 3.4: 12, 14, 16, 20, 24, 30 and 40 px. Nothing is smaller than 12 px.
    fontSize: {
      xs: ["0.75rem", { lineHeight: "1rem" }],
      sm: ["0.875rem", { lineHeight: "1.25rem" }],
      base: ["1rem", { lineHeight: "1.5rem" }],
      xl: ["1.25rem", { lineHeight: "1.75rem" }],
      "2xl": ["1.5rem", { lineHeight: "2rem" }],
      "3xl": ["1.875rem", { lineHeight: "2.25rem" }],
      "4xl": ["2.5rem", { lineHeight: "2.75rem" }],
    },
    // ADR-065 3.2: 4 px for controls, 6 px for panels, 8 px for overlays. `full`
    // draws dots and pills.
    borderRadius: {
      DEFAULT: "var(--radius-sm)",
      sm: "var(--radius-sm)",
      md: "var(--radius-md)",
      lg: "var(--radius-lg)",
      full: "9999px",
    },
    // Only overlays have depth; the high-contrast themes set this to none.
    boxShadow: {
      overlay: "var(--elevation-overlay)",
    },
    // No gradients (ADR-065 3.11): the gradient utilities are removed with the tokens.
    backgroundImage: {
      none: "none",
    },
    // ADR-065 3.5. Every transition defaults to the feedback motion.
    transitionDuration: {
      DEFAULT: "var(--motion-feedback)",
      0: "0ms",
      feedback: "var(--motion-feedback)",
      enter: "var(--motion-enter)",
      exit: "var(--motion-exit)",
      change: "var(--motion-change)",
    },
    transitionTimingFunction: {
      DEFAULT: "var(--ease-standard)",
      standard: "var(--ease-standard)",
      enter: "var(--ease-enter)",
      exit: "var(--ease-exit)",
      attention: "var(--ease-attention)",
    },
    // Two animations, and neither loops. `enter` plays once when a row or an
    // overlay arrives. `attention` pulses a pending review item for the number of
    // iterations the tokens set (3, which is 4.5 s at 0.67 Hz).
    keyframes: {
      enter: {
        from: { opacity: "0", transform: "translateY(-4px)" },
        to: { opacity: "1", transform: "translateY(0)" },
      },
      attention: {
        "0%, 100%": { opacity: "1" },
        "50%": { opacity: "0.45" },
      },
    },
    animation: {
      enter: "enter var(--motion-enter) var(--ease-enter) 1",
      attention:
        "attention var(--motion-attention) var(--ease-attention) var(--motion-attention-iterations)",
    },
    extend: {
      // Preflight draws every border in this colour when no border class names one.
      borderColor: {
        DEFAULT: "rgb(var(--color-border-subtle) / <alpha-value>)",
      },
      ringColor: {
        DEFAULT: "rgb(var(--color-border-strong) / <alpha-value>)",
      },
    },
  },
  plugins: [],
} satisfies Config;
