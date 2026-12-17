import type { Timeline } from "../types";

// The tempo MIDI plays at when a score sets none.
const DEFAULT_BPM = 120;

/**
 * Seconds into the audio at which the music reaches ``position``, a count of
 * quarter notes from the start of the piece.
 */
export function secondsAt(position: number, timeline?: Timeline | null): number {
  const tempo = timeline?.tempo ?? [];
  if (tempo.length === 0) return (position * 60) / DEFAULT_BPM;
  let seconds = 0;
  for (let i = 0; i < tempo.length; i++) {
    const [from, bpm] = tempo[i];
    if (position <= from) break;
    const until =
      i + 1 < tempo.length ? Math.min(position, tempo[i + 1][0]) : position;
    seconds += ((until - from) * 60) / bpm;
  }
  return seconds;
}

/** How long the written music lasts, in seconds; 0 when it is not known. */
export function writtenLength(timeline?: Timeline | null): number {
  return timeline && timeline.length > 0 ? secondsAt(timeline.length, timeline) : 0;
}

/** Minutes and seconds, as a player shows them. */
export function clock(seconds: number): string {
  const whole = Math.max(0, Math.round(seconds));
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}
