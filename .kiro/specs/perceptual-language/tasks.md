# Tasks: the console's perceptual language (ADR-066)

The design lives in `docs/adr/ADR-066-the-perceptual-language.md`. This file is the ledger: each task's body, its acceptance check, and its state.

**Rules**
- A task is discharged (`[x]`) only when the CI check it names has passed on a pushed commit. Authored but not discharged is `[~]`; `[~]` counts zero.
- Exactly one agent executes: the main session. Authoring agents write files and run nothing.
- Every number here is measured in CI or read in code, never typed in as a target result. A ratchet baseline comes from a CI artifact.
- Each stage is one PR from a fresh branch. Edits to the FE-INV registry and tests ride with the code they cover (G2).

## Stage 1: Eyes (branch `feat/perceptual-language`, PR 1)

- [x] 1.1 **Grid runner.** Write `frontend/playwright.grid.config.ts` and `frontend/tests/grid/**`: the cell list, the spec, the per-cell checks, the per-cell JSON, and the comparator.
  - The per-cell checks are axe (wcag2a, wcag2aa, wcag21a, wcag21aa, wcag22aa), smallest rendered text, interactive targets under 24 px, two-way scroll at narrow widths, and running infinite animations.
  - Demo: the job log prints the planned and collected cell counts, and the job fails if they differ.
  - *Authored 2026-12-02.* Files: `cells.ts`, `measure.ts`, `record.ts`, `grid.spec.ts`, `global-setup.ts` and `compare.ts` under `tests/grid/`, the config, and the `test:grid` and `grid:compare` scripts.
  - Planned cells: 168. That is 14 surfaces × 3 themes × 3 widths = 126; 6 fault states × 2 themes = 12; 2 surfaces × 7 emulations × 2 themes = 28; 1 throttled cell; 1 self-test.
  - Motion is measured two ways. Infinite animations come from `document.getAnimations()`. Elements moving while idle are found by comparing computed opacity, transform and filter 800 ms apart, which also sees framer-motion's JavaScript-driven loops.
  - Local checks: `biome check` clean, and a scoped `tsc --noEmit` over the grid files and their imports is clean (2.3 s). Not yet executed: CI only.
  - *Discharged* by CI runs 46807953676 (procedure 1) and 46831296457 (procedure 2): 168 planned, 168 collected, and the log prints both counts. Procedure 2 measures `/login` without a session (cell id `sign-in`) and waits for a still DOM; `GRID_PROCEDURE_VERSION` makes a change of method refuse the old baseline instead of reading as a rise or fall.
- [x] 1.2 **Seeds.** Add harness scenarios so that every primary surface renders populated, and Overview and Review render these states: not receiving, degraded, review pending, failed read.
  - *Authored with the existing scenarios only.* No new scenario was needed, and adding a JTBD scenario would change the scorecard's job set.
  - State cells: offline, http-503 (degraded), schema-violation (failed read) and ws-flap (reconnecting) on Overview; offline and http-503 on Review. Review's populated cells show a pending escalation. An Overview fault cell fails unless its universal state renders.
  - Gaps, stated rather than faked:
    - No scenario declares PricingUpdate or FreshnessAlert, so Markets' pricing and freshness tables render empty.
    - A posture with open breakers (the DegradedBanner) is not seedable with today's harness. The 503 cell shows data degradation, not posture degradation.
  - *Discharged* by run 46831296457: all 12 state cells passed, and each Overview fault cell fails unless its universal state renders.
- [x] 1.3 **CI job.** Add the `perceptual-grid` job and a `workflow_dispatch` trigger to `.github/workflows/frontend.yml`. Declare its blocking steps where the repository requires it, and regenerate `docs/state/GATE_SURFACE.md`.
  - *Authored.* The job has no `needs`, so it runs even when unit tests are red. Its two run steps are declared blocking in `blocking-steps.yaml` (requirement ADR-066), and `GATE_SURFACE.md` is regenerated.
  - Local results: `actionlint` clean; `workflow_shape_truth` and `gate_surface --check` pass; `required_checks_truth`, `command_path_truth`, `task_claim_truth` and `ratchet_truth` pass.
  - *Discharged:* the job ran on PR #122 (runs 46807953676, 46818923908 and 46831296457) and failed the PR when its comparator failed. It is pinned to `ubuntu-24.04`, as PR #114 pins the others, because Playwright does not support chromium on `ubuntu-latest` (26.04).
