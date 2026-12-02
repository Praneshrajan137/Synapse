# SYNAPSE Chromatic System

The colour core for the SYNAPSE console and the public site: OKLCH design tokens
for four themes, compiled into CSS, TypeScript, JSON and a Tailwind preset.
Version 3.0.0 is governed by
[ADR-065](../../docs/adr/ADR-065-the-perceptual-language.md) (section 3.2 for
roles, 3.3 for confidence, 3.5 for motion), which supersedes ADR-048. The OKLCH
method itself is [ADR-025](../../docs/adr/ADR-025-oklch-perceptual-color-system.md).

## What colour means

Colour means attention, and few things earn it.

| Role | Tokens | Meaning |
|------|--------|---------|
| Neutral | `surface.*`, `text.*`, `border.*` | Everything else, the brand included. One ramp at H 260 with C at most 0.006 |
| Attention | `attention.{fg,base,subtle}` | A person is needed, including confidence below the 0.80 gate |
| Fault | `fault.{fg,base,subtle}` | Something failed or is wrong |
| Verified | `verified.{fg,base,subtle}` | Checked against evidence. "Live" and "healthy" stay neutral |
| Degraded | `degraded.{fg,base,subtle}` | Running on reduced information; its chroma stays drained |
| Interactive | `interactive.{base,subtle}`, `focus.ring` | What you can act on |
| Agent identity | `agent.<name>`, `agent.rest` | Who; hue frozen per agent, used only on marks that stand for an agent |
| Tier | `tier.1` to `tier.4` | Decision tier as ordinal lightness, no hue (I-8) |

`fg` is text on canvas, panel and sunken surfaces, `base` a fill, dot or border,
and `subtle` a tinted background. In the high-contrast themes `base` equals `fg`
and `subtle` is the canvas, so a `border.strong` outline replaces the fill.

Confidence is a step, not a gradient: `confidenceRole(v)` is `attention` below
0.80, `neutral` at or above it, and `unknown` when `v` is not a finite number.

## Themes

`light`, `dark`, `light-hc` and `dark-hc`, set as `<html data-theme>`. Without a
`data-theme` the page follows `prefers-color-scheme` and `prefers-contrast`, and
is light when the OS states no preference. A token may give one value for every
theme, or `light` and `dark` plus optional `light-hc` and `dark-hc`; a missing
high-contrast branch inherits `light` or `dark`. A branch named after no theme
fails the build.

## Layout

```
color-system.spec.yml     the INV-CLR invariants and thresholds; every id needs a test
tokens/                   DTCG token JSON: primitives -> agents -> semantic
build/                    resolve | contrast | cvd | build  (culori only)
dist/                     GENERATED, committed: tokens.css / .ts / tailwind-preset.cjs / .json
tests/                    the colour suite, by testing layer
features/                 Gherkin behaviour specs, mapped to the test files
scripts/                  spec coverage, test scaffolder, contrast report, hex lint, licence audit
schema/                   JSON Schemas for the spec and the token files
```

## Build and verify

```bash
npm run build            # tokens/ -> dist/ and frontend/src/styles/tokens.generated.css
npm run verify           # build + spec coverage + the colour suite
npm run contrast:report  # WCAG/APCA audit + dist/contrast-report.html
```

The build is deterministic (INV-CLR-010). CI's `chromatic-color-gates` job
rebuilds and fails when `dist/` or `frontend/src/styles/tokens.generated.css`
differs from what is committed, then uploads both as the `chromatic-generated`
artifact. Commit the files from that artifact; never edit a generated file by
hand.

## Outputs

- **`dist/tokens.css`**, and a byte-identical copy at
  `frontend/src/styles/tokens.generated.css` for the console. Every colour role
  `color.a.b` is `--color-a-b`, holding sRGB channels, so a style writes
  `rgb(var(--color-a-b))` or `rgb(var(--color-a-b) / 0.4)`. Each theme block
  also sets `--interaction-hover-alpha`, `--focus-ring-width`,
  `--elevation-overlay` and `color-scheme`. One `:root` block holds the
  theme-free scalars: `--motion-*`, `--ease-*`, `--radius-*` and
  `--factor-agentstate-*`. Reduced motion sets every duration to `0ms` and
  `--motion-attention-iterations` to 0; forced colours turn hover tints off and
  draw focus in `Highlight`.
- **`dist/tokens.ts`**: `THEMES`, `Theme`, the `tokens` map (`css`, `hex` and
  `rgb` per theme), `AGENTS`, `agentVar()`, `agentRgb()` and `tierRgb()` (both
  take a theme), `CONFIDENCE_GATE`, `confidenceZone()` and `confidenceRole()`.
- **`dist/tailwind-preset.cjs`**: colours as `rgb(var(--color-...) / <alpha-value>)`,
  so opacity modifiers work, plus radius, duration, easing and the `overlay`
  shadow bound to their variables.
- **`dist/tokens.json`**: every emitted token resolved in all four themes, with
  its OKLCH value, CSS string, hex and `rgb255`. The suite reads this file.

## Rules

- No raw hex, `rgb()`, `hsl()` or other colour literal in `frontend/src/**`:
  colour reaches a component only through a token (INV-CLR-009, the `no-raw-hex`
  hook).
- The 8 agent hues are **frozen** (INV-CLR-012). An agent's lightness may move
  only to reach 3:1 against canvas and panel; changing a hue needs a version bump
  and an ADR supersede note.
- Every `INV-CLR` invariant has a test (`npm run spec:coverage`).
- Colour is never the only carrier of meaning: pair it with a word, glyph or
  form (INV-CLR-011).
