import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { fetchMusicXml } from "../api";
import { SPEEDS, usePracticePlayer } from "../hooks/usePracticePlayer";
import { clock, writtenLength } from "../lib/timeline";
import { PartSelector } from "./PartSelector";
import { ScoreView } from "./ScoreView";
import { SolfaView } from "./SolfaView";
import { Downloads } from "./Downloads";
import { SOUND_LABELS, VOICES } from "../types";
import type { Job, Voice } from "../types";

type ViewMode = "stave" | "solfa";

// What the score was read from, in a singer's words. The backend's method ids
// name the engine that did the reading, which the choir has no use for, so
// they are never shown as they are.
const SOURCE_LABEL: Record<string, string> = {
  audiveris: "staff notation",
  claude_vision: "staff notation",
  claude_solfa: "tonic sol-fa",
  solfa: "tonic sol-fa",
  sample: "sample song",
};

export function PlayerScreen({ job, onReset }: { job: Job; onReset: () => void }) {
  const [musicXml, setMusicXml] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [view, setView] = useState<ViewMode>("stave");
  const solfaUrl = job.result.solfa_combined_url;

  useEffect(() => {
    if (!job.result.musicxml_url) return;
    fetchMusicXml(job.result.musicxml_url)
      .then(setMusicXml)
      .catch((e) => setLoadError((e as Error).message));
  }, [job.result.musicxml_url]);

  const player = usePracticePlayer(job.result);
  const { hasAudio, isPlaying, active, sound, rate, time } = player;

  // Map each voice -> its part/staff index, derived from detected parts.
  const voicePartIndex = useMemo(() => {
    const map: Partial<Record<Voice, number>> = {};
    job.detected_parts.forEach((part, idx) => {
      if (part.suggested_voice && part.suggested_voice !== "full") {
        map[part.suggested_voice] = idx;
      }
    });
    return map;
  }, [job.detected_parts]);

  const availableVoices = useMemo(() => {
    const tracks = job.result.sounds?.[sound]?.solo ?? job.result.audio;
    const set = new Set<Voice>();
    for (const v of VOICES) if (v !== "full" && tracks[v]) set.add(v);
    return set;
  }, [job.result, sound]);

  const source = job.omr_method ? SOURCE_LABEL[job.omr_method] : undefined;

  // The bar of controls stays over the bottom of the window; the score needs
  // to know how much of it that hides.
  const barRef = useRef<HTMLDivElement>(null);
  const bottomInset = useCallback(() => barRef.current?.offsetHeight ?? 0, []);

  // Until the audio has loaded (a phone waits for the first tap on play) the
  // length comes from the written music.
  const length = player.duration || writtenLength(job.result.timeline);
  // While the handle is being dragged it shows where it is held, and the
  // music jumps there only once it is let go. Browsers disagree about which
  // event ends a drag, so several are listened for and the first one wins.
  const [held, setHeld] = useState<number | null>(null);
  const heldRef = useRef<number | null>(null);
  const shown = Math.min(held ?? time, length);
  const hold = (seconds: number) => {
    heldRef.current = seconds;
    setHeld(seconds);
  };
  const letGo = () => {
    if (heldRef.current === null) return;
    player.seek(heldRef.current);
    heldRef.current = null;
    setHeld(null);
  };

  const speedAt = SPEEDS.indexOf(rate);
  const slower = SPEEDS[speedAt - 1];
  const faster = SPEEDS[speedAt + 1];

  return (
    <div className="mx-auto max-w-5xl px-4">
      <div className="mb-4 flex items-center justify-between">
        <div>
          <h2 className="text-xl font-semibold text-slate-800">{job.filename}</h2>
          <p className="text-sm text-slate-500">
            {/* A typed sol-fa file has no pages to count. */}
            {[
              job.page_count > 0 &&
                `${job.page_count} page${job.page_count === 1 ? "" : "s"}`,
              source,
            ]
              .filter(Boolean)
              .join(" · ")}
          </p>
        </div>
        <div className="flex items-center gap-2">
          {solfaUrl && (
            <div className="flex rounded-lg border border-slate-300 p-0.5">
              {(["stave", "solfa"] as ViewMode[]).map((mode) => (
                <button
                  key={mode}
                  onClick={() => setView(mode)}
                  className={[
                    "rounded-md px-3 py-1.5 text-sm font-medium transition-colors",
                    view === mode
                      ? "bg-indigo-600 text-white"
                      : "text-slate-600 hover:bg-slate-100",
                  ].join(" ")}
                >
                  {mode === "stave" ? "Stave" : "Sol-fa"}
                </button>
              ))}
            </div>
          )}
          <button
            onClick={onReset}
            className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-600 hover:bg-slate-100"
          >
            New upload
          </button>
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        {view === "solfa" && solfaUrl ? (
          <SolfaView url={solfaUrl} />
        ) : musicXml ? (
          <ScoreView
            musicXml={musicXml}
            activeVoice={active}
            voicePartIndex={voicePartIndex}
            partCount={job.detected_parts.length}
            timeline={job.result.timeline}
            time={time}
            isPlaying={isPlaying}
            now={player.now}
            bottomInset={bottomInset}
          />
        ) : loadError ? (
          <p className="p-8 text-center text-red-500">{loadError}</p>
        ) : (
          <p className="p-8 text-center text-slate-400">Loading score…</p>
        )}
      </div>

      <div className="mt-4 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <Downloads job={job} sound={sound} />
      </div>

      <div
        ref={barRef}
        className="sticky bottom-0 mt-6 rounded-xl border border-slate-200 bg-white/95 p-3 shadow-lg backdrop-blur sm:p-4"
      >
        {hasAudio && (
          <div className="mb-3 flex items-center gap-3">
            <span className="w-9 text-right text-xs tabular-nums text-slate-500">
              {clock(shown / rate)}
            </span>
            <input
              type="range"
              min={0}
              max={length || 1}
              step={0.1}
              value={shown}
              disabled={!length}
              onChange={(e) => hold(Number(e.target.value))}
              onPointerUp={letGo}
              onPointerCancel={letGo}
              onMouseUp={letGo}
              onTouchEnd={letGo}
              onKeyUp={letGo}
              onBlur={letGo}
              aria-label="Position in the song"
              aria-valuetext={`${clock(shown / rate)} of ${clock(length / rate)}`}
              className="h-1.5 min-w-0 flex-1 cursor-pointer accent-indigo-600 disabled:cursor-default"
            />
            <span className="w-9 text-xs tabular-nums text-slate-500">
              {length ? clock(length / rate) : "–:––"}
            </span>
          </div>
        )}

        <PartSelector
          active={active}
          available={availableVoices}
          onSelect={player.selectVoice}
        />

        <div className="mt-3 grid grid-cols-2 items-center gap-y-3 sm:grid-cols-[1fr_auto_1fr]">
          <div className="order-2 justify-self-start sm:order-1">
            {player.sounds.length > 1 && (
              <div
                role="group"
                aria-label="Sound"
                className="flex rounded-lg border border-slate-300 p-0.5"
              >
                {player.sounds.map((option) => (
                  <button
                    key={option}
                    onClick={() => player.selectSound(option)}
                    aria-pressed={sound === option}
                    className={[
                      "rounded-md px-3 py-1.5 text-sm font-medium transition-colors",
                      sound === option
                        ? "bg-indigo-600 text-white"
                        : "text-slate-600 hover:bg-slate-100",
                    ].join(" ")}
                  >
                    {SOUND_LABELS[option]}
                  </button>
                ))}
              </div>
            )}
          </div>

          <div className="order-1 col-span-2 flex items-center justify-center gap-4 sm:order-2 sm:col-span-1">
            <button
              onClick={player.toggle}
              disabled={!hasAudio}
              className={[
                "flex h-12 w-12 items-center justify-center rounded-full bg-indigo-600 text-white shadow hover:bg-indigo-700 disabled:opacity-40",
                isPlaying && player.isWaiting ? "animate-pulse" : "",
              ].join(" ")}
              aria-label={isPlaying ? "Pause" : "Play"}
            >
              {isPlaying ? "❚❚" : "▶"}
            </button>
            <button
              onClick={player.stop}
              disabled={!hasAudio}
              className="flex h-12 w-12 items-center justify-center rounded-full border border-slate-300 text-slate-600 hover:bg-slate-100 disabled:opacity-40"
              aria-label="Back to the start"
            >
              ■
            </button>
          </div>

          <div className="order-3 justify-self-end">
            {hasAudio && (
              <div
                role="group"
                aria-label="Speed"
                className="flex items-center rounded-lg border border-slate-300 p-0.5"
              >
                <button
                  onClick={() => player.setRate(slower)}
                  disabled={slower === undefined}
                  className="h-8 w-8 rounded-md text-lg leading-none text-slate-600 hover:bg-slate-100 disabled:opacity-30"
                  aria-label="Slower"
                >
                  −
                </button>
                <button
                  onClick={() => player.setRate(1)}
                  className="min-w-[3.25rem] rounded-md px-1 py-1.5 text-sm font-medium tabular-nums text-slate-700 hover:bg-slate-100"
                  aria-label={`Speed ${Math.round(rate * 100)} percent. Tap for normal speed`}
                  title="Normal speed"
                >
                  {Math.round(rate * 100)}%
                </button>
                <button
                  onClick={() => player.setRate(faster)}
                  disabled={faster === undefined}
                  className="h-8 w-8 rounded-md text-lg leading-none text-slate-600 hover:bg-slate-100 disabled:opacity-30"
                  aria-label="Faster"
                >
                  +
                </button>
              </div>
            )}
          </div>
        </div>

        {!hasAudio && (
          <p className="mt-3 text-center text-xs text-slate-400">
            Audio synthesis is not configured on the server — score view only.
          </p>
        )}
        {hasAudio && player.failed && (
          <p className="mt-3 text-center text-xs text-red-500">
            The audio did not load. Check your connection and press play again.
          </p>
        )}
        {hasAudio && !player.failed && (
          <p className="mt-3 hidden text-center text-xs text-slate-400 sm:block">
            Practice mode: selected part at 100%, others at 20%.
          </p>
        )}
      </div>
    </div>
  );
}