- [x] 1.4 **The check can fail.** A self-test cell renders planted low-contrast text, and the run fails unless axe reports it.
  - *Authored:* `selftest--planted-low-contrast`, text at about 1.26:1.
  - *Discharged* by run 46831296457: axe reported the planted node (1 `color-contrast` node, kept out of the totals). Run 46818923908 also showed the comparator failing a rise: `axeNodes` rose by 1 on the old login cell.
- [x] 1.5 **Baseline.** `frontend/spec/grid/baseline.json` is committed from the comparator's CI candidate, never typed. A later run that raises any total fails.
  - Committed unedited from run 46831296457's candidate (procedure 2, 168 cells): `axeNodes` 1380, `smallText` 8024, `smallTargets` 453, `reflowRegions` 45, `infiniteAnimations` 397, `idleMovers` 397. The procedure-1 baseline from run 46807953676 it replaces was refused by the comparator as not comparable.
  - Discharges when the next grid run on this branch compares against it and passes.
  - *That run failed, and the failure was the measurement's:* run 46834620545, on a commit that changed only documents and this file, measured `axeNodes` 1387 against 1380, and every extra node sat on an `.animate-demo-pulse` element, whose contrast depends on the animation frame axe samples. Procedure 3 cancels every running animation after the motion sample, so the static checks read resting styles. The procedure-2 baseline is replaced by the first procedure-3 candidate, and 1.5 discharges when a later run passes against that.
  - Procedure 3's first run (46840348141) still disagreed with the earlier runs by one looping animation on one cell, because a queue row's state depended on wall-clock time. Procedure 4 fixes the page clock at one instant and waits for every finite animation to end before the motion sample. Its first run, 46842823739, is committed as the baseline: `axeNodes` 1369, `smallText` 8024, `smallTargets` 453, `reflowRegions` 45, `infiniteAnimations` 397, `idleMovers` 397. 1.5 discharges when the next run on unchanged code passes against it.
  - *Discharged:* run 46844217587, on a commit that changed only this file, the ADR and the baseline, measured all six totals equal to the baseline and printed "OK: no total rose". The comparator failing a rise was shown by run 46818923908.
- [x] 1.6 **Eyes used.** The main session downloads the artifact and reads the screenshots. It records the start column of the ADR's calibration table from the measured totals.
  - *Discharged:* the screenshots of run 46807953676 were read. The offline-state cell shows "Firehose live" and every agent "LIVE" in green while the browser is offline, which renders ADR claims 3 to 5. The measured start is the table after ADR-066 section 2's calibration table, from run 46831296457.

## Stage 2: Foundation (branch `feat/perceptual-foundation`, stacked on stage 1, PR 2)

### 2.0 The contract every stage-2 author follows

**Theme ids** are `light`, `dark`, `light-hc` and `dark-hc`, set as `<html data-theme>`. The persisted choice is one of `system`, `light`, `dark`, `light-hc` and `dark-hc`, with `system` as the default. `system` resolves from `prefers-color-scheme` and `prefers-contrast`. A persisted old value `hc` migrates to `dark-hc`.

The theme menu labels are:

| Choice | Label |
|---|---|
| `system` | "Match system" |
| `light` | "Light" |
| `dark` | "Dark" |
| `light-hc` | "Light, high contrast" |
| `dark-hc` | "Dark, high contrast" |

**CSS variables** come only from the generated `frontend/src/styles/tokens.generated.css`.
- A colour role `color.a.b` becomes `--color-a-b`, holding sRGB channels `R G B`. Use it as `rgb(var(--color-a-b))` or `rgb(var(--color-a-b) / 0.4)`.
- The roles are:
  - `surface-canvas`, `surface-panel`, `surface-raised`, `surface-sunken`
  - `text-primary`, `text-secondary`, `text-tertiary`, `text-inverse`
  - `border-subtle`, `border-strong`
  - `tier-1` to `tier-4`
  - `interactive-base`, `interactive-subtle`
  - `focus-ring`
  - `attention-fg`, `attention-base`, `attention-subtle`
  - `fault-fg`, `fault-base`, `fault-subtle`
  - `verified-fg`, `verified-base`, `verified-subtle`
  - `degraded-fg`, `degraded-base`, `degraded-subtle`
  - `agent-<kebab name>` for each of the eight agents, and `agent-rest`
