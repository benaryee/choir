import type { Mix } from "../hooks/useLivePlayer";
import type { Sung, Track } from "../lib/liveEngine";
import { VOICE_COLORS, VOICE_LABELS } from "../types";

const NAME: Record<Track, string> = { ...VOICE_LABELS, chords: "Chords" };
const COLOUR: Record<Track, string> = { ...VOICE_COLORS, chords: VOICE_COLORS.full };

/** A volume and a mute for each voice, and for the chords played under them. */
export function MixPanel({
  id,
  voices,
  mix,
  muted,
  onLevel,
  onMute,
}: {
  id: string;
  voices: Sung[];
  mix: Mix;
  muted: Set<Track>;
  onLevel: (track: Track, level: number) => void;
  onMute: (track: Track) => void;
}) {
  const tracks: Track[] = [...voices, "chords"];
  return (
    <ul id={id} className="mt-3 space-y-1 rounded-lg bg-white/5 p-2">
      {tracks.map((track) => {
        const silent = muted.has(track);
        return (
          <li key={track} className="flex items-center gap-3">
            <span
              aria-hidden="true"
              className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-xs font-bold text-white"
              style={{ backgroundColor: COLOUR[track] }}
            >
              {NAME[track].charAt(0)}
            </span>
            <span className="w-16 shrink-0 text-sm font-semibold text-white">{NAME[track]}</span>
            <input
              type="range"
              min={0}
              max={100}
              value={Math.round(mix[track] * 100)}
              onChange={(e) => onLevel(track, Number(e.target.value) / 100)}
              aria-label={`${NAME[track]} volume`}
              className={`h-1.5 min-w-0 flex-1 cursor-pointer ${silent ? "opacity-40" : ""}`}
              style={{ accentColor: COLOUR[track] }}
            />
            <button
              type="button"
              onClick={() => onMute(track)}
              aria-pressed={silent}
              aria-label={`Mute ${NAME[track]}`}
              className={[
                "min-h-[36px] w-[4.5rem] shrink-0 rounded-md text-xs font-semibold",
                silent ? "bg-white text-slate-900" : "bg-white/10 text-white hover:bg-white/15",
              ].join(" ")}
            >
              {silent ? "Muted" : "Mute"}
            </button>
          </li>
        );
      })}
    </ul>
  );
}
