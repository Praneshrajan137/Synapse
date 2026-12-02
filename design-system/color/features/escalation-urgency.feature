# Behaviour spec, Chromatic v3.0.0. Verified by tests/invariants.test.mjs
# (INV-CLR-002, INV-CLR-003, INV-CLR-014, INV-CLR-015, INV-CLR-016,
# INV-CLR-029) and tests/mutation.test.mjs. How a card renders these roles is
# the console's job and is not verified here.
Feature: A decision that needs a person reads as attention, in words as well as colour
  The review surface is a safety surface. A decision below the 0.80 gate must
  stand out, its outcome controls must be legible, and the colours that mean
  attention, fault, verified and degraded must never be mistaken for one another.

  Scenario: A decision below the gate takes the attention role
    Given an escalation with confidence 0.62
    Then its confidence role is "attention"
    And its zone is "low", stated in words

  Scenario: The outcome controls are legible
    Given text on the interactive and fault fills of the approve and reject actions
    Then the text clears WCAG AA and the APCA secondary tier in every theme

  Scenario: Meaning colours never collide
    Given the interactive, attention, fault, verified, degraded and neutral roles
    Then every pair is distinct in all four themes, for normal vision and under CVD simulation

  Scenario: Degraded reads as drained
    Given the degraded role in any theme
    Then its chroma is well below every other meaning colour