- Scalars:
  - `--motion-feedback` 80ms, `--motion-enter` 160ms, `--motion-exit` 120ms, `--motion-change` 900ms, `--motion-attention` 1500ms, `--motion-attention-iterations` 3
  - `--ease-standard`, `--ease-enter`, `--ease-exit`, `--ease-attention`
  - `--radius-sm` 4px, `--radius-md` 6px, `--radius-lg` 8px
  - `--elevation-overlay`
  - `--interaction-hover-alpha`
  - `--focus-ring-width`, 2px, or 3px in the high-contrast themes

No `--syn-*` variable exists after this stage.

**Tailwind colour classes** (`bg-`, `text-`, `border-`, `ring-`, `fill-`, `stroke-`, `from-` and so on):

| Class | Role |
|---|---|
| `canvas` | surface.canvas |
| `surface` | surface.panel |
| `surface-raised` | surface.raised, for overlays only |
| `surface-sunken` | surface.sunken |
| `ink` | text.primary |
| `ink-muted` | text.secondary |
| `ink-subtle` | text.tertiary |
| `ink-inverse` | text.inverse |
| `border` | border.subtle |
| `border-strong` | border.strong |
| `tier-1` to `tier-4` | tier |
| `interactive`, `interactive-subtle` | interactive |
| `focus` | focus.ring |
| `attention`, `attention-fg`, `attention-subtle` | attention |
| `fault`, `fault-fg`, `fault-subtle` | fault |
| `verified`, `verified-fg`, `verified-subtle` | verified |
| `degraded`, `degraded-fg`, `degraded-subtle` | degraded |
| `agent-<kebab name>`, `agent-rest` | agent identity |

The plain name (`attention`, `fault` and so on) is the `.base` role, for fills, dots and borders. Use `-fg` for text on canvas, panel or sunken surfaces, and `-subtle` for tinted backgrounds.

**Retired classes, and what replaces them.** Decide each use by its meaning. The second column is the default.

| Retired | Replace with |
|---|---|
| `surface-overlay` | `surface-raised` when the element is an overlay (dialog, popover, menu, palette, toast); otherwise `surface` |
| `surface-raised` used for hover, a selected row or a nested card | hover: the `syn-hover` class; selected: `bg-interactive-subtle`; nested card: `syn-card` |
| `signal-danger` | `fault` (`text-fault-fg`, `bg-fault-subtle`, `bg-fault` for dots, `border-fault`) |
| `signal-warning` | `attention` (same pattern). Use `degraded` when the meaning is "running on reduced information" |
| `signal-success` | `verified`, but only when the state was checked against evidence: chain verified, outcome confirmed, audit row recorded. Otherwise neutral (`text-ink-muted`, no colour). "Live", "connected", "up" and "healthy" are neutral |
| `signal-info` | neutral (`text-ink-muted`). Use `interactive` for a link, selection or action |
| `confidence-ok` | neutral |
| `confidence-warn`, `confidence-risk` | `attention` when it marks confidence below a gate. Otherwise by meaning: `fault` for a failure, `degraded` for reduced information |
| `state-degraded` | `degraded` |
| `state-synthetic` | neutral text plus a dashed form: `border border-dashed border-border-strong text-ink-muted` |
| `accent`, `brand` | `interactive` for a link, focus, selection or the active-nav marker; otherwise neutral. The logo is drawn in `ink` |
| `bg-gradient-confidence` | removed. Show confidence with the confidence track |

**Inline styles that use old variables:**

| Old | New |
|---|---|
| `--syn-canvas` | `--color-surface-canvas` |
| `--syn-surface` | `--color-surface-panel` |
| `--syn-surface-raised`, `--syn-overlay` | `--color-surface-raised` |
| `--syn-surface-sunken` | `--color-surface-sunken` |
| `--syn-ink` | `--color-text-primary` |
| `--syn-ink-muted` | `--color-text-secondary` |
| `--syn-ink-subtle` | `--color-text-tertiary` |
| `--syn-ink-inverse` | `--color-text-inverse` |
| `--syn-border` | `--color-border-subtle` |
| `--syn-border-strong` | `--color-border-strong` |
| `--syn-tier-N` | `--color-tier-N` |
| `--syn-brand`, `--syn-accent` | `--color-interactive-base` |
| `--syn-signal-*`, `--syn-confidence-*` | the role from the class table |
| `var(--syn-agent-x)` | `rgb(var(--color-agent-x))` |
| `var(--syn-neutral-mix)` | `rgb(var(--color-agent-rest))` |
| `var(--syn-state-degraded)` | `rgb(var(--color-degraded-base))` |
| `var(--syn-state-synthetic)` | removed |

