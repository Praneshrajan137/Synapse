import type { Meta, StoryObj } from "@storybook/react";
import { Pulse } from "./Pulse";

const meta: Meta<typeof Pulse> = {
  title: "Compounds/Pulse",
  component: Pulse,
  parameters: {
    layout: "centered",
    docs: {
      description: {
        component:
          "The decision rate, the agents' aggregate confidence and the tier mix as one " +
          "static dial (ADR-065). Rate and confidence are text; the ring is attention " +
          "below the 0.80 gate, neutral at or above it, and the unknown border with no " +
          "signal. Nothing moves.",
      },
    },
  },
  args: {
    rate: 42,
    confidence: 0.88,
    tierMix: { tier_1: 80, tier_2: 14, tier_3: 4, tier_4: 2 },
  },
};
export default meta;

type Story = StoryObj<typeof Pulse>;

/** At or above the 0.80 gate: neutral, because an agent's own estimate is not assurance. */
export const AtOrAboveTheGate: Story = {};

/** In the 0.70 to 0.80 band: attention, a person decides. */
export const OnTheGate: Story = {
  args: { rate: 28, confidence: 0.74, tierMix: { tier_1: 40, tier_2: 30, tier_3: 20, tier_4: 10 } },
};

/** Below 0.70: attention, and an approval also needs a reason. */
export const NeedsReview: Story = {
  args: { rate: 16, confidence: 0.58, tierMix: { tier_1: 20, tier_2: 20, tier_3: 30, tier_4: 30 } },
};

/** Idle: no decisions in the window, so the ring shows no tier segments. */
export const Idle: Story = {
  args: { rate: 0, confidence: 0.92, tierMix: {} },
};

/** No signal yet: the unknown border, and no invented percentage. */
export const NoSignal: Story = {
  args: { rate: 0, confidence: null, tierMix: {} },
};

/** Heavy deliberation: a Tier-4-weighted mix under load. */
export const UnderLoad: Story = {
  args: {
    rate: 110,
    confidence: 0.81,
    tierMix: { tier_1: 30, tier_2: 25, tier_3: 25, tier_4: 20 },
  },
};
