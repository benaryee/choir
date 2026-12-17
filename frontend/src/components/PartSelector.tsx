import { VOICES, VOICE_COLORS, VOICE_LABELS } from "../types";
import type { Voice } from "../types";

export function PartSelector({
  active,
  available,
  onSelect,
}: {
  active: Voice;
  available: Set<Voice>;
  onSelect: (voice: Voice) => void;
}) {
  return (
    <div className="flex flex-wrap justify-center gap-1.5 sm:gap-3">
      {VOICES.map((voice) => {
        const enabled = voice === "full" || available.has(voice);
        const selected = active === voice;
        return (
          <button
            key={voice}
            disabled={!enabled}
            onClick={() => onSelect(voice)}
            aria-pressed={selected}
            className={[
              // Small enough on a phone for all five to share one line.
              "rounded-full px-2.5 py-1.5 text-xs font-semibold shadow-sm transition-all",
              "sm:min-w-[5.5rem] sm:px-5 sm:py-2 sm:text-sm",
              selected ? "text-white shadow-md sm:scale-105" : "text-slate-600",
              enabled ? "cursor-pointer" : "cursor-not-allowed opacity-40",
            ].join(" ")}
            style={{
              backgroundColor: selected ? VOICE_COLORS[voice] : "#ffffff",
              border: `2px solid ${VOICE_COLORS[voice]}`,
            }}
          >
            {voice === "full" ? (
              <>
                Full<span className="hidden sm:inline"> Choir</span>
              </>
            ) : (
              VOICE_LABELS[voice]
            )}
          </button>
        );
      })}
    </div>
  );
}
