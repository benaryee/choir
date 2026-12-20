import { VOICE_COLORS } from "../types";

const ENTRIES = [
  { voice: "soprano", from: 2 },
  { voice: "alto", from: 9 },
  { voice: "tenor", from: 16 },
  { voice: "bass", from: 23 },
] as const;

/**
 * The app's mark: the four voices as four lines, each coming in after the
 * one above it. `entering` draws them in once, in that order.
 */
export function Mark({ className = "", entering = false }: { className?: string; entering?: boolean }) {
  return (
    <svg
      viewBox="0 0 34 26"
      aria-hidden="true"
      className={`${className} ${entering ? "voices-enter" : ""}`}
      fill="none"
      strokeWidth={3.5}
      strokeLinecap="round"
    >
      {ENTRIES.map(({ voice, from }, row) => (
        <line
          key={voice}
          pathLength={1}
          x1={from}
          x2={32}
          y1={3 + row * 6.6}
          y2={3 + row * 6.6}
          stroke={VOICE_COLORS[voice]}
        />
      ))}
    </svg>
  );
}
