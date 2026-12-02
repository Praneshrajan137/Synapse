interface BrandMarkProps {
  readonly size?: number;
}

/**
 * The SYNAPSE mark: two concentric rings around a centre dot. The brand is
 * neutral (ADR-065 3.1, rule 2), so the mark is drawn in the primary text role
 * and never in a meaning colour. Decorative (aria-hidden); the wordmark beside
 * it carries the name.
 */
export function BrandMark({ size = 22 }: BrandMarkProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 22 22" aria-hidden="true" className="shrink-0">
      <circle
        cx="11"
        cy="11"
        r="9.5"
        fill="none"
        stroke="rgb(var(--color-text-primary))"
        strokeOpacity="0.35"
        strokeWidth="1.5"
      />
      <circle
        cx="11"
        cy="11"
        r="6"
        fill="none"
        stroke="rgb(var(--color-text-primary))"
        strokeOpacity="0.7"
        strokeWidth="1.5"
      />
      <circle cx="11" cy="11" r="2.5" fill="rgb(var(--color-text-primary))" />
    </svg>
  );
}
