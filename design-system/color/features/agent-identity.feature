# Behaviour spec, Chromatic v3.0.0. Verified by tests/invariants.test.mjs
# (INV-CLR-004, INV-CLR-005, INV-CLR-012, INV-CLR-027, INV-CLR-028),
# tests/metamorphic.test.mjs (MR-CLR-002, MR-CLR-004) and
# tests/mutation.test.mjs.
Feature: Agent identity is unmistakable in every theme
  An operator must always know which of the 8 agents an element belongs to,
  including operators with a colour-vision deficiency, in all four themes.

  Scenario: Each agent owns one frozen hue
    Given the 8 SYNAPSE agents
    When the system is built
    Then each agent's hue is within 2 degrees of its frozen hue in every theme
    And only lightness may move between themes

  Scenario: Agents are distinct from one another
    Given the 8 agent identity colours in any theme
    Then every pair differs by at least the agent hue and deltaEOK thresholds

  Scenario: Agents stay distinct under colour-vision deficiency
    Given the 8 agent identity colours in any theme
    When deuteranopia, protanopia or tritanopia is simulated
    Then every agent pair remains perceptually separated

  Scenario: An agent mark is visible against the page
    Given an agent identity mark on the canvas or a panel
    Then it is at least 3:1 against that background in every theme

  Scenario: The agent registry is frozen
    Given the agent identity registry
    When the system is built
    Then exactly the 8 SYNAPSE agents have identity colours
    And rest, the neutral an identity rations toward, is not one of them

  Scenario: A swapped hue is rejected
    Given a palette where two agents have swapped hues
    When the frozen-hue check runs
    Then it fails for both agents
