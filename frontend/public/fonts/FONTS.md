# Self-hosted fonts: provenance and licensing (I-1: $0, no paid services)

Both families are licensed under the **SIL Open Font License 1.1** (free for any
use, including commercial; embedding and self-hosting permitted). Each licence
ships beside its font. No font CDN is contacted at runtime (FE-INV-001): the
files below were fetched once, on 2026-12-02, and are served from `/fonts/`.

| File | Bytes | SHA-256 | Family | Source |
|---|---|---|---|---|
| `AtkinsonHyperlegibleNext-wght.woff2` | 33,996 | `18b2a1a39a2fa298b0ba5390aca68462669826c90925656f1c1f6796e0e1bbaf` | Atkinson Hyperlegible Next, variable (wght 200-800), latin subset | https://cdn.jsdelivr.net/fontsource/fonts/atkinson-hyperlegible-next:vf@5.3.0/latin-wght-normal.woff2 (Fontsource 5.3.0, built from google/fonts) |
| `AtkinsonHyperlegibleMono-wght.woff2` | 17,752 | `2706b1ee4f452e744ea91f7e4908cbde9c5d35521bf5ffffc71a382a2de89613` | Atkinson Hyperlegible Mono, variable (wght 200-800), latin subset | https://cdn.jsdelivr.net/fontsource/fonts/atkinson-hyperlegible-mono:vf@5.3.0/latin-wght-normal.woff2 (Fontsource 5.3.0, built from google/fonts) |
| `OFL-AtkinsonHyperlegibleNext.txt` | | | licence | `OFL.txt` of googlefonts/atkinson-hyperlegible-next at `7925f50f649b3813257faf2f4c0b381011f434f1` |
| `OFL-AtkinsonHyperlegibleMono.txt` | | | licence | `OFL.txt` of googlefonts/atkinson-hyperlegible-next-mono at `154d50362016cc3e873eb21d242cd0772384c8f9` |

The latin subset covers U+0000-00FF, general punctuation (U+2000-206F) and a
few symbols; `fonts.css` declares that `unicode-range`. A glyph outside it, such
as the arrows and shapes the console uses as marks, comes from the next face in
the stack.

## What was checked, and where

`src/styles/__tests__/fonts.test.ts` reads these files and fails CI if any of
these stops holding (ADR-066 3.4, task 2.7):

- every `@font-face` in `fonts.css` names a file here, and every font file here
  is declared;
- the faces total 120 KB or less, so no first render can fetch more (51,748
  bytes when added);
- the text face has the `tnum` feature, which `tabular-nums` on `<body>` turns
  on for every number;
- the mono face is fixed-pitch;
- in both faces the zero has more contours than the capital O (3 against 2), so
  0 and O are told apart by shape;
- each OFL licence is present.

Measured once by hand, not in CI: the upstream variable TTFs (googlefonts repos
at the commits above) draw the ten default digits of the text face at ten widths
(407 to 648 units) and at one width, 632, under `tnum`; the retired Inter drew
its default zero with 2 contours, the same as its O.

## Roles (ADR-066 3.4)

Atkinson Hyperlegible Next is the one text face, at weights 400 and 600.
Atkinson Hyperlegible Mono is for ids, hashes and code only; numbers use the
text face with tabular figures. Inter, Space Grotesk and JetBrains Mono are
retired (ADR-066 decision 4).
