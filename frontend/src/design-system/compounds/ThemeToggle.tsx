import { THEME_CHOICES, applyTheme, isThemeChoice, useThemeStore } from "@state/theme.store";
import type { ChangeEvent } from "react";
import { useTranslation } from "react-i18next";

/**
 * The theme menu in the Shell (ADR-066 3.2): the five choices of `THEME_CHOICES`,
 * "Match system" first. A native select names the current choice in words, works
 * with the keyboard and under forced colours, and takes the width of one label
 * however many choices exist. Choosing applies the theme at once; `providers.tsx`
 * keeps a "Match system" choice in step with later OS changes.
 */
export function ThemeToggle() {
  const { t } = useTranslation("common");
  const choice = useThemeStore((s) => s.theme);
  const setTheme = useThemeStore((s) => s.setTheme);

  function select(event: ChangeEvent<HTMLSelectElement>): void {
    const next = event.currentTarget.value;
    if (!isThemeChoice(next)) return;
    setTheme(next);
    applyTheme(next);
  }

  return (
    <select
      aria-label={t("theme.label")}
      title={t("theme.label")}
      value={choice}
      onChange={select}
      className="h-8 rounded-sm border border-border-strong bg-surface-sunken px-2 text-xs text-ink"
    >
      {THEME_CHOICES.map((option) => (
        <option key={option.id} value={option.id}>
          {option.label}
        </option>
      ))}
    </select>
  );
}
