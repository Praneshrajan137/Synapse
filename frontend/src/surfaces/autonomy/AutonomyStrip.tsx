import { useAutonomy } from "@hooks/use-autonomy";
import { deriveAutonomyView } from "@lib/autonomy";
import { cn } from "@lib/cn";
import { fmt } from "@lib/formatters";
import { useTranslation } from "react-i18next";

/**
 * Compact autonomy status for the Mission Control hero (ADR-053): is the
 * perceive→decide loop alive, and how many decisions has the system convened on
 * its own? The self-initiated count is the honest headline of the autonomy
 * story. Renders "autonomy unknown" on a failed read — never a healthy lie.
 *
 * ADR-066: a running sensor is a normal state, so it is neutral and still (the
 * ⟳ glyph and the word carry it); a stopped sensor or a degraded read runs on
 * reduced information, so it is degraded and marked ▲.
 */
export function AutonomyStrip({ className }: { readonly className?: string }) {
  const { t } = useTranslation("common");
  const query = useAutonomy();
  const view = deriveAutonomyView({
    data: query.data,
    isError: query.isError,
    isPending: query.isPending,
  });

  if (view.kind === "loading") {
    // A static placeholder: no shimmer, no pulse (ADR-066 3.5).
    return <div className={cn("h-6 w-40 rounded bg-surface-sunken", className)} />;
  }

  if (view.kind === "unknown") {
    return (
      <p
        className={cn(
          "flex items-center gap-1.5 text-xs font-semibold text-degraded-fg",
          className,
        )}
      >
        <span aria-hidden>▲</span>
        {t("autonomy.unknown")}
      </p>
    );
  }

  const running = view.sensorRunning && view.sensorReachable;
  return (
    <div className={cn("flex items-center gap-3 text-xs", className)}>
      <span
        className={cn(
          "flex items-center gap-1.5 font-semibold",
          running ? "text-ink-muted" : "text-degraded-fg",
        )}
      >
        <span aria-hidden>{running ? "⟳" : "▲"}</span>
        {running ? t("autonomy.sensor.running") : t("autonomy.sensor.stopped")}
      </span>
      <span className="text-ink-muted">
        <span className="font-semibold tabular-nums text-ink">
          {view.decisionsTriggered === null ? "—" : fmt.compact(view.decisionsTriggered)}
        </span>{" "}
        {t("autonomy.self_initiated").toLowerCase()}
      </span>
      {view.degraded && (
        <span className="text-degraded-fg" title={t("autonomy.unknown_detail")}>
          {t("posture.degraded").toLowerCase()}
        </span>
      )}
    </div>
  );
}
