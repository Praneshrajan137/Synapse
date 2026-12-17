import { cn } from "@lib/cn";
import { ConfidenceChip } from "./ConfidenceChip";

interface AgentProposalChipProps {
  readonly agentName: string;
  readonly utilityScore?: number | undefined;
  readonly confidence?: number | undefined;
  readonly status?: "proposed" | "rejected" | "selected" | "modified" | undefined;
  readonly isWinner?: boolean | undefined;
  readonly className?: string | undefined;
  readonly onClick?: (() => void) | undefined;
}

const STATUS_CLASS = {
  proposed: "border-border",
  rejected: "border-border-strong opacity-60",
  selected: "border-interactive ring-1 ring-interactive/40",
  modified: "border-border-strong",
} as const;

/**
 * One agent's proposal at a glance. Renders in the Cockpit / Decision Theater
 * proposal row and the Reasoning Timeline. FE-INV-018 (P3) will gate which
 * tool chips appear under here based on tier.
 */
export function AgentProposalChip({
  agentName,
  utilityScore,
  confidence,
  status = "proposed",
  isWinner = false,
  className,
  onClick,
}: AgentProposalChipProps) {
  const Tag = onClick ? "button" : "div";
  return (
    <Tag
      {...(onClick ? { type: "button" as const } : {})}
      onClick={onClick}
      className={cn(
        "syn-card flex flex-col gap-1 p-3 text-left text-sm transition-colors duration-feedback ease-standard",
        STATUS_CLASS[status],
        isWinner && "border-border-strong",
        onClick && "hover:bg-surface",
        className,
      )}
      aria-label={`Agent ${agentName} proposal${isWinner ? ", selected" : ""}`}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm font-semibold capitalize text-ink">
          {agentName.replace(/_/g, " ")}
        </span>
        {confidence !== undefined && <ConfidenceChip value={confidence} />}
      </div>
      {utilityScore !== undefined && (
        <div className="text-xs text-ink-muted">
          Utility <span className="font-mono text-ink">{utilityScore.toFixed(3)}</span>
        </div>
      )}
      {isWinner && (
        <span className="self-start rounded bg-surface-sunken px-1.5 py-0.5 text-xs font-semibold text-ink">
          Selected
        </span>
      )}
    </Tag>
  );
}
