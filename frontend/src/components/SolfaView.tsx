import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { fetchText } from "../api";
import { secondsAt } from "../lib/timeline";
import { SINGLE_VOICES, VOICE_COLORS, VOICE_LABELS } from "../types";
import type { Timeline, Voice } from "../types";

// The marker reaches a beat a moment before it sounds, as on the stave.
const MARKER_LEAD = 0.04;
// A line of music counts as in view when it is this far inside the window.
const SCROLL_MARGIN = 16;
// Room left above a line the page scrolls to.
const ROOM_ABOVE = 48;
// Widths, in characters of the sol-fa's fixed-width face.
const LABEL_CH = 2.5;
const BEAT_PAD_CH = 1.6;
const BAR_GAP_CH = 1;

/** The sol-fa file taken apart: who sings, and bar by bar what each sings on each beat. */
interface Piece {
  key: string;
  voices: Voice[];
  // bars[bar][beat][voice] is what that voice sings on that beat.
  bars: string[][][];
}

function parse(text: string): Piece {
  let key = "";
  const lines = new Map<string, string[][]>();
  for (const line of text.split("\n")) {
    const colon = line.indexOf(":");
    if (colon < 0) continue;
    const name = line.slice(0, colon).trim().toLowerCase();
    const rest = line.slice(colon + 1).trim();
    if (name === "key") key = rest;
    else if ((SINGLE_VOICES as string[]).includes(name)) {
      lines.set(
        name,
        rest
          .split("|")
          .map((bar) => bar.trim())
          .filter(Boolean)
          .map((bar) => bar.split(" : ").map((beat) => beat.trim()))
      );
    }
  }
  const voices = SINGLE_VOICES.filter((voice) => lines.has(voice));
  const barCount = Math.max(0, ...voices.map((voice) => lines.get(voice)!.length));
  const bars: string[][][] = [];
  for (let bar = 0; bar < barCount; bar++) {
    const beatCount = Math.max(1, ...voices.map((voice) => lines.get(voice)![bar]?.length ?? 0));
    bars.push(
      Array.from({ length: beatCount }, (_, beat) =>
        voices.map((voice) => lines.get(voice)![bar]?.[beat] ?? "")
      )
    );
  }
  return { key, voices, bars };
}

/** Bars set out in lines no wider than `room` characters. */
function intoLines(bars: string[][][], room: number): number[][] {
  const lines: number[][] = [];
  let used = 0;
  bars.forEach((bar, index) => {
    const width = barWidth(bar);
    if (lines.length === 0 || (used + width > room && lines[lines.length - 1].length > 0)) {
      lines.push([]);
      used = LABEL_CH;
    }
    lines[lines.length - 1].push(index);
    used += width;
  });
  return lines;
}

const beatWidth = (beat: string[]) => Math.max(...beat.map((cell) => cell.length), 1) + BEAT_PAD_CH;
const barWidth = (bar: string[][]) => bar.reduce((sum, beat) => sum + beatWidth(beat), BAR_GAP_CH);

/**
 * The whole piece in tonic sol-fa, set out like a sol-fa sheet: the voices
 * one under another, a few bars to a line, with a line of light travelling
 * through the beats as they are played. The chosen voice is shown in its
 * colour, and so is the line.
 */
