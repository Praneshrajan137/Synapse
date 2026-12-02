import { Button } from "@ds/primitives";
import { type FormEvent, useState } from "react";

interface ApproveFormProps {
  readonly requireReason?: boolean;
  readonly onCancel: () => void;
  readonly onSubmit: (payload: { action: "approved"; reason: string }) => void;
  readonly pending?: boolean;
}

/**
 * Approve form. When `requireReason` (sub-threshold confidence), reason is
 * mandatory; otherwise it's optional but recommended.
 */
export function ApproveForm({ requireReason, onCancel, onSubmit, pending }: ApproveFormProps) {
  const [reason, setReason] = useState(requireReason ? "" : "operator approved");
  return (
    <form
      onSubmit={(e: FormEvent<HTMLFormElement>) => {
        e.preventDefault();
        const value = reason.trim();
        if (requireReason && !value) return;
        onSubmit({ action: "approved", reason: value || "operator approved" });
      }}
      className="space-y-3"
      aria-label="Approve confirmation form"
    >
      {/* The asterisk shows only below the low gate (CONFIDENCE_GATE.low), where
          I-5 requires a reason: it marks confidence below a gate, so it is
          attention. */}
      <label className="block">
        <span className="block text-xs text-ink-muted">
          Approval rationale {requireReason && <span className="text-attention-fg">*</span>}
        </span>
        <textarea
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          rows={3}
          maxLength={4000}
          required={requireReason}
          className="mt-1 block w-full rounded-md border border-border-strong bg-surface-sunken px-3 py-2 text-sm text-ink placeholder:text-ink-subtle"
        />
      </label>
      <div className="flex justify-end gap-2">
        <Button type="button" variant="ghost" onClick={onCancel} disabled={pending}>
          Cancel
        </Button>
        <Button type="submit" variant="success" disabled={pending}>
          {pending ? "Committing…" : "Commit approve"}
        </Button>
      </div>
    </form>
  );
}