**Removed from `lib/chromatics.ts`:** `confidenceColor`, the confidence stops, `vsupChromaFactor`, `degradedStateColor` and `syntheticStateColor`.

**Added:** `confidenceRole(value)`, which returns:
- `"attention"` below `CONFIDENCE_GATE.high`, 0.80;
- `"neutral"` at or above it;
- `"unknown"` when the value is not finite.

`CONFIDENCE_GATE` and `confidenceZone` stay. Every confidence cut-off anywhere in `src` comes from `CONFIDENCE_GATE`.

**Type:**

| Old | New |
|---|---|
| `text-2xs`, and arbitrary sizes under 12 px (`text-[0.6rem]`, `text-[8px]`, `text-[10px]`, SVG `fontSize` under 12) | `text-xs` (12 px) |
| `text-lg` | `text-xl` for a heading; `text-base` otherwise |
| `text-5xl` | `text-4xl` |
| `text-display-sm` | `text-xl` |
| `text-display-md` | `text-2xl` |
| `text-display-lg` | `text-3xl` |
| `text-display-xl`, `text-display-2xl` | `text-4xl` |
| `font-display` | removed (the sans face). Headings keep `font-semibold` |
| `font-medium`, `font-bold` | `font-semibold` |
| `uppercase` together with letter-spacing (`tracking-wide`, `tracking-wider`, `tracking-[…]`) on labels | remove both. Write the source text in sentence case |
| `font-mono` | keep, for ids, hashes and code only. Numbers use the sans face with `tabular-nums` |

The resulting scale is `xs` 12/16, `sm` 14/20, `base` 16/24, `xl` 20/28, `2xl` 24/32, `3xl` 30/36 and `4xl` 40/44.

**Depth, radius and focus:**
- Remove `shadow-e0` to `shadow-e4`. Overlay components (Radix dialog, popover, dropdown and tooltip content, the command palette, the toaster) use `shadow-overlay`.
- `syn-card-raised` and `syn-hero` become `syn-card`.
- `rounded-xs` becomes `rounded-sm`, and `rounded-xl` becomes `rounded-lg`.
- Delete `shadow-focus`, `focus-visible:shadow-focus` and `focus-visible:outline-none`. `global.css` draws one focus outline for every element.

**Motion:**
- Remove these, and replace them with the static channel they decorated:
  - `animate-pulse-confidence`, `animate-breathe`, `animate-demo-pulse`
  - `animate-urgent-pulse`, `animate-shimmer`, `animate-pulse`
  - `animate-fade-in`
  - every framer-motion `repeat: Infinity`
