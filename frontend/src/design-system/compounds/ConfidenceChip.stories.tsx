import type { Meta, StoryObj } from "@storybook/react";
import { ConfidenceChip } from "./ConfidenceChip";

const meta: Meta<typeof ConfidenceChip> = {
  title: "Compounds/ConfidenceChip",
  component: ConfidenceChip,
  args: { value: 0.85 },
};
export default meta;

type Story = StoryObj<typeof ConfidenceChip>;
/** At or above the 0.80 gate: the system acts alone, so the chip is neutral. */
export const Autonomous: Story = { args: { value: 0.95 } };
/** Between the gates: a person decides, so the chip takes the attention role. */
export const Escalation: Story = { args: { value: 0.78 } };
/** Below 0.70: attention, and approval also needs a reason. */
export const Low: Story = { args: { value: 0.55 } };
/** A value that is not a number renders "—", named "Confidence unknown". */
export const Unknown: Story = { args: { value: Number.NaN } };
export const WithBand: Story = {
  args: { value: 0.78, band: { lower: 0.62, upper: 0.91 } },
};
