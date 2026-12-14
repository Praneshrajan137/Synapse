# Behaviour spec, Chromatic v3.0.0. Verified by tests/invariants.test.mjs
# (INV-CLR-006, INV-CLR-020) and tests/mutation.test.mjs.
Feature: Decision tier reads as ordered depth, without a hue
  Decision tier is ordinal data (I-8). Lightness alone carries the order, so a
  glance tells reflex (Tier 1) from deep deliberation (Tier 4), and no tier
  borrows a colour that means something else.

  Scenario: Tier colours form a monotonic lightness ramp
    Given the 4 decision-tier colours in any theme
    Then lightness strictly decreases from Tier 1 to Tier 4

  Scenario: Tiers are neutral
    Given the decision-tier ramp in any theme
    Then every tier has chroma of at most 0.01
    And no tier reads as attention, fault or interactive

  Scenario: A reordered ramp is rejected
    Given a tier ramp where Tier 3 is lighter than Tier 2
    When the ordering check runs
    Then it fails

  Scenario: A tinted tier is rejected
    Given a tier ramp where one tier carries a hue
    When the neutrality check runs
    Then it fails
