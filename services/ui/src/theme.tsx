import { motion } from "motion/react";
import { useEffect, useState } from "react";
import { TACTILE_SPRING } from "./motion";

export type Theme = "dark" | "light";

const THEME_KEY = "gonogo.theme";

export function readInitialTheme(): Theme {
  try {
    const saved = localStorage.getItem(THEME_KEY);
    if (saved === "light" || saved === "dark") return saved;
  } catch {
    // storage unavailable
  }
  return "dark";
}

export function applyTheme(theme: Theme) {
  document.documentElement.dataset.theme = theme;
  document.documentElement.style.colorScheme = theme;
  try {
    localStorage.setItem(THEME_KEY, theme);
  } catch {
    // ignore
  }
}

export function useTheme() {
  const [theme, setTheme] = useState<Theme>(readInitialTheme);

  useEffect(() => {
    applyTheme(theme);
  }, [theme]);

  return { theme, setTheme };
}

interface ToggleProps {
  theme: Theme;
  onChange: (next: Theme) => void;
  layoutGroup?: string;
}

/** Apple-style segmented Light / Dark switcher with a smooth sliding indicator. */
export function ThemeToggle({ theme, onChange, layoutGroup = "theme-pill" }: ToggleProps) {
  return (
    <div
      role="group"
      aria-label="Color theme"
      className="inline-grid grid-cols-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-subtle)] p-0.5"
    >
      {(["dark", "light"] as const).map((mode) => {
        const active = theme === mode;
        return (
          <button
            key={mode}
            type="button"
            aria-pressed={active}
            onClick={() => onChange(mode)}
            className={`relative z-0 flex items-center justify-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors ${
              active ? "text-[var(--text-primary)]" : "text-[var(--text-tertiary)] hover:text-[var(--text-secondary)]"
            }`}
          >
            {active && (
              <motion.span
                layoutId={layoutGroup}
                transition={TACTILE_SPRING}
                className="absolute inset-0 -z-10 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] shadow-xs"
              />
            )}
            {mode === "dark" ? (
              <svg aria-hidden viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth={1.75} strokeLinecap="round" strokeLinejoin="round">
                <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
              </svg>
            ) : (
              <svg aria-hidden viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth={1.75} strokeLinecap="round" strokeLinejoin="round">
                <circle cx="12" cy="12" r="4" />
                <path d="M12 2v2m0 16v2M4.93 4.93l1.41 1.41m11.32 11.32 1.41 1.41M2 12h2m16 0h2M4.93 19.07l1.41-1.41m11.32-11.32 1.41-1.41" />
              </svg>
            )}
            <span className="capitalize">{mode}</span>
          </button>
        );
      })}
    </div>
  );
}
