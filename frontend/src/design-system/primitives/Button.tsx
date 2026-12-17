import { cn } from "@lib/cn";
import { type VariantProps, cva } from "class-variance-authority";
import { type ButtonHTMLAttributes, forwardRef } from "react";

// A neutral control: a strong edge (border.strong reaches 3:1) on the panel.
const NEUTRAL = "border border-border-strong bg-surface text-ink syn-hover";

const button = cva(
  [
    "inline-flex items-center justify-center gap-2 select-none",
    "font-semibold whitespace-nowrap rounded-md",
    "transition-colors duration-feedback ease-standard",
    "disabled:cursor-not-allowed disabled:opacity-50",
  ],
  {
    variants: {
      variant: {
        // The interactive role: the one filled, blue control (ADR-066 3.1, rule 2).
        primary: "bg-interactive text-ink-inverse hover:opacity-90",
        secondary: NEUTRAL,
        // `success`, `danger` and `warning` no longer colour the verb. An approve,
        // reject or modify action is not verified evidence, a fault or a need for
        // attention, so each renders as the neutral control and its label carries
        // the meaning. The names stay for existing call sites.
        success: NEUTRAL,
        danger: NEUTRAL,
        warning: NEUTRAL,
        ghost: "bg-transparent text-ink syn-hover",
        outline: "border border-border-strong bg-transparent text-ink syn-hover",
      },
      size: {
        sm: "h-8 px-3 text-sm",
        md: "h-10 px-4 text-sm",
        lg: "h-12 px-6 text-base",
      },
    },
    defaultVariants: { variant: "primary", size: "md" },
  },
);

export interface ButtonProps
  extends ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof button> {}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, type = "button", ...props }, ref) => (
    <button ref={ref} type={type} className={cn(button({ variant, size }), className)} {...props} />
  ),
);
Button.displayName = "Button";