export function SolfaView({
  url,
  activeVoice,
  timeline,
  time,
  isPlaying,
  now,
  bottomInset,
}: {
  url: string;
  activeVoice: Voice;
  timeline: Timeline | null;
  /** Where playback stands, in seconds; moves the marker while paused. */
  time: number;
  isPlaying: boolean;
  /** The same, read at the moment of asking; moves the marker while playing. */
  now: () => number;
  /** How much of the bottom of the window something else is covering. */
  bottomInset: () => number;
}) {
  const [text, setText] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setText(null);
    setError(null);
    fetchText(url)
      .then((t) => !cancelled && setText(t))
      .catch((e) => !cancelled && setError((e as Error).message));
    return () => {
      cancelled = true;
    };
  }, [url]);

  const piece = useMemo(() => (text === null ? null : parse(text)), [text]);

  // How many characters fit across the sheet, measured from the page itself.
  const sheetRef = useRef<HTMLDivElement>(null);
  const rulerRef = useRef<HTMLSpanElement>(null);
  const [room, setRoom] = useState(40);
  useLayoutEffect(() => {
    const sheet = sheetRef.current;
    const ruler = rulerRef.current;
    if (!sheet || !ruler) return;
    const measure = () => {
      const character = ruler.getBoundingClientRect().width / 10;
      if (character > 0) setRoom(Math.floor(sheet.clientWidth / character));
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(sheet);
    // The face can arrive after the first measurement.
    document.fonts?.ready.then(measure);
    return () => observer.disconnect();
  }, [piece]);

  const lines = useMemo(() => (piece ? intoLines(piece.bars, room) : []), [piece, room]);

  // When each beat starts, in seconds, in the order the beats are sung, and
  // last of all when the piece ends. The bars of the sol-fa are the bars of
  // the score, so they start where the timeline says; without a matching
  // timeline there is nothing to follow.
  const times = useMemo(() => {
    if (!piece || !timeline || timeline.measures.length !== piece.bars.length) return [];
    const out: number[] = [];
    piece.bars.forEach((bar, index) => {
      const start = timeline.measures[index];
      const end = timeline.measures[index + 1] ?? timeline.length;
      bar.forEach((_, beat) =>
        out.push(secondsAt(start + ((end - start) * beat) / bar.length, timeline))
      );
    });
    out.push(secondsAt(timeline.length, timeline));
    return out;
  }, [piece, timeline]);

  // The first beat of each bar, counted through the whole piece.
  const firstBeat = useMemo(() => {
    const out: number[] = [];
    let count = 0;
    for (const bar of piece?.bars ?? []) {
      out.push(count);
      count += bar.length;
    }
    return out;
  }, [piece]);

  const beatRefs = useRef<(HTMLDivElement | null)[]>([]);
  const headRef = useRef<HTMLDivElement>(null);
  // Where each beat sits on the sheet, measured once per layout.
  const spotsRef = useRef<{ left: number; top: number; width: number; height: number }[]>([]);
  const atRef = useRef(-1);
  const live = useRef({ times, now, bottomInset });
  live.current = { times, now, bottomInset };

  /**
   * Put the line where the music is at `seconds`: it leaves the middle of a
   * beat as the beat starts and reaches the middle of the next as that one
   * starts. `reveal` scrolls its line of music into view.
   */
  const placeMarker = (seconds: number, reveal: "line" | "moved" | "now" | "never") => {
    const head = headRef.current;
    const all = live.current.times;
    const spots = spotsRef.current;
    const beats = Math.min(all.length - 1, spots.length);
    if (!head) return;
    if (beats <= 0) {
      head.style.display = "none";
      beatRefs.current[atRef.current]?.removeAttribute("data-now");
      atRef.current = -1;
      return;
    }

    const at = seconds + MARKER_LEAD;
    let low = 0;
    let high = beats - 1;
    while (low < high) {
      const mid = (low + high + 1) >> 1;
      if (all[mid] <= at) low = mid;
      else high = mid - 1;
    }
    const spot = spots[low];
    const next = low + 1 < beats ? spots[low + 1] : undefined;
    const span = all[low + 1] - all[low];
    const through = span > 0 ? Math.max(0, Math.min(1, (at - all[low]) / span)) : 0;
    const from = spot.left + spot.width / 2;
    // At the end of a line the line of light runs out to the beat's edge.
    const to = next && next.top === spot.top ? next.left + next.width / 2 : spot.left + spot.width;
    head.style.display = "block";
    head.style.height = `${spot.height}px`;
    head.style.transform = `translate(${from + (to - from) * through}px, ${spot.top}px)`;

    const before = spots[atRef.current];
    const moved = low !== atRef.current;
    if (moved) {
      beatRefs.current[atRef.current]?.removeAttribute("data-now");
      beatRefs.current[low]?.setAttribute("data-now", "");
      atRef.current = low;
    }
    const newLine = !before || before.top !== spot.top;
    const show = reveal === "now" || (reveal === "moved" && moved) || (reveal === "line" && moved && newLine);
    const beat = beatRefs.current[low];
    if (!show || !beat) return;
    const { top, bottom } = beat.getBoundingClientRect();
    const floor = window.innerHeight - live.current.bottomInset() - SCROLL_MARGIN;
    if (top < SCROLL_MARGIN || bottom > floor) {
      window.scrollBy({ top: top - ROOM_ABOVE, behavior: "smooth" });
    }
  };

  // The lines are laid out again when the width changes: measure where the
  // beats now sit, and put the line back.
  useLayoutEffect(() => {
    spotsRef.current = beatRefs.current
      .slice(0, Math.max(0, times.length - 1))
      .map((beat) =>
        beat
          ? { left: beat.offsetLeft, top: beat.offsetTop, width: beat.offsetWidth, height: beat.offsetHeight }
          : { left: 0, top: 0, width: 0, height: 0 }
      );
    beatRefs.current[atRef.current]?.removeAttribute("data-now");
    atRef.current = -1;
    placeMarker(live.current.now(), "never");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lines, times]);

  // Follow the music on every frame while it plays.
  useEffect(() => {
    if (!isPlaying) return;
    placeMarker(live.current.now(), "now");
    let frame = requestAnimationFrame(function tick() {
      placeMarker(live.current.now(), "line");
      frame = requestAnimationFrame(tick);
    });
    return () => cancelAnimationFrame(frame);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isPlaying]);

  // While paused the marker only moves when the singer jumps somewhere.
  useEffect(() => {
    if (!isPlaying) placeMarker(time, "moved");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [time, isPlaying]);

  if (error) return <p className="p-8 text-center text-red-700">{error}</p>;
  if (!piece) return <p className="p-8 text-center text-slate-500">Loading the sol-fa…</p>;
  if (piece.bars.length === 0) {
    return <p className="p-8 text-center text-slate-500">There is no sol-fa for this song.</p>;
  }

  const colourOf = (voice: Voice) =>
    activeVoice === "full" || activeVoice === voice ? VOICE_COLORS[voice] : undefined;

  return (
    <div
      ref={sheetRef}
      className="relative font-mono text-[15px] leading-7 text-slate-900 sm:text-base sm:leading-8"
    >
      <div
        ref={headRef}
        aria-hidden="true"
        className="playhead hidden"
        style={{ "--playhead": VOICE_COLORS[activeVoice] } as React.CSSProperties}
      />
      <span ref={rulerRef} aria-hidden="true" className="invisible absolute">
        0000000000
      </span>
      {piece.key && (
        <p className="mb-4 font-sans text-sm text-slate-600">
          Doh is <strong className="text-slate-900">{piece.key.replace(/b$/, "♭").replace(/#$/, "♯")}</strong>
        </p>
      )}

      <div className="space-y-6">
        {lines.map((line) => (
          <div key={line[0]} className="flex">
            <div style={{ width: `${LABEL_CH}ch` }} className="shrink-0 font-bold">
              {piece.voices.map((voice) => (
                <div key={voice} title={VOICE_LABELS[voice]} style={{ color: VOICE_COLORS[voice] }}>
                  {VOICE_LABELS[voice].charAt(0)}
                </div>
              ))}
            </div>
            {line.map((barIndex) => (
              <div
                key={barIndex}
                className="flex border-r border-slate-400"
                style={{ paddingRight: `${BAR_GAP_CH / 2}ch`, marginRight: `${BAR_GAP_CH / 2}ch` }}
              >
                {piece.bars[barIndex].map((beat, beatIndex) => (
                  <div
                    key={beatIndex}
                    ref={(element) => {
                      beatRefs.current[firstBeat[barIndex] + beatIndex] = element;
                    }}
                    style={{ width: `${beatWidth(beat)}ch` }}
                    className="rounded text-center data-[now]:bg-slate-200/70"
                  >
                    {beat.map((cell, row) => {
                      const voice = piece.voices[row];
                      const colour = colourOf(voice);
                      return (
                        <div
                          key={voice}
                          className={`relative whitespace-pre ${colour ? "font-semibold" : "text-slate-400"}`}
                          style={{ color: colour }}
                        >
                          {/* Beats in a bar are parted by a colon, as on a printed sheet. */}
                          {beatIndex > 0 && (
                            <span aria-hidden="true" className="absolute -left-[0.5ch] font-normal text-slate-400">
                              :
                            </span>
                          )}
                          {/* A rest is an empty beat. */}
                          {cell === "R" || cell === "" ? " " : cell.replace(/R/g, " ")}
                        </div>
                      );
                    })}
                  </div>
                ))}
              </div>
            ))}
          </div>
        ))}
      </div>
    </div>
  );
}
