---
id: frontend-and-colour
name: Frontend and colour system
paths:
  - "frontend/src/**"
  - "design-system/color/**"
exclude:
  - "design-system/color/dist/**"
---

CLAUDE.md's Chromatic System Rules (ADR-025) and Code Quality Rules apply here.

- Colour comes only from chromatic tokens. A raw hex, `rgb()` or `hsl()` literal in `frontend/src/`
  is a defect (INV-CLR-009).
- The interface is English-only. Flag a new locale catalog, language switcher or language
  detector.
- Agent identity is hue, decision tier is lightness and confidence is the diverging scale. Never
  cross these axes.
- The eight agent hues are frozen (INV-CLR-012).
- After a token edit, `npm run build` in `design-system/color/` regenerates `dist/`, and the
  pull request commits it (INV-CLR-010).
- Gamut mapping uses `clampChroma`, and chroma rounds down (E-CLR-01, E-CLR-02).
- Every `INV-CLR` invariant has a test.
