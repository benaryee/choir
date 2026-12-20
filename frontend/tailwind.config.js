/** @type {import('tailwindcss').Config} */

// `slate-*` and `indigo-*` read the chosen look's values (src/index.css), so
// every screen follows it without naming a look.
const scale = (name, steps) =>
  Object.fromEntries(steps.map((step) => [step, `rgb(var(--${name}-${step}) / <alpha-value>)`]));

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        slate: scale("slate", [50, 100, 200, 300, 400, 500, 600, 700, 800, 900]),
        indigo: scale("indigo", [50, 100, 400, 500, 600, 700]),
        voice: {
          soprano: "#e11d48",
          alto: "#7c3aed",
          tenor: "#0891b2",
          bass: "#15803d",
          full: "#d97706",
        },
      },
      fontFamily: {
        sans: "var(--font-body)",
        display: "var(--font-display)",
        mono: ['"Atkinson Hyperlegible Mono Variable"', "ui-monospace", "Menlo", "monospace"],
      },
      borderRadius: {
        md: "var(--radius-md)",
        lg: "var(--radius-lg)",
        xl: "var(--radius-xl)",
        "2xl": "var(--radius-2xl)",
      },
    },
  },
  plugins: [],
};