- `animate-arrive` becomes `animate-enter`, which plays once.
- A pending-review indicator (the queue's pending dot, and the attention dot for an escalation) gets `animate-attention`, which runs three iterations.
- Durations:

  | Old | New |
  |---|---|
  | `duration-instant` | `duration-0` |
  | `duration-fast` | `duration-feedback` |
  | `duration-medium`, `duration-slow`, `duration-arrive` | `duration-enter` |
  | `duration-urgent` | removed |

- Easings:

  | Old | New |
  |---|---|
  | `ease-emphasized` | `ease-exit` |
  | `ease-entrance` | `ease-enter` |

- `transition-all` becomes `transition-colors` or `transition-opacity`.
- Width and height transitions on bars and meters are removed, because values never tween.

**Honesty marks:**
- `SyntheticBadge`: neutral, a dashed border, the glyph ◌ and the text "Demo traffic". It never moves.
- `InitiatorBadge`:
  - autonomous: neutral, a solid border, ⟳, "Self-initiated";
  - synthetic: as `SyntheticBadge`;
  - operator: no badge.
- `ConfidenceChip`:
  - always the two-decimal number;
  - `data-zone` is set to `low`, `escalation` or `autonomous`;
  - below 0.80: `text-attention-fg bg-attention-subtle`;
  - otherwise: `text-ink-muted bg-surface-sunken`;
  - a non-finite value renders "—" with the accessible name "Confidence unknown".
- The confidence gauge draws a 0 to 1 track with ticks at 0.70 and 0.80 and a marker, instead of an angle.

**Badge tones** become `neutral | attention | fault | verified | degraded | interactive`.

### 2.1 to 2.8

- [x] 2.1 **Colour system v3** (`design-system/color/**` and the chromatic job in `ci.yml`). Includes:
  - roles and values from ADR-066 section 3.2;
  - four resolved themes;
  - the generated console file;
  - invariants changed as the ADR's table says;
  - `lint-hex` extended;
  - version 3.0.0;
  - the CI artifact of generated files.

  Demo: the chromatic job runs every listed invariant over four themes.
  - *Discharged:* the colour suite passed 101 of 101 in CI runs 46819319126 and 46835038531 (chromatic job, version 3.0.0), and `lint-hex` over `frontend/src` printed "OK: no colour literals" in the second. The lightness values the gates moved from the ADR's targets are listed in ADR-066 3.2.
- [x] 2.2 **Generated files committed** from the chromatic job's artifact, after which `git diff --exit-code` passes on `dist/` and on `frontend/src/styles/tokens.generated.css`.
  - *Discharged:* committed unedited from run 46819319126's `chromatic-generated` artifact; the freshness step passed in run 46835038531.
- [x] 2.3 **Frontend foundation.** Covers:
  - `tailwind.config.ts` and `src/styles/**`;
  - the theme store and the theme menu;
  - `providers.tsx` and `index.html`;
  - `lib/chromatics.ts`, `lib/confidence.ts`, `lib/agent-identity.ts` and the new `lib/css-tokens.ts`;
  - the WebGL and MapLibre palettes, read from CSS variables at runtime;
  - `lib/supply-graph.ts`.
  - *Discharged* by frontend run 46835038785 (head db312c6): typecheck and all 865 unit tests in 148 files passed, among them the css-tokens, deck palette, basemap, supply-graph and theme store tests.
- [x] 2.4 **Design-system components migrated.** Covers `src/design-system/**` and `src/visualization/**`, their tests and stories, and the FE-INV registry entries 004, 007, 034, 036, 040, 050 and 072, plus the `tokens.css` path.
- [x] 2.5 **Screens migrated.** Covers `src/surfaces/**`, `src/app/**`, `src/hooks/**`, `src/state/**` and the rest of `src/lib/**`, the e2e specs, and the effectiveness scenarios that copy colours.
  - *2.4 and 2.5, measured so far* (commits 604d983 to db312c6): run 46835038785 passed the typecheck, the spec and e2e typecheck, Biome and every unit test, and its grid found no total risen over the 125 cells the stage 1 baseline shares (procedure 2). The new EscalationCardFocus test failed once, at 0.79, and that failure was the registry's: FE-INV-007's rule is the 0.70 gate.
  - *Not yet executed:* every Playwright e2e spec, the visual gate and the effectiveness harness. They failed to start on ubuntu 26.04 (PR #114); stage 1 now carries #114's pin, so they run once that merge reaches this branch. 2.4 and 2.5 discharge when they pass.
  - *Discharged* by frontend run 46842869270 (head b825ba9): Playwright E2E + axe, the visual gate, the effectiveness harness, the build and size budget and the mobile Lighthouse budget passed, with the unit suite. The FE-INV coverage job fails on six invariants with no executed assertion (010, 011, 022, 029, 056, 063), the same six on stage 1's unchanged console (run 46840348141), so stage 2 neither caused nor fixed them; the effectiveness ratchet fails on the same pre-existing unstamped baseline rows on both.
  - Found by reading the grid's screenshots, and fixed: the attention beacon drew "6 need you" in the fault role, because it took its tone from severity (860e457).

**RESUME NOTE for 2.4 and 2.5 (2026-12-02).** The agents of batch 1 (5 dispatched) stopped before finishing: four on the usage limit, and 2.1 timed out after 60 minutes. Their partial work is parked at commit `73dd0ed` on `feat/perceptual-foundation`.

Measured from `git diff --stat`:
- 42 files under `frontend/src`, +857 / −544 lines.
- Directories touched: `app/`; the design-system primitives and five compounds (ConfidenceChip, ConfidenceGauge, InitiatorBadge, SyntheticBadge, plus a story and a test); and the screens `mission-control`, `override-cockpit`, `decision-theater`, `council-theater`, `audit-vault` and `autonomy`.
- They import `THEME_CHOICES` and `confidenceRole`, which do not exist yet (2.3 writes them). Until then the files cannot type-check.
- Nothing was found under `design-system/**`, `ci.yml`, `tailwind.config.ts`, `src/lib`, `src/state` or `src/styles`, so 2.1 and 2.3 left nothing on disk.

Not measured: type-checking and the tests. Both are CI-only (I-0). Resume 2.4 and 2.5 from that commit after 2.1 and 2.3 land, re-reading each file against 2.0.
- [x] 2.6 **Grammar tests that can fail.**
  - No loops: zero infinite animations in `src` and `tailwind.config.ts`.
  - No retired token or class anywhere in `src`.
  - A copy ratchet whose count comes from CI.
  - *Discharged:* run 46834162171 measured 17 internal ids in reader-facing copy and failed because the ratchet file was absent; `{ "count": 17 }` was committed from that output, and run 46835038785 passed all three grammar tests. The retired-name test also refuses `font-medium` and `font-bold`. Its grid measured 0 infinite animations in 210 cells.
- [x] 2.7 **Typeface.**
  - Self-host Atkinson Hyperlegible Next and Mono.
  - Ship their licence with them.
  - Check in CI that tabular figures are present and that first-render font bytes are 120 KB or less.
  - If either check fails, keep Inter and record why in the ADR.
  - *Discharged:* every check passed, so Atkinson ships (ADR-066 3.4 records the measurements). `fonts.test.ts` passed in run 46835038785.
- [x] 2.8 **Close the stage.**
  - The three visual baselines are regenerated through the bot path and inspected.
  - CLAUDE.md's Chromatic System Rules are reworded under decision 1.
  - No grid total rises against the stage 1 baseline.
  - *So far:* the old PNGs are deleted (92aa574), so the bot regenerates baselines on the first visual run that can start; they are inspected before merge. CLAUDE.md's rules are reworded and E-CLR-08 is marked superseded. Under procedure 2 no total rose: over the 125 shared cells `axeNodes` fell from 1205 to 324, `smallText` from 5742 to 28, `smallTargets` from 318 to 54 and infinite animations from 337 to 0, and `reflowRegions` held at 30 (run 46835038785). Procedure 3 re-measures both stages; 2.8 discharges on that comparison and the inspected screenshots.
  - *Discharged.* The bot committed four baselines (02afdca: override-cockpit dark, decision-theater light and light-hc, audit-vault dark-hc); each was opened and read. They show the four themes as specified, and three defects later stages own: the 11-link navigation truncates at 1280 px ("Override Cockpi", "Ingre"), internal ids in copy ("/ws/escalation", "I-4", "FE-INV-019"), and the verdict "All clear". Under procedure 4 (run 46844595391), over the 125 cells shared with the stage 1 baseline: `axeNodes` 1198 to 324, `smallText` 5742 to 28, `smallTargets` 318 to 54, `infiniteAnimations` 337 to 0, `idleMovers` 337 to 0, and `reflowRegions` 30 to 30. No total rose. That run's candidate is committed as this stage's baseline.

## Stage 3: Shell and structure (branch `feat/perceptual-shell`, stacked on stage 2, PR 3)

The scope and acceptance checks are ADR-065 section 8, stage 3. Each task's Demo is the observable that would show it failed.

- [x] 3.1 **The status line's function.** `src/lib/watch.ts` turns the console's evidence about its own inputs into four slots, Feed, Health, Review and World, each one sentence in ADR-065 3.9's words and one state: quiet, blind (neutral on a hatched ground), degraded, attention or simulated.
  - The firehose socket being open is not evidence. The gateway keeps the socket open and sends a heartbeat metric only on the paths where its Kafka consumer is missing or failed to start (`api/routers/firehose.py`), so a heartbeat is the gateway reporting that it has no event stream.
  - Demo: `watch.property.test.ts` fails if the Feed slot is ever quiet without an open socket, an event stream and an event or pong within 45 s, or if Health is ever quiet without a read from the last 45 s that has not failed since and shows no open breaker, brownout or degradation. A worked case shows today's pill calling a heartbeat-only socket "Live".
  - *Authored.* Biome clean and a scoped `tsc` clean over the two files. Not executed: vitest is CI only.
  - *Discharged* by frontend run 46843887585 (job 143331131935): the 13 tests of `watch.property.test.ts` passed, with all 879 unit tests in 149 files.
- [~] 3.2 **The evidence the function reads.** The firehose client records the last data event, the last decision, the last pong, whether a heartbeat metric has arrived since the last event, and when it will retry. The posture hook records when its read last succeeded and last failed. The escalation channels report whether they are receiving.
  - Demo: a transport test feeds a heartbeat-only stream and an open socket that stops answering pings, and each produces a blind Feed slot.
  - *Authored, the transport half:* `ws-multiplex.ts` stamps the last valid data envelope (before dedupe), the last pong and the next retry; `firehose.ts` adds the last event, the last decision, and `noEventStream` from the gateway's heartbeat metric, recorded once per envelope. Both expose one evidence object per change. Additive only: nothing reads it until 3.3, and the heartbeat still reaches the metric channel's rejection path, so the KPI band's error state does not go quiet before the status line can say why. Not yet: the posture and escalation halves.
  - The transport half passed in frontend run 46847720245: the new `ws-multiplex` and `firehose` evidence tests with all 882 unit tests in 149 files, and the grid measured every total equal to stage 2's baseline, as an additive change should.
- [ ] 3.3 **The status line in the Shell.** Four slots in the header, one polite live region that announces a slot changing state, and the hatched ground for blind. ConnectionPill's "Live" and AttentionBeacon's "All clear" are retired: verdict words come only from `watchLine` (ADR-065 3.8). Every live panel header shows "not updated since" while the Feed slot is blind.
  - Demo: the grid's offline-state cell no longer reads "Firehose live" or any agent "LIVE" while the browser is offline (it does today: run 46807953676).
- [ ] 3.4 **Navigation and redirects (ADR-065 3.10).** Eight links in four groups; the new routes; `/cockpit`, `/escalations`, `/audit`, `/council/:id`, `/operations`, `/twin`, `/steering`, `/ingress` and `/demo` redirect to their new pages, keeping query strings and `?phase`. Demo Theater is retired with FE-INV-029 (decision 6). Source directories keep their names.
  - Demo: a test visits each of the 14 old URLs and lands on its new page with the query string intact.
- [ ] 3.5 **Skip link and landmarks.** A "Skip to content" link first in tab order, and one `main`, one `nav` and one `banner` per page.
  - Demo: an axe landmark rule and a keyboard test fail without them.
- [ ] 3.6 **The palette, reachable without a shortcut.** An on-screen palette button; the commands "Next decision waiting for review", "Open decision by id" and "Pause live updates"; the platform's own shortcut label (Ctrl+K or Command-K). Go-to commands still derive from the registry (FE-INV-053).
  - Demo: the registry-derived palette test lists every primary surface and the three new commands.
- [ ] 3.7 **Read-only pages for viewers.** Where the backend already serves the reads, a viewer sees Agents, Review, Controls and Simulator read-only (decision 5), with "Operators review these. You have view access." in place of "Insufficient authority". Backend authorisation is unchanged.
  - Demo: a viewer opening Review sees the queue with disabled actions.
- [ ] 3.8 **Live buffers survive navigation.** The firehose buffers flush only on a city change (FE-INV-016).
  - Demo: Overview, then Markets, then Overview again keeps the decision log (it is flushed today).
- [ ] 3.9 **Away, the tab title, and Pause.** A "while you were away" line counts the time spent not receiving; operators see the review count in the tab title, "(2)"; every auto-updating list has Pause, shows "Paused · 4 new" and holds the reader's place.
  - Demo: a test hides the page during a scripted gap and reads the away line; a paused list does not move when rows arrive.
- [ ] 3.10 **Stable layout.** Scripted state changes (receiving to blind, a review arriving, a pause) shift the layout by 0.01 or less.
  - Demo: a grid cell records the layout shift of each scripted change and fails above 0.01.

## Stages 4 to 6

Their scope and acceptance checks are in ADR-066 section 8. Each stage's task bodies are written here when the stage opens.
