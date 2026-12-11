# ADR-066: The console's perceptual language: quiet when verified normal, never quiet when blind, and every mark says how it is known (Chromatic v3.0.0)

## Status

**Proposed on 2026-12-01; accepted on 2026-12-02.** The operator approved the proposal and all eight decisions in section 10 as written ("approve"). The stages and their acceptance checks are tracked in `.kiro/specs/perceptual-language/tasks.md`.

**Numbering.** This ADR was drafted as ADR-065 and renumbered ADR-066 on 2026-12-11, before it merged. ADR-065 is `ADR-065-the-confirmatory-machinery.md` (#129), which `docs/truth/proof/SHA256SUMS-BLIND` lists by path, so that number cannot move (truth log F-68, CLAUDE.md E-TP-28). Commit messages and CI run logs on these branches from before that date say ADR-065 and mean this ADR.

On acceptance it supersedes ADR-048 in full. It also supersedes three parts of ADR-045: the depth model, the three typefaces and the hand-copied frontend mirror. ADR-046 was already superseded by ADR-048. It changes CLAUDE.md's Chromatic System Rules only through decision 1 in section 10. That needs the operator's yes, because CLAUDE.md outranks an ADR.

**Scope, agreed on 2026-12-01 (operator answers 1=a, 2=a, 3=a):**
- One language serves the console and the public site that `docs/truth/PLAN.md` session 9 builds "from the design system".
- This lifts PLAN.md section 13's freeze of the console's operator surfaces, for presentation and for the UI logic behind each signal. No backend contract changes.
- CI renders and checks the running interface. The laptop only reads and writes files (I-0).
- The information architecture may change, provided every current URL keeps working.

**Labels used below:**
- **read**: read in code or a document this session.
- **checked**: an outside source the main session opened.
- **reported**: a subagent read the source; the main session did not.
- **inferred**, **judgment**, **unknown**.

Sources are listed at the end.

## 1. Context

### 1.1 Who reads it, and what they decide

| Reader | What they decide | Evidence |
|---|---|---|
| Public visitor, view only | Is it running? Are these real orders? Should I believe its confidence? | ADR-057 D1/D2 (read): the GCP deployment is open with view authority. PLAN.md OA-7 (read): the release is for the whole world |
| Operator (ops) | Approve, reject or modify an escalation inside its review window; notice degradation | `orchestrator/config.py`: a 300 s window, then defer (reported) |
| Engineer | Why a decision happened; whether an agent or the twin is drifting | Personas in the elevation spec (read) |
| Maintainer | How to add a state or token without breaking meaning | Three identity ADRs in four days (read) |

There is no named user yet: Q-01 is open (read). The deployed console has not changed since about 2026-08-17, because CD-GCP fails authentication (finding 123). That date is inferred from the runs the finding cites. Few people can have learned the current layout (inferred).

### 1.2 What the console says today

These claims were read in code on 2026-12-01. Nobody has observed the running interface; stage 1 records it before anything changes. False or unearned claims, highest stakes first:

| # | Signal | What it claims | What is true | Where (read) |
|---|---|---|---|---|
| 1 | Review shortcuts | A/R/M act on the case you are reading | They ignore Ctrl/⌘, so Ctrl+R opens Reject. The dialog guard never matches, so J/K change the case under an open dialog | `useCockpitShortcuts.ts`, `Cockpit.tsx` |
| 2 | A pending escalation | It is still waiting for you | `expired` is never assigned, so it keeps pulsing and counting after the window ends and the orchestrator defers | `escalation.store.ts`, `EscalationCard.tsx` |
| 3 | "All clear" | Nothing needs attention | Only a `closed` socket raises an item. Idle, connecting and closing all read "All clear" | `attention.store.ts`, `AttentionBeacon.tsx:53` |
| 4 | "Live" | Data is flowing | It only means the socket is open. Without Kafka the gateway sends a heartbeat every 15 s "so the FE shows Live" | `api/routers/firehose.py` |
| 5 | Agent cells during a phase | Each agent is debating or acting | Every agent gets the council's phase word in place of its health word, so an unreachable agent reads "acting" | `lib/cognition.ts`, `CouncilStrip.tsx` |
| 6 | "Autonomous … no action needed" | The system is reliable now | Computed from the last 60 buffered decisions. It checks neither the connection, nor the data's age, nor the demo share | `SystemTrustTile.tsx` |
| 7 | Green confidence at ≥ 0.80 | This answer is safe | The number is each agent's own estimate (ADR-040), and the decision path takes the argmax of it (TRUTH-MAP F-04). No scored outcome has calibrated it. Five sets of cut-offs are in use: 0.70/0.80, 0.90/0.70, 0.80, 0.85 and 0.70/0.65/0.50 | `chromatics.ts`, `confidence.ts`, `SystemTrustTile.tsx`, `Steering.tsx` |
| 8 | VSUP on the confidence chip | Low confidence looks uncertain | Chroma drains below the gate, so the decisions that need a person are the least saturated marks on screen | `chromatics.ts::vsupChromaFactor` |
| 9 | Steering, "audit-logged" | Your change is recorded | The writer does nothing outside tests, so nothing is sent | `steering.store.ts`; `setSteeringWriter` is called only in tests |
| 10 | Demo Theater, "Run" | It starts a demo | No route serves `/api/v1/demo/*`; it was removed in the module-liveness sweep. Every run fails | grep of `api/` and `orchestrator/` |
| 11 | The breathing Pulse; demo badges | Something is happening | The breath loops while idle and at "no signal". Demo badges pulse on settled audit rows | `Pulse.tsx`, `SyntheticBadge.tsx` |
| 12 | Leaving Mission Control | The feed carries on | `useFirehose` calls `flushAll()` every time it mounts, so returning shows an empty log and zeroed counts | `hooks/use-firehose.ts` |
| 13 | Charts | An honest picture | ParetoParallel scales each axis to its own range with no ticks and draws a missing value at the minimum. The confidence dotplot drops the 0.70 line when it falls outside the range. Agent Detail draws a calibration curve from one number that defaults to 0.85. deck.gl is not tied to the MapLibre camera | the files named in each case |

Structural problems:
- For every visitor this deployment admits, 5 of the 11 nav links end at "Insufficient authority" (read: `RouteGuard`, ADR-057).
- Screen names are internal jargon: three "Theaters", Vault, Cortex, Firehose, Standing Watch. On-screen copy shows `/ws/escalation`, `I-4` and `FE-INV-019`.
- Tables use 11 px text and charts 8 to 10 px (reported).
- Banners are inserted above the content and push it down.
- There is no skip link.

### 1.3 Why a fourth palette cannot fix this

1. **Marks say what the state is, almost never how it is known.** Claims 2 to 8, 11 and 12 are evidence failures displayed as state:
   - unknown shown as fine;
   - inferred shown as observed;
   - an agent's own estimate shown as assurance;
   - history shown as if it were arriving.
2. **Reassurance is the default.** Green, "All clear", "Live" and "Autonomous" all render when an input is missing.
3. **Colour encodes the brand.** Cobalt means brand, focus, tier and link at once.
4. **Motion is decoration.** Seven kinds of animation loop forever: five defined in `tailwind.config.ts` (read), plus Tailwind's `animate-pulse` and the framer-motion halo (reported). The only always-on one runs while the system is idle.
5. **The tokens drift.** `frontend/src/styles/tokens.css` is a hand copy of `design-system/color/dist`. Five agent values already differ, high contrast has no governed values, and the motion and radius values differ (reported).
6. **No gate can fail a misleading design.** ADR-045, 046 and 048 rotated hue at fixed lightness over four days, and every contrast gate passed by construction (read).

### 1.4 What the evidence says

Full references are under Sources.

**Trust in automated advice:**
- Showing confidence helps people calibrate their trust, but does not by itself make their decisions more accurate (Zhang et al. 2020).
- Explanations raise acceptance of AI advice whether it is right or wrong (Bansal et al. 2021).
- Cognitive forcing reduces over-reliance, and people dislike it (Buçinca et al. 2021).
- Automation bias falls with accountability, with where advice is placed, and with information offered instead of a recommendation (Goddard et al. 2012).

All four are reported.

**Claimed reliability is not measured reliability:**
- In external validation the Epic sepsis model reached an AUC of 0.63. It alerted on 18% of patients and missed 67% of sepsis cases (Wong et al. 2021, reported).
- Between 72% and 99% of clinical alarms are false (Sendelbach & Funk 2013, reported).

**Silence that hides blindness, and labels that overclaim:**
- At Three Mile Island the control room showed the relief valve as closed while it was stuck open (NRC, checked).
- On AF447 the stall warning cut out once the airspeeds became invalid (FlightGlobal reporting the BEA, checked).
- GitHub reports a skipped job as "Success", including for required checks (GitHub docs, reported).
- In 2020 a Munich court ruled Tesla's "Autopilot" advertising misleading (reported).

**Reading:** dark text on a light background reads better than the reverse, and the advantage grows as text gets smaller. It holds for younger and older adults (Buchner & Baumgartner 2007; Piepenbrock et al. 2013 and 2014; reported).

**Standards:**
- WCAG 2.2 is the normative bar. The WCAG 3 working draft of 2026-09-10 has not chosen a contrast algorithm, so APCA is not normative.
- WCAG 2.2.2, at Level A, requires a pause or update-rate control for auto-updating content.

Both are reported.

**Waiting:**
- Showing work raises its perceived value whether or not the work is real (Buell & Norton 2011, reported). Staged effort is therefore a false signal.
- Studies comparing skeleton screens with spinners disagree (reported).

**Uncertainty displays:**
- Quantile dotplots improve probability judgements. In Fernandes et al. 2018, decisions made with them reached 97% of the optimal payoff (Kay et al. 2016; Fernandes et al. 2018).
- Confidence intervals lead readers to overestimate effects compared with prediction intervals (Hofman et al. 2020).

All reported.

**Colour vision deficiency:** regional studies in India report it in 3.9% to 11.4% of men and in up to 3% of women (reported).

## 2. Calibration: the products that set the standard

| Reference | What it does best (documented) | Where it falls short | What we take |
|---|---|---|---|
| Process-control displays (ISA-101 practice, ASM Consortium) | Grey screens, with colour only for abnormal states. With ASM-designed displays, operators caught failures before the first alarm in 48% of cases (ASM 2005, reported) | Built for trained operators. Says nothing when an instrument itself is dead | Colour only where a person is needed |
| Airbus flight deck ("dark cockpit") | When all is normal, nothing is lit; red and amber carry priority | Goes silent while blind (AF447) | Never quiet when blind |
| GitHub Primer and Actions | Light and dark modes, each with default, dimmed, high-contrast and colour-vision themes (GitHub blog, checked). Status shown as icon, colour and text | A skipped job counts as success (reported) | Four governed themes. Nothing that did not run looks done |
| Grafana | Separates No Data from Error (docs, reported). Colour-vision themes are being added (PR #116953, checked) | "Keep last state" shows stale data as current (docs, reported) | An age on every live value |
| Clinical monitors (IEC 60601-1-8) | Urgency coded by flash frequency. One conforming device flashes high priority at 2 Hz and medium at 0.5 Hz (datasheet, reported; the standard's table itself is unverified) | Alarm fatigue | Frequency codes urgency, but only for 4.5 s |
| Linear | Speed, keyboard first, command palette | Can show success optimistically, before the server confirms (judgment) | Instant feedback, but "recorded" appears only once the server confirms |

The calibrated properties follow. Starting values were read in code; the targets are this ADR's.

| Property | Frontier reference | Start | Target |
|---|---|---|---|
| Text contrast | WCAG 2.2 AA (4.5:1); Primer's high-contrast themes | AA tested in light and dark only. High contrast is hand-written and untested | AA in all four themes, ≥ 7:1 in both high-contrast themes. APCA 75/60/45 kept as a second check |
| Non-text contrast | WCAG 1.4.11 (3:1) | Untested for borders, focus and agent marks | Tested for every meaning mark, the focus ring, input borders and agent marks |
| Colour vision | Primer's and Grafana's colour-vision themes | Simulated on token values only | The rendered UI screenshotted under four Chromium simulations. No meaning carried by hue alone |
| Motion | WCAG 2.2.2 (pause after 5 s); IEC medium priority about 0.5 Hz | 7 kinds of infinite loop; the live log cannot be paused | No loops. One bounded pulse (3 × 1.5 s). Pause on every auto-updating list |
| Freshness | Grafana's No Data versus Error | No screen shows how old its data is | Every live value shows its age, and stale data has its own state |
| False claims | None of the references is free of them | 13, listed in 1.2 | 0 known. Each one fixed behind a test that fails first |
| Keyboard | WCAG 2.1.4 | Global single-key shortcuts that also capture Ctrl chords | Shortcuts active only inside the review region. Chords never captured |
| Target size | WCAG 2.5.8 (24 px) | About 4 controls are below 24 px (reported) | None below, checked in the grid |
| Smallest text | 14 px body text (judgment, from Primer and Carbon) | 8 px chart text, 11 px tables | ≥ 12 px everywhere, ≥ 14 px for data |
| Reflow | WCAG 1.4.10 (320 px) | Tested at 360 px | Tested at 320 px. No two-way scrolling outside tables and maps |
| Load | LCP ≤ 2.5 s and INP ≤ 200 ms (FE-INV-010) | LCP measured at 2.1 to 3.1 s on the mobile profile against a 2.5 s budget (finding 114). Inter alone is 344 KB | Budgets met on Overview. Fonts ≤ 120 KB on first render |

**Measured start.** The perceptual grid rendered and measured the console before any stage-2 change: CI run 46842823739, procedure 4, 168 of 168 cells, in the themes `dark`, `light` and the old `hc`. Its candidate is committed unedited as `frontend/spec/grid/baseline.json`. Procedures 2 and 3 were replaced because two runs of one commit disagreed: contrast on a pulsing element depended on the animation frame, and a queue row's state on the wall clock.

| Property | Measured start |
|---|---|
| Text contrast | 876 axe `color-contrast` nodes across the 167 measured cells |
| Target size | 411 axe `target-size` nodes. 453 targets under 24 px by the grid's own count |
| Smallest text | 3 px (Decision detail at 320 px) and 6 px (Operations at 320 px). 8,024 text elements under 12 px |
| Reflow | 45 regions that scroll both ways at 320 px |
| Motion | 397 running infinite animations, and 397 elements moving while idle. 0 of each in the 4 reduced-motion cells |
| Names and keyboard (axe) | 34 `aria-prohibited-attr`, 21 `nested-interactive`, 18 `aria-input-field-name` and 9 `scrollable-region-focusable` nodes |
| Forced colours | 257 axe nodes in the 4 forced-colours cells |
| False claims, as rendered | The offline-state cell shows "Firehose live" and every agent "LIVE" in green while the browser is offline (run 46807953676, screenshots read) |

The planted low-contrast self-test cell was reported by axe (its 1 node is not in the totals), so the run can fail on contrast. Stage 2 is held to these totals over the cells both runs share; its `light-hc` and `dark-hc` cells start counting from the first baseline that includes them.

**After stage 2** (run 46844595391, procedure 4, 210 of 210 cells in the four themes), over the 125 cells both runs share: axe nodes 1198 to 324, text elements under 12 px 5742 to 28, targets under 24 px 318 to 54, running infinite animations 337 to 0, elements moving at rest 337 to 0, and two-way scroll regions at 320 px 30 to 30. Over all 210 cells, 271 axe `color-contrast` nodes remain, and the smallest text is 4.46 px, an SVG chart scaled down on Decision detail at 320 px. That run's candidate is stage 2's committed baseline.

## 3. Decision

### 3.1 Five rules

1. **A signal is never more reassuring than its evidence.**
   - Neutral colour, stillness and words like "normal" need fresh, positive evidence.
   - Without that evidence, the region says **Unknown**, gives the reason, and shows when it last knew.
2. **Colour means attention, and four meanings earn it:**
   - **attention**: a person is needed;
   - **fault**: something failed or is wrong;
   - **degraded**: running on reduced information;
   - **verified**: checked against evidence.

   Two more roles carry colour. **Interactive** marks what you can act on; it is blue because links are blue. **Agent identity** says who, and is rationed. Everything else is neutral, the brand included.
3. **Form says how a thing is known.**
   - **Solid**: observed or recorded.
   - **Dashed**: generated rather than observed: demo traffic, forecasts, simulations, expected times.
   - **▲**: produced by a fallback.
   - **"—" with a reason**: unknown.

   Every live value shows its age.
4. **Motion says what changed or what needs you now, and then stops.** Arrivals and changes are marked once. People who can act get one bounded pulse. Nothing loops.
5. **Position is stable and carries meaning.**
   - The status line's slots never move.
   - Only Review and Controls can change the system.
   - A sequence runs left to right; parallel work stacks.
   - Only overlays have depth.

### 3.2 Colour roles (Chromatic v3.0.0)

These are targets in OKLCH (L C H). The build gamut-maps them, the colour gates decide the final values, and `dist/tokens.json` records them. Neutrals are near-achromatic, C ≤ 0.006 at H 260, so they are listed by L only.

| Neutral role | Light | Dark | Light HC | Dark HC | Use |
|---|---|---|---|---|---|
| `surface.canvas` | 0.960 | 0.205 | 1.000 | 0.000 | page |
| `surface.panel` | 0.995 | 0.240 | 1.000 | 0.000 | regions |
| `surface.raised` | 1.000 | 0.285 | 1.000 | 0.150 | overlays only |
| `surface.sunken` | 0.935 | 0.180 | 0.960 | 0.000 | inputs, code, table heads |
| `text.primary` | 0.255 | 0.940 | 0.000 | 1.000 | |
| `text.secondary` | 0.435 | 0.800 | 0.250 | 0.920 | |
| `text.tertiary` | 0.515 | 0.700 | 0.330 | 0.860 | ages, units, unknown |
| `text.inverse` | 0.995 | 0.205 | 1.000 | 0.000 | text on filled controls |
| `border.subtle` | 0.885 | 0.330 | 0.330 | 0.700 | dividers (decorative) |
| `border.strong` | 0.600 | 0.560 | 0.000 | 1.000 | inputs and focusable edges (≥ 3:1) |
| `tier.1` to `tier.4` | 0.78 / 0.66 / 0.54 / 0.42 | 0.88 / 0.76 / 0.64 / 0.52 | as light | as dark | tier pips and tier mix (ordinal lightness, I-8) |

| Meaning role | Light | Dark | Light HC | Dark HC |
|---|---|---|---|---|
| `interactive.base`: links, primary action, selection | 0.500 0.150 258 | 0.740 0.120 258 | 0.400 0.160 258 | 0.840 0.110 258 |
| `interactive.subtle`: selected background | 0.950 0.025 258 | 0.300 0.040 258 | 0.930 0.030 258 | 0.250 0.050 258 |
| `focus.ring`: 2 px with 2 px offset; 3 px in HC | 0.520 0.170 258 | 0.760 0.130 258 | 0.000 | 1.000 |
| `attention.fg`, `.base`, `.subtle` | 0.520 0.130 58; 0.650 0.160 58; 0.955 0.035 70 | 0.800 0.120 65; 0.740 0.150 58; 0.300 0.040 60 | 0.420 0.110 55 | 0.860 0.110 70 |
| `fault.fg`, `.base`, `.subtle` | 0.500 0.175 27; 0.580 0.190 27; 0.955 0.030 25 | 0.740 0.150 25; 0.660 0.180 27; 0.290 0.050 25 | 0.420 0.150 27 | 0.820 0.120 25 |
| `verified.fg`, `.base`, `.subtle` | 0.480 0.120 150; 0.580 0.140 150; 0.955 0.030 150 | 0.780 0.120 150; 0.700 0.140 150; 0.290 0.040 150 | 0.400 0.100 150 | 0.850 0.110 150 |
| `degraded.fg`, `.base`, `.subtle` | 0.500 0.045 75; 0.600 0.050 75; 0.950 0.015 75 | 0.760 0.040 75; 0.660 0.045 75; 0.290 0.015 75 | 0.400 0.040 75 | 0.850 0.040 75 |
| `agent.*`: the 8 identities, hue frozen | the dist light values | the dist dark values | the light values | the dark values |

**Where the colour gates moved a target.** The final values are in `design-system/color/tokens/semantic.tokens.json` and `dist/tokens.json`, and the colour suite passed 101 of 101 on them in CI run 46819319126. These lightness values differ from the table above:

| Role | Theme | Target L | Final L |
|---|---|---|---|
| `interactive.base` | dark | 0.740 | 0.780 |
| `interactive.base` | dark-hc | 0.840 | 0.800 |
| `attention.fg` | light-hc | 0.420 | 0.460 |
| `attention.base` | light | 0.650 | 0.620 |
| `fault.fg` | dark | 0.740 | 0.800 |
| `fault.fg` | light-hc, dark-hc | 0.420, 0.820 | 0.400, 0.800 |
| `fault.base` | light | 0.580 | 0.550 |
| `fault.base` | dark | 0.660 | 0.800 |
| `degraded.fg` | dark | 0.760 | 0.790 |
| `degraded.fg` | dark-hc | 0.850 | 0.960 |
| `degraded.base` | dark | 0.660 | 0.600 |

Two of these are large, and each follows from a pair the suite requires rather than from the meaning:
- `fault.base` dark at 0.80 makes a dark-theme fault fill light, because the suite requires `text.inverse` on `fault.base` to reach 4.5:1.
- `degraded.fg` dark-hc at 0.96 sits close to `text.primary`, because degraded must stay distinct from `text.tertiary`, which the suite uses as the neutral.

Dropping the `text.inverse` on `fault.base` pair, or measuring distinctness against `text.secondary`, would let both return to their targets. That is the operator's choice, and it is open.

**How HC and agent roles behave:**
- In HC themes, `.base` equals `.fg`, and a `border.strong` outline replaces each `.subtle` fill.
- An agent's lightness changes only if needed to reach 3:1 against canvas and panel. Its hue never changes.

**Interaction recipes:**
- Hover mixes `text.primary` into the surface, 6% in light and 8% in dark (INV-CLR-018, kept).
- Selected uses `interactive.subtle`, under the same contrast test.

**Radius and shadow:**
- Radius: 4 px for controls, 6 px for panels, 8 px for overlays.
- Overlays get one shadow token; high-contrast themes get none.

**Changes to the system:**
- **Four themes.** The build resolves `light`, `dark`, `light-hc` and `dark-hc`. Every contrast, colour-vision and distinctness invariant iterates all four; today they cover two.
- **No hand copy.** The build writes the console's token file, and the hand copy and its partial pins are deleted. The console and the public site both use the `--color-*` names; `--syn-*` is retired.
- **Theme choice.** The theme follows the OS (`prefers-color-scheme`, `prefers-contrast`) unless the reader picks one. When the OS states no preference it is light, following the polarity evidence.
- **Retired tokens:**
  - `state.info`: its blue now means interactive only.
  - `state.synthetic`: demo traffic becomes dashed form plus text.
  - `brand.*`: becomes `interactive.*`.
  - The continuous confidence stops and gradients.
  - The tier hue.
  - The `hitl.*` aliases.
  - The ambient glow, and every shadow except the overlay one.

The invariant changes travel with the token change:

| Invariant | Change |
|---|---|
| INV-CLR-002, 003, 021, 022 | Iterate four themes. The pairs add every meaning foreground on every surface |
| INV-CLR-004, 005, 023, 012 | Iterate four themes. New: each agent mark is ≥ 3:1 against canvas and panel, and lightness may move while hue may not (\|ΔH\| < 2°) |
| INV-CLR-006, 020 (tier) | Kept. Tier chroma ≤ 0.01 |
| INV-CLR-007, the hue half of 020, MR-CLR-003 | Retired. Replaced by: confidence colour is a step at 0.80, and every confidence track draws both gates (3.3) |
| INV-CLR-014, 015, 024 | Distinctness over {interactive, attention, fault, verified, degraded, neutral}, in four themes, for normal and colour-deficient vision |
| INV-CLR-016 | Kept: degraded stays drained |
| INV-CLR-019 | Replaced by INV-CLR-010 covering the generated console file, whose values must equal dist exactly |
| INV-CLR-013 | Applies to the generated console file as well as to dist |
| New | In both high-contrast themes, body text is ≥ 7:1 on every surface |

### 3.3 Confidence

The I-5 policy is a step function:
- at or above 0.80, the system acts alone;
- below 0.80, a person decides;
- below 0.70, approval also needs a reason.

A continuous red-to-teal gradient tells readers that 0.79 and 0.81 are nearly the same, when the system treats them in opposite ways. Green also calls a number "safe" that no outcome has calibrated. Confidence is therefore shown like this:

- **Colour:** attention below 0.80, neutral at or above it. Nothing is green.
- **Position:** a 0 to 1 track with ticks at 0.70 and 0.80 carries the value, because position is the most accurately read encoding.
- **Text:** two decimals (elevation Req 4.1, kept) plus their basis, for example "0.74 · agents' estimate · below the 0.80 gate".
- **Calibration:** its status, from `/system/calibration`, sits beside every aggregate of confidence. It reads "0 outcomes scored, calibration unknown" until outcomes exist, and "provisional" below 30.
- **Escalation:** whether a decision waited for a person comes from its `escalated` field, not from its confidence, because guardrails also escalate (ADR-054).
- **VSUP** comes off confidence. It stays available for forecasts drawn with intervals, where suppressing an uncertain value is exactly its job.

### 3.4 Type

- **Text face:** Atkinson Hyperlegible Next, a variable font.
- **Mono face:** Atkinson Hyperlegible Mono, for ids, hashes and code.

The Braille Institute designed both to keep look-alike characters distinct: 0 and O, 1, l and I. That matters here because people compare decision ids, SKUs and hashes (judgment, from the stated design intent; not measured). Both are released through Google Fonts (checked).

**Checked in stage 2 (task 2.7), from the files the console serves:**
- Both families are OFL-1.1, and each licence ships beside its font.
- One variable file per family, latin subset: 33,996 + 17,752 = 51,748 bytes. Inter alone was 352,240.
- The text face has `tnum`. Its default figures are proportional, at ten widths from 407 to 648 units, and `tnum` sets all ten to 632 (measured on the upstream TTF).
- The mono face is fixed-pitch.
- In both faces the zero has 3 contours and the O has 2. Inter's default zero had 2, the same as its O.

`src/styles/__tests__/fonts.test.ts` keeps the byte budget, `tnum`, the fixed pitch, the zero and the licences true in CI, and shows that each check can fail. Provenance and hashes are in `frontend/public/fonts/FONTS.md`.

- Inter, Space Grotesk and JetBrains Mono are retired.
- **Scale:** 12, 14, 16, 20, 24, 30 and 40 px, with line heights 16, 20, 24, 28, 32, 36 and 44.
  - Data and tables use 14 px; prose uses 16 px.
  - 12 px is for labels and axis ticks only. Nothing is smaller, SVG text included.
- **Weights:** 400 and 600. Tailwind's weight scale holds only these two, and `grammar-retired.test.ts` refuses `font-medium` and `font-bold`.
- **Case:** sentence case. No letter-spaced uppercase labels.
- **Numbers:** tabular figures for every number, with units in secondary text.

### 3.5 Motion

| Token | Value | Use | Under reduced motion |
|---|---|---|---|
| `motion.feedback` | 80 ms, standard ease | Colour and opacity on hover and press | 0 ms |
| `motion.enter` | 160 ms, enter ease, opacity plus a translate of at most 4 px | A new row; a popover or dialog opening | 0 ms. New rows are counted in "N new" |
| `motion.exit` | 120 ms, exit ease | A popover or dialog closing | 0 ms |
| `motion.change` | 900 ms fade of `interactive.subtle` or `attention.subtle` to transparent | A value that crossed a threshold | None. Its age says when it changed |
| `motion.attention` | Opacity 1 → 0.45 → 1; 1,500 ms period; 3 iterations (4.5 s) | First notice of a new review item, shown only to people who can act on it | None. The static mark, the count and the title remain |
| `ease.standard` / `.enter` / `.exit` / `.attention` | cubic-bezier(0.2, 0, 0, 1) / (0, 0, 0.2, 1) / (0.4, 0, 1, 1) / (0.4, 0, 0.6, 1) | | |

**What may animate:**
- Only opacity, translate and colour animate. Size and position properties never do.
- Scale is used only on overlays (0.98 → 1). No parallax, zoom or rotation.
- Prose being read and the focused element never animate (FE-INV-040's exclusion set, kept).

**When it runs:**
- Motion starts within 100 ms of its cause, never outlasts it, and never loops.
- The attention pulse runs at 0.67 Hz, below WCAG 2.3.1's limit of three flashes a second, and its 4.5 s total stays under WCAG 2.2.2's 5 s.
- A replay opens on its final state and plays only when asked.

**Live lists:** every auto-updating list has Pause. While paused it shows "Paused · 4 new", and it holds the reader's place once they have scrolled.

**Implementation:** all motion is CSS and can be interrupted at any frame. framer-motion is removed.

**Waiting**, using the 0.1 s, 1 s and 10 s limits:

| Elapsed | What the reader sees |
|---|---|
| Under 1 s | The previous content, with no indicator, so nothing flashes |
| 1 to 10 s | A static placeholder and "Loading decisions · 3 s" |
| Past the usual time, or past 10 s | "Still loading · 14 s (usually under 2 s)", with Cancel where the request can be cancelled |
| Failed or timed out | What failed, what it means and Retry. Typed input is kept |

A long run shows elapsed time against its limit as text: "14 s of a 120 s limit".

Never used: shimmer, a spinner without words, a bar without a real fraction, or an added delay.

### 3.6 Space

- **Spacing:** 4 px base; steps of 4, 8, 12, 16, 24, 32 and 48.
- **Shell:**
  - A 48 px top bar holds the logo in text colour, navigation, a search button, the theme control and the access badge.
  - Under it, a 32 px status line has fixed slots: Feed · Review · Health · World.
  - Nothing is ever inserted above the page.
  - Below 768 px, navigation moves into a menu, and the status line shows its most severe slot plus "2 more".
- **Pages:**
  - Maximum width 1,600 px.
  - The header holds the h1, one sentence saying what the page is for, and the page's "as of" time.
  - Each panel has a fixed header slot for its age or stale state, so a state change never shifts the layout.
- **Where actions live:** only Review and Controls hold actions that change the system. Every other page only reads.
- **Sequence and parallel:** a decision reads left to right, from proposals to arbitration to action, with parallel proposals stacked. Below 768 px the sequence becomes numbered steps.
- **Side panels** become tabs below 1,024 px. Nothing is hidden; today the Cockpit's audit preview disappears at that width.
- **Depth:**
  - Only overlays have depth: dialogs, popovers, menus, the palette, toasts.
  - Panels are flat, with a hairline in light and a surface step in dark.
  - High contrast uses strong borders and no shadow.
- **Targets:** at least 24 × 24 px. Primary actions are at least 40 px tall.
- **Focus:** focus order follows visual order. The skip link comes first. One h1 per page.

### 3.7 Visualization

**Encodings and scales:**
- Choose encodings by how accurately they are read: position on a common scale first, then length, then angle or area, then colour (Cleveland & McGill; replicated by Heer & Bostock; reported).
- Lengths start at zero, and small multiples share their scales.
- Every domain includes the gates drawn on it, and auto-scaled axes show ticks.
- Missing data is a hatched gap, never zero or the axis minimum.

**Uncertainty and context:**
- Uncertainty is drawn as visibly as the value: intervals, or quantile dotplots for distributions.
- The spread of outcomes is shown as prediction intervals, not confidence intervals.
- Every chart shows n and an "as of" time. Fewer than 30 scored outcomes reads "provisional" (elevation Req 4.4, kept).

**Access:** each chart has a visible "Show table" and an accessible table. Its SVG has the `img` role and a one-sentence summary.

**Marks and colour:**
- Marks are neutral.
- Attention and fault colour only values outside their limits.
- Agent hues appear only on marks that stand for an agent.
- Values never tween; new data is appended.

**One chart kit,** built on `@visx/scale`, with text at a fixed pixel size. recharts is removed.

**The map** draws deck.gl through `MapboxOverlay` in interleaved mode, so its layers share MapLibre's camera (deck.gl docs, reported). Every layer has a legend, and the store table sits beside the map rather than inside a closed disclosure.

**Specific rebuilds:**
- The confidence gauge, an angle, becomes a gated track.
- ParetoParallel shows each objective in its own units, with ticks.
- The burn gauge uses a log scale with the 6× and 14.4× limits drawn, and shows the slow window.
- The posture history becomes glyph cells on a time axis.
- The Pulse is removed.
- The agent calibration curve is drawn only from measured bins.

### 3.8 Words

- **Names name things, never states.** "Markets", not "Live Markets". State belongs to the state channel.
- **The reader's words:** decision, review, store, order, health.
- **Internal identifiers** (FE-INV, I-4, endpoint and topic names) move into an "Engineering details" disclosure.
- **Confidence carries its basis:** "0.86 · agents' estimate".
- **Times are relative,** with the absolute time on focus or hover: "14 s ago · 10:41:03 IST".
- **Errors** say what failed, what it means and what to do.
- **Verdict words** such as "normal" and "all clear" come only from the tested status function. "Autonomous" as a verdict is retired in favour of facts.

### 3.9 Each state, as one sentence across every channel

| State | Text | Colour | Form | Motion | Where |
|---|---|---|---|---|---|
| Receiving | "Receiving · last decision 14 s ago" | neutral | none | none | Feed slot |
| Not receiving | "Not receiving live data · retrying in 8 s · last data 2 min ago" | neutral on a hatched ground | ○ | none | Feed slot. Every live panel header says "not updated since 10:29" |
| No event stream | "Connected, but the gateway reports no event stream" | as not receiving | ○ | none | Feed slot |
| Health normal | "Health normal · checked 10 s ago" | neutral | none | none | Health slot |
| Degraded | "Running degraded: 2 circuit breakers open (pricing, routing)" | degraded | ▲ | none | Health slot; Agents rows |
| Health unknown | "Health unknown · last check failed 1 min ago" | neutral, hatched | ○ | none | Health slot |
| Waiting for review | "2 decisions wait for review · the next window ends in 3:12" | attention | ● | 3 pulses on arrival, operators only | Review slot; nav count; for operators, the tab title "(2)" |
| Review window ended | "1 review window ended unreviewed at 10:42 · expected: deferred by policy" | attention text, no fill | dashed (expected) | none | Review slot; the decision |
| Simulated world | "Simulated stores" | tertiary | dashed | none | World slot |
| Executed automatically | "Executed automatically · 0.86 · agents' estimate" | neutral | none | enters once | log row |
| Below the gate | "0.74 · below the 0.80 gate · a person decides" | attention | tick on the track | none | confidence cell |
| Reviewed | "Approved · operator …a1b2 · audit row 1234" | neutral; ✓ verified | ✓ | none | row |
| Recorded, engine not told | "Recorded, but the decision engine was not notified" (`orchestrator_notified=false`) | attention | ! | none | Review result; row |
| Demo traffic | "Demo traffic" | neutral | ◌ with a dashed outline | never pulses | initiator column |
| Self-initiated | "Self-initiated" | neutral | ⟳ | none | initiator column |
| Fallback model | "Fallback model" | degraded | ▲ | none | provenance |
| Integrity | "Row hash verified" / "Altered since recorded" / "Not checked" / "Pre-chain row" | verified / fault / tertiary / tertiary | ✓ / ✗ / — / — | none | Audit tab |
| Outcome | "Confirmed" / "Diverged" / "Not scored yet" | verified / fault / tertiary | ✓ / ≠ / — | none | Summary |
| Agent up or unreachable | "Up · p95 210 ms · 12 s ago" / "Unreachable since 10:30" | neutral, with the identity dot at 25% / fault | — / ✗ | none | Agents |
| Agent proposed | "Proposed", only from that agent's event | identity dot at full strength | none | enters once | agents strip |
| Council | "Council: debating, round 2 · 3 s ago" / "Council idle · last activity 2 min ago". One line for the council, never one per agent | neutral / tertiary | none | none | agents strip |
| Recording, recorded, not recorded | "Recording your decision…" / "Recorded as audit row 1234" / "Not recorded: the audit log is unavailable. Your reason is kept." | neutral / verified / fault | — / ✓ / ✗ | none | Review |
| Read-only | "Operators review these. You have view access." | neutral | lock | none | actions, disabled |

**Screen readers:**
- One polite live region in the status line announces a slot changing state.
- Review adds one assertive region for arrivals, for operators only.
- Nothing else announces.

### 3.10 Structure

| Today | Becomes | Why |
|---|---|---|
| Mission Control `/` | Overview `/` | Plain name; rebuilt |
| Override Cockpit `/cockpit` | Review `/review` | Plain name; viewers can read it |
| Decision Theater `/decisions` and Audit Vault `/audit` | Decisions `/decisions`, with an integrity column and export | Today these are two screens on one endpoint |
| Decision detail and Council Theater `/council/:id` | Decision `/decisions/:id`, with Summary · Replay · Audit | Today one decision has two screens |
| Operations, also called "Standing Watch", `/operations` | Reliability `/reliability` | One name instead of two |
| Agent Council `/agents` | Agents `/agents` | Viewers can read it |
| Live Markets `/markets` | Markets `/markets` | The name stops claiming liveness |
| Twin Lab `/twin` | Simulator `/simulator` | Plain name |
| Steering `/steering` and Ingress `/ingress` | Controls `/controls` (Policy, Manual input) | The only other place that writes |
| Demo Theater `/demo` | Retired (decision 6) | Its backend is gone |

**Navigation** (8 links, down from 11; | marks a divider): Overview, Review | Decisions, Reliability | Agents, Markets, Simulator | Controls.

**Redirects:** `/cockpit`, `/escalations`, `/audit`, `/council/:id`, `/operations`, `/twin`, `/steering`, `/ingress` and `/demo` redirect to their new pages, keeping query strings and `?phase`. Source directories keep their names, so the FE-INV registry paths do not churn (judgment).

**Command palette:** its "Go to" commands still derive from the registry (FE-INV-053). It gains three commands:
- "Next decision waiting for review"
- "Open decision by id"
- "Pause live updates"

### 3.11 Forbidden patterns, and what refuses each

| Never | Refused by |
|---|---|
| An animation that loops, or one with no cause | `motion-lint` (new). Ratchets to 0, then blocks |
| Shimmer, a spinner without words, a bar without a real fraction, an added delay | `motion-lint`, plus review |
| Neutral colour, green or "normal" shown without fresh evidence | Property tests on `lib/watch.ts` |
| A default shown as a fact (phase 1, degraded false, origin operator, confidence 0, "just now") | Domain tests: anything absent renders as unknown |
| A colour literal (hex, rgb, hsl, oklch, oklab, `color-mix` with a literal, or a named colour) in `.ts`, `.tsx` or `.css` | `lint-hex`, extended |
| Colour as the only carrier of meaning | INV-CLR-011 and the frontend tests; the grid's colour-vision cells |
| A name that claims a state; an internal id in primary copy | `copy-lint` (new) |
| Per-axis scaling without ticks, missing data drawn at the minimum, a gate outside the domain | Chart-kit property tests |
| Text under 12 px | The grid's computed-style check |
| A banner that pushes content down | The grid's layout-shift check |
| A shadow, glow or gradient outside overlays | Token removal; a lint of shadow utilities outside overlay components |
| A single-key shortcut outside its region, or with a modifier | Keyboard tests |
| Interactive blue on something you cannot act on | Review; a lint of interactive classes outside controls |

### 3.12 Accessibility and performance limits

| Limit | Value | Checked by |
|---|---|---|
| Contrast | WCAG 2.2 AA in every theme: 4.5:1 for text, 3:1 for non-text. ≥ 7:1 for text in high contrast. APCA 75/60/45 as a second check | Colour suite; axe in the grid |
| Targets, reflow | ≥ 24 × 24 px. Reflow at 320 px, with no two-way scrolling outside tables and maps | Grid |
| Flashing | ≤ 0.67 Hz, lasting ≤ 4.5 s | `motion-lint` |
| Pause | Every auto-updating region | e2e |
| Reduced motion; forced colours; colour vision | No motion, with meaning kept. Every boundary and state visible under forced colours. Every state legible under protanopia, deuteranopia, tritanopia and achromatopsia | Grid cells, screenshots reviewed |
| Keyboard; screen reader | Everything operable by keyboard; shortcuts scoped to the focused region. Names, roles and states present; one polite region; tables for charts | e2e and axe; an NVDA pass by the operator |
| Weight and speed | Entry JS ≤ 180 KB gzip (FE-INV-014). Fonts ≤ 120 KB on first render. On the mobile profile: LCP ≤ 2.5 s, INP ≤ 200 ms, CLS ≤ 0.1 | Build size report; the new font check; `mobile-reality.spec.ts` and Lighthouse |

### 3.13 Verification: CI renders the interface

A new `perceptual-grid` job runs in `frontend.yml` on pull requests and on `workflow_dispatch`. It builds the harness bundle (`pnpm build:e2e`, with seeded, schema-bound MSW fixtures and no live network, per FE-INV-054 and 055) and renders a list of cells:

- every primary surface and the decision page;
- in four themes;
- at 320, 768 and 1,280 px;
- the states in 3.9, on Overview and Review;
- emulation cells for reduced motion, forced colours, `prefers-contrast: more` and four colour-vision simulations (`Emulation.setEmulatedVisionDeficiency`);
- one cell with 4× CPU and a slow network.

Each cell runs:
- axe, with the tags wcag2a, wcag2aa, wcag21a, wcag21aa and wcag22aa;
- a smallest-text check;
- a target-size check;
- a two-way-scroll check;
- a count of running infinite animations.

Each cell also writes a screenshot to an artifact. The main session reads those screenshots as images (`gh` works here, and the repository is public, so runner time is free; both measured on 2026-12-01).

The cell count is asserted (G5). Counts are ratcheted: each can only fall. No dev server or browser runs on the laptop.

## 4. Alternatives rejected

| Direction | Why rejected |
|---|---|
| A fourth palette | Keeps all 13 claims. Three palette ADRs in four days changed no role |
| A map-first wall | The decisions are about per-item stock, not geography. The overlay is not tied to the basemap, WebGL is heavy on old phones, and the map would dominate a fact it cannot qualify |
| A timeline-first journal | Strong at "what happened", weak at "is it fine now". Kept as the Decisions page |
| Text only, almost no colour | Loses pre-attentive pop-out for the few states that need a person. Kept in spirit: four meaning colours |
| An alarm wall with monitor-style repeating flashes | Repeated flashing beyond 5 s fails WCAG 2.2.2 and feeds alarm fatigue. Only the frequency code is kept, bounded in time |

**The direction chosen:** quiet when verified normal, never quiet when blind, and form that shows evidence.

It gives up:
- the "living, cinematic" feel;
- the continuous confidence gradient;
- two learned hues: violet for demo traffic and green for high confidence.

It would be proved wrong if a cold reader misjudges whether the console is receiving or whether orders are real. It would also be proved wrong if operators miss more review windows than before, which can only be measured once operators exist.

## 5. The panel

| Member | Would block if | The design's answer | Checked by |
|---|---|---|---|
| A colour-blind user | Any meaning rode on hue alone, red and green above all | Confidence colour is attention or neutral, plus a number and a track. Every state has a glyph and text | Grid cells under four simulations |
| A user with a vestibular disorder | Anything used parallax, zoom or looping motion | No loops; translate ≤ 4 px; reduced motion means no motion | `motion-lint`; reduced-motion cells |
| A screen-reader user | Live regions were misused, charts had no tables, or state was shown by colour | One polite region; a table for every chart; text for every mark | axe in the grid; NVDA pass (operator) |
| A user in hour eight | Tables stayed at 11 px, motion stayed constant, banners kept inserting | ≥ 14 px data; stillness; fixed slots | Grid text-size and layout-shift checks |
| A user on an old device | WebGL loaded on landing, or a 344 KB font, or framer-motion | Lazy map; one variable font ≤ 120 KB; CSS motion | Bundle and font budgets; 4× CPU cell |
| A user in a crisis | They could not tell what needs them, or acted on the wrong case | Review binds the action to the dialog's id, shows the window's state, scopes shortcuts and keeps the reason | Keyboard and expiry tests |
| A user who trusts it too much | Self-estimated confidence were green, a verdict said "Autonomous", or demo traffic looked real | Neutral at ≥ 0.80; calibration status beside confidence; dashed demo traffic; "Simulated stores" | Cold read (operator) |
| An operator debugging | They could not tell blind from quiet, or see data ages | Feed slot states; ages everywhere; engineering details disclosure | Property tests on `lib/watch.ts` |
| A maintainer, years later | Tokens were hand-copied or roles had meaning-free names | One generated token file; roles named by meaning; lints that fail | INV-CLR-010 on the console file; lint fixtures |

## 6. Pre-mortem: it is December 2027, and the language misled someone

| How | The answer built in |
|---|---|
| The status line read "normal" for months, so when the feed died nobody read the corner | Every live panel header also says "not updated since"; the tab title changes; one polite announcement fires |
| "Executed automatically", in neutral, read as unimportant, and a bad autonomous order went unnoticed | Scored outcomes arrive as "Diverged" in fault colour, and Overview's attention list includes diverged outcomes |
| The step at 0.80 hid that 0.79 and 0.69 differ | The number and the track's 0.70 tick stay. Below 0.70 the text says a reason is required |
| Once the violet was gone, a visitor took demo traffic for real orders | "Simulated stores" in the status line; dashed demo marks with words; demo traffic left out of aggregates by default (FE-INV-044) |
| The new font slowed first paint on an old phone | Font bytes and LCP are CI budgets, with Inter as the fallback |

## 7. What must not change, and the proof

| Preserved | Proof |
|---|---|
| Every current URL works | An e2e list of 14 old paths |
| Review keys A, R, M, J, K and Esc (FE-INV-022) | `cockpit.spec.ts`, with focus inside the region |
| `?phase=N` replay links (FE-INV-028) | `decision-replay.spec.ts` |
| Override writes its audit row first (FE-INV-003, 021) | `override-flow.test.tsx`, unchanged |
| The honesty copy: "posture unknown", "burn unknown", "awaiting scored outcomes", "pre-chain", "no debate — fast path", "awaiting uplift measure", "recorded reconstruction" | Existing tests keep their strings |
| The palette reaches every primary surface (FE-INV-053) | The registry-derived test |
| Contracts and schemas | The `contract-fidelity` job, unchanged |
| The append-only escalation store (FE-INV-017) | Existing test |
| Heavy visualisation stays off the entry path (FE-INV-025) | `check-entry-preloads.mjs` |
| English only; the 8 agent hues | Unchanged; INV-CLR-012 plus the new \|ΔH\| < 2° test |

## 8. Stages

Each stage is one PR from a fresh branch off `main`. Edits to the FE-INV registry and to tests ride with the code they cover (G2). PR #89 and the `frontend-gates` worktree are left untouched. The acceptance checks are the tasks; a stage is discharged only when CI passes them.

**Stage 1. Eyes, before anything visible changes.** The grid job of 3.13, with harness seeds for each surface and state, and `frontend/spec/grid/baseline.json` holding today's counts. Acceptance:
- the job collects exactly the planned number of cells, and fails on any other number;
- a planted low-contrast fixture fails axe in its cell;
- every committed count comes from a run, and a run that raises any count fails;
- the main session downloads the artifact and reads every screenshot.

The output is the start column of the scorecard, measured.

**Stage 2. Foundation.** This stage delivers:
- the token changes of 3.2 and 3.3 in `design-system/color` (Chromatic 3.0.0);
- the generated console token file;
- Tailwind bound to the new roles, with every class usage renamed in the same commit and no aliases;
- the typefaces, motion and waiting tokens;
- `lint-hex` extended, and `motion-lint` and `copy-lint` added with fixture tests and ratchets;
- the language package for session 9: `dist/tokens.css`, a base stylesheet for type, marks and motion, the fonts, and a one-page reference;
- this ADR accepted;
- FE-INV-036, 040, 050 and 072 amended;
- the dozen or so tests that pin visuals rewritten to assert the meaning they protect.

Acceptance:
- the colour suite passes with the listed invariants iterating four themes, and a mutation that lowers `text.tertiary` L by 0.05 fails it;
- a hand edit of the generated file fails CI;
- `lint-hex` fails on a planted `oklch(...)`, a literal `color-mix(...)`, a named colour in a style prop, and a hex value in a `.css` file (all four pass today);
- `motion-lint` fails on a planted infinite animation, and its ratchet holds today's count;
- no reference to a retired role remains in `frontend/src`;
- Atkinson's tabular figures are present and first-render font bytes are ≤ 120 KB, or else the Inter fallback ships and this ADR records why;
- no grid count rises.

**Stage 3. Shell and structure.** This stage delivers:
- the status line, computed by one pure function, `lib/watch.ts`;
- the navigation and redirects of 3.10;
- a skip link and landmarks;
- an on-screen palette button, the new palette commands, and the platform's own shortcut label;
- read-only pages instead of "Insufficient authority", wherever the backend already serves the reads;
- live buffers flushed only on a city change (FE-INV-016), not on navigation;
- a "while you were away" line that counts time spent not receiving;
- the review count in the tab title, for operators;
- Pause on auto-updating lists.

Acceptance:
- a property test: the Feed slot is neutral only if the socket is open, a message or pong arrived within its window, and the stream is not heartbeat-only; Health is neutral only on a fresh, healthy posture (this fails against today's rules);
- each of the 14 old URLs lands on its new page;
- going from Overview to Markets and back keeps the decision log (fails today);
- scripted state changes cause a layout shift ≤ 0.01;
- a viewer opening Review sees the queue with disabled actions.

**Stage 4. Review and Overview**, the highest stakes and the highest traffic.

Review:
- shortcuts work only with focus inside the region, ignore chords, and do nothing while a dialog is open;
- the dialog fixes its decision id when it opens and shows that id on the commit button;
- the window is computed from `created_at` (or the first-seen time, labelled as such) plus the 300 s policy default, labelled as a default the server does not report;
- once the window ends, the case reads "Review window ended · expected: deferred by policy" and its actions are disabled;
- a failed commit keeps the dialog open with the typed reason;
- `orchestrator_notified=false` is shown;
- the audit preview shows the row about to be written;
- side panels become tabs below 1,024 px.

Overview:
- the status sentence and a needs-attention list;
- the decision log, with initiator, provenance, confidence and its basis, age, and Pause;
- "How sure can we be": facts in place of the trust verdict;
- agents shown with observed participation only;
- the map, secondary, drawn through `MapboxOverlay`, with a legend and a visible table.

Removed: the Pulse, the KPI tiles that count the browser's own buffer, and the "Autonomous" verdict.

Acceptance:
- Ctrl+R, Ctrl+A and Ctrl+K are not captured (fails today);
- with a dialog open, J and K do not change the case, and commit acts on the dialog's id (fails today);
- an escalation past its window cannot be approved (fails today);
- a failed override keeps the reason (fails today);
- an unreachable agent never shows a participation word (fails today);
- `motion-lint` finds no loops in these files;
- a human check: from the stage-4 screenshots, the operator answers "is it receiving, does anything need a person, are these real orders" for the normal and the not-receiving Overview. The answer is recorded as passed or failed.

**Stage 5. Investigation surfaces and the chart kit.** This stage delivers:
- Decisions, absorbing Audit Vault;
- the decision page, whose Replay opens paused on the final state;
- Reliability, Agents, Markets and Simulator;
- Controls. Policy says "stored in this browser only; the decision engine does not read these settings", and Manual input asks for confirmation before it sends an order;
- Login;
- one chart kit, with framer-motion and recharts removed.

Acceptance:
- chart property tests pass: every drawn gate is inside its domain, length marks start at zero, and missing values are gaps;
- every chart has a visible table;
- no framer-motion or recharts import remains, and total JS falls below stage 1's;
- the Policy text holds while the writer does nothing (fails today);
- FE-INV-027's export test passes on its new path;
- the `motion-lint` and `copy-lint` ratchets reach 0 and block.

**Stage 6. Close-out.** This stage delivers:
- FE-INV entries for the new laws: no reassurance without evidence; no loops; names do not claim state; every chart carries n, an "as of" time and a table;
- CLAUDE.md's Chromatic rules and the E-CLR lessons;
- the three visual baselines regenerated through the bot path and inspected;
- the grid baseline lowered;
- the scorecard filled in from measurements.

Acceptance:
- the FE-INV gate attests the new entries from executed assertions;
- every grid count is at or below its target;
- the operator's NVDA pass and a cold read by two people are recorded as passed, failed or not done.

**Timing.** Stages 1 and 2 must merge before 2026-12-23 for session 9 to build on them (PLAN.md 9.1). They compete with sessions 6 to 8 for the Claude budget, which PLAN.md 9.2 calls the binding resource.

## 9. Grow

The language lives in the following places, each guarded by a check that can fail:
- the token source;
- its generated outputs;
- the lints of 3.11;
- the grid's ratchets;
- the FE-INV registry.

The stages' task file is the ledger. This ADR is the only home for the design facts, and CLAUDE.md points to it. A stranger resumes by reading this ADR's sections 3 and 8, then the newest grid artifact.

## 10. Decisions taken by the operator

All eight were approved on 2026-12-02.

1. **Confidence colour.**
   - It becomes a step at 0.80: attention below, neutral at or above.
   - The continuous red-to-teal scale is retired.
   - CLAUDE.md's "confidence → the diverging OKLab scale" is reworded to "confidence → position on a gated track; colour marks only the zone where a person decides".
2. **Two hues retired.** `info` and `synthetic` lose their hues; demo traffic becomes dashed form plus text. FE-INV-036 and 072 are amended.
3. **Theme.** The theme follows the OS, light when no preference is stated. Four themes are governed by the build.
4. **Typeface.** Atkinson Hyperlegible Next and Mono replace Inter, Space Grotesk and JetBrains Mono, if stage 2's checks pass.
5. **Read-only access for viewers.**
   - Viewers can open Agents, Review, Controls and Simulator read-only, wherever the backend already serves the reads. Actions stay disabled.
   - This lowers the console's own route guards. The backend's authorisation is unchanged.
6. **Demo Theater** is retired, since its backend no longer exists, and FE-INV-029 with it.
7. **Policy (Steering)** is labelled as stored in this browser only. Wiring the writer to `POST /steering` is out of scope.
8. **Dependencies.** framer-motion and recharts are removed.

## 11. Not checked, and unknown

- **Real users:** none have been observed (Q-01). The cold read and the NVDA pass are the only human checks, and both need the operator.
- **Live data:** the grid renders seeded harness data, not the live system. The real backend states, such as the heartbeat-only stream, were read from code.
- **Devices and networks:** emulation only.
- **Secondary or unverified facts:** the Atkinson facts, the IEC 60601-1-8 values, the EEMUA 191 numbers and the exact Three Mile Island indicator mechanism.
- **Deferral:** whether the backend publishes a deferral when a review window ends is unknown, so the console labels that outcome "expected".
- **Reach:** the console reaches people only after CD-GCP is repaired (finding 123, operator-owned), and only while the VM runs. The public release is a static site, which this language reaches through session 9.

## Sources

Content from these sources was rephrased for compliance with licensing restrictions.

**Trust and automation:**
- Lee & See 2004, https://doi.org/10.1518/hfes.46.1.50_30392 (reported, partly)
- Zhang, Liao & Bellamy 2020, https://arxiv.org/abs/2001.02114 (reported)
- Bansal et al. 2021, https://arxiv.org/abs/2006.14779 (reported)
- Buçinca et al. 2021, https://arxiv.org/abs/2102.09692 (reported)
- Goddard et al. 2012, https://doi.org/10.1136/amiajnl-2011-000089 (reported)

**Failures:**
- Epic sepsis model, Wong et al. 2021, https://doi.org/10.1001/jamainternmed.2021.2626 (reported)
- Alarm fatigue, Sendelbach & Funk 2013, https://doi.org/10.1097/NCI.0b013e3182a903f9 (reported)
- Three Mile Island, NRC backgrounder, https://www.nrc.gov/docs/ML0402/ML040280573.pdf (checked)
- AF447 stall warning, https://www.flightglobal.com/ops-safety/2011/08/stall-warning-controversy-haunts-af447-inquiry/ (checked; secondary to the BEA)
- GitHub skipped jobs, https://docs.github.com/en/actions/writing-workflows/choosing-when-your-workflow-runs/using-conditions-to-control-job-execution (reported)
- Tesla "Autopilot" ruling, https://www.bbc.com/news/technology-53418069 (reported)
- Hawaii false alert, FCC, https://docs.fcc.gov/public/attachments/DOC-349052A1.pdf (reported)

**Standards and perception:**
- WCAG 2.2, https://www.w3.org/TR/WCAG22/ (reported)
- WCAG 3 working draft, https://www.w3.org/TR/2026/WD-wcag-3.0-20260910/ (reported)
- ASM Consortium 2005, via Honeywell's ASM white papers (reported)
- Text polarity: Buchner & Baumgartner 2007, https://www.tandfonline.com/doi/abs/10.1080/00140130701306413; Piepenbrock et al. 2014, https://pubmed.ncbi.nlm.nih.gov/25141597/ (reported)
- Response-time limits, https://www.nngroup.com/articles/response-times-3-important-limits/ (reported)
- Labour illusion, https://pubsonline.informs.org/doi/abs/10.1287/mnsc.1110.1376 (reported)
- Vestibular prevalence, https://pubmed.ncbi.nlm.nih.gov/19468085/ (reported)
- Colour vision deficiency in India, https://pubmed.ncbi.nlm.nih.gov/30258865/ (reported)

**Visualization:**
- Heer & Bostock 2010, https://idl.uw.edu/papers/crowdsourcing-graphical-perception (reported)
- Quantile dotplots, https://idl.cs.washington.edu/files/2018-UncertaintyBus-CHI.pdf (reported)
- Hofman et al. 2020, https://doi.org/10.1145/3313831.3376454 (reported)
- Borkin et al. 2011, http://ieeexplore.ieee.org/document/6065015/ (reported)

**Products and tooling:**
- Primer colour system, https://github.blog/engineering/user-experience/unlocking-inclusive-design-how-primers-color-system-is-making-github-com-more-inclusive/ (checked)
- Grafana colour-vision themes, https://github.com/grafana/grafana/pull/116953 (checked)
- Grafana No Data and Error, https://grafana.com/docs/grafana/latest/alerting/fundamentals/alert-rule-evaluation/nodata-and-error-states/ (reported)
- Carbon motion, https://www.carbondesignsystem.com/building-blocks/foundations/motion/overview (checked)
- Playwright `emulateMedia`, https://playwright.dev/docs/api/class-page (reported)
- deck.gl `MapboxOverlay`, https://deck.gl/docs/api-reference/mapbox/mapbox-overlay (reported)
- Atkinson Hyperlegible Next, https://fonts.adobe.com/fonts/atkinson-hyperlegible-next (checked)
- Motion (formerly Framer Motion), https://motion.dev/docs/react (reported)
