// The looks a person can choose between. What each one changes is in
// index.css; this only remembers the choice on the device and applies it.

export type Theme = "classic" | "hymnal" | "modern" | "royal";

export const THEMES: { id: Theme; name: string; note: string; swatch: string[] }[] = [
  { id: "classic", name: "Classic", note: "Clean blue and grey", swatch: ["#f8fafc", "#4f46e5", "#1e293b", "#6366f1"] },
  { id: "hymnal", name: "Warm hymnal", note: "Cream, wine red, serif headings", swatch: ["#FBF6EC", "#7A1F2B", "#2B1B17", "#8E2A38"] },
  { id: "modern", name: "Modern", note: "White and black with a coral touch", swatch: ["#FFFFFF", "#0B0B0F", "#0B0B0F", "#FF5A36"] },
  { id: "royal", name: "Royal", note: "Purple, soft and rounded", swatch: ["#FAF7FF", "#5B21B6", "#1F1235", "#6D28D9"] },
];

const KEY = "choir.theme";

export function savedTheme(): Theme {
  try {
    const saved = window.localStorage.getItem(KEY);
    if (THEMES.some((theme) => theme.id === saved)) return saved as Theme;
  } catch {
    /* storage is off in some private modes */
  }
  return "classic";
}

export function applyTheme(theme: Theme, remember = true) {
  document.documentElement.dataset.theme = theme;
  if (!remember) return;
  try {
    window.localStorage.setItem(KEY, theme);
  } catch {
    /* nothing to remember it in */
  }
}
