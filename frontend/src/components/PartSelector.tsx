import { VOICES, VOICE_COLORS, VOICE_LABELS } from "../types";
import type { Voice } from "../types";

/** The five things a singer can listen to, as keys on the player's deck. */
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
    <div role="group" aria-label="Part" className="grid grid-cols-5 gap-1.5 sm:gap-2">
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
              // Each key wears its voice's colour along the top; the one
              // playing is filled with it.
              "min-h-[44px] rounded-lg border-t-4 px-1 text-[13px] font-semibold transition-colors sm:text-sm",
              selected ? "text-white" : "bg-white/10 text-white/85 hover:bg-white/15",
              enabled ? "" : "cursor-not-allowed opacity-35",
            ].join(" ")}
            style={{
              borderTopColor: VOICE_COLORS[voice],
              backgroundColor: selected ? VOICE_COLORS[voice] : undefined,
            }}
          >
            {voice === "full" ? (
              <>
                Full<span className="hidden sm:inline"> choir</span>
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
