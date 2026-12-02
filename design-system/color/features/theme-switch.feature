# Behaviour spec, Chromatic v3.0.0 (ADR-065 3.2). Verified by
# tests/invariants.test.mjs (INV-CLR-001, INV-CLR-002, INV-CLR-003,
# INV-CLR-010, INV-CLR-013, INV-CLR-019, INV-CLR-026) and
# tests/metamorphic.test.mjs (MR-CLR-001). Applying the theme before first
# paint is the console's job and is not verified here.
Feature: Four governed themes, each legible
  The console and the public site resolve light, dark, light-hc and dark-hc
  from one build. The theme follows the operating system unless the reader
  picks one, and is light when the system states no preference.

  Scenario: Every colour role resolves in all four themes
    Given the colour roles in dist/tokens.json
    Then each role has a value in light, dark, light-hc and dark-hc

  Scenario: Contrast survives theme inversion
    Given a text pair drawn in a theme and in its opposite polarity
    When the theme switches between light and dark, or between light-hc and dark-hc
    Then the pair clears WCAG AA and its APCA tier in both

  Scenario: High contrast means at least 7:1 for text
    Given the light-hc or dark-hc theme
    Then every text role is at least 7:1 on every surface

  Scenario: The console reads the build's own file
    Given frontend/src/styles/tokens.generated.css
    Then it is byte-identical to dist/tokens.css
    And every colour role is declared in each theme block as the channels dist records

  Scenario: System preferences are honoured
    Given a reader whose system prefers dark, more contrast, reduced motion or forced colours
    Then the stylesheet defines a fallback for that preference
