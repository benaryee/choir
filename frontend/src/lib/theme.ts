// The looks a person can choose between. What each one changes is in
// index.css (colours, corners, fonts) and in the components that ask
// `useTheme()` for their layout; this remembers the choice on the device and
// applies it.

import { useSyncExternalStore } from "react";

export type Theme = "classic" | "hymnal" | "modern" | "royal";

export const THEMES: { id: Theme; name: string; note: string; swatch: string[] }[] = [
  { id: "modern", name: "Modern", note: "Ink on a pale ground, the voices in colour", swatch: ["#F1F3F8", "#121B36", "#e11d48", "#0891b2"] },
  { id: "classic", name: "Classic", note: "Clean blue and grey", swatch: ["#f8fafc", "#4f46e5", "#1e293b", "#6366f1"] },
  { id: "hymnal", name: "Warm hymnal", note: "Cream, wine red, serif headings", swatch: ["#FBF6EC", "#7A1F2B", "#2B1B17", "#8E2A38"] },
  { id: "royal", name: "Royal", note: "Purple, soft and rounded", swatch: ["#FAF7FF", "#5B21B6", "#1F1235", "#6D28D9"] },
];

const KEY = "choir.theme";
const DEFAULT_THEME: Theme = "modern";
const CHANGED = "choir:theme";

export function savedTheme(): Theme {
  try {
    const saved = window.localStorage.getItem(KEY);
    if (THEMES.some((theme) => theme.id === saved)) return saved as Theme;
  } catch {
    /* storage is off in some private modes */
  }
  return DEFAULT_THEME;
}

export function applyTheme(theme: Theme, remember = true) {
  document.documentElement.dataset.theme = theme;
  window.dispatchEvent(new Event(CHANGED));
  if (!remember) return;
  try {
    window.localStorage.setItem(KEY, theme);
  } catch {
    /* nothing to remember it in */
  }
}

function subscribe(onChange: () => void) {
  window.addEventListener(CHANGED, onChange);
  return () => window.removeEventListener(CHANGED, onChange);
}

/** The look in force, for a component whose layout differs between looks. */
export function useTheme(): Theme {
  return useSyncExternalStore(
    subscribe,
    () => (document.documentElement.dataset.theme as Theme | undefined) ?? DEFAULT_THEME
  );
}
