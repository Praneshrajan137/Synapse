# Behaviour spec, Chromatic v3.0.0 (ADR-065 decision 1). Verified by
# tests/invariants.test.mjs (INV-CLR-011, INV-CLR-025, INV-CLR-029),
# tests/fuzz.test.mjs and tests/mutation.test.mjs. The track's gate ticks are
# drawn by the console, not by this package, and are not verified here.
Feature: Confidence is a gated step, not a gradient
  The I-5 policy treats 0.79 and 0.81 in opposite ways: at or above 0.80 the
  system acts alone, below it a person decides. Colour therefore changes at
  that gate and nowhere else, and no confidence value is ever green.

  Scenario: Below the gate, confidence takes the attention role
    Given a decision with confidence 0.74
    When its confidence role is computed
    Then the role is "attention"

  Scenario: At or above the gate, confidence is neutral
    Given a decision with confidence 0.80 or more
    When its confidence role is computed
    Then the role is "neutral"
    And no role a confidence value can take is green

  Scenario: A confidence that is not a number is unknown
    Given a confidence value that is NaN or infinite
    When its confidence role is computed
    Then the role is "unknown", never "neutral"

  Scenario: The zone words keep both I-5 gates
    Given the confidence zones low, escalation and autonomous
    Then the boundaries fall exactly at 0.70 and 0.80
    And the zone is "autonomous" exactly when the role is "neutral"

  Scenario: A role gated at the wrong threshold is rejected
    Given a confidence role that changes at 0.70 instead of 0.80
    When the step check runs
    Then it fails
