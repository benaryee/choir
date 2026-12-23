import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { fetchText } from "../api";
import { useLivePlayer } from "../hooks/useLivePlayer";
import { usePracticeLog } from "../hooks/usePracticeLog";
import { SPEEDS, usePracticePlayer } from "../hooks/usePracticePlayer";
import { songTitle } from "../lib/format";
import { usePlayerChoice } from "../lib/playerChoice";
import { clock, writtenLength } from "../lib/timeline";
import { PauseIcon, PlayIcon, RestartIcon } from "./Icons";
import { MixPanel } from "./MixPanel";
import { PartSelector } from "./PartSelector";
import { ScoreView } from "./ScoreView";
import { Segmented } from "./Segmented";
import { SolfaView } from "./SolfaView";
import { Downloads } from "./Downloads";
import { SINGLE_VOICES, SOUND_LABELS } from "../types";
import type { Job, Sound, Voice } from "../types";

type ViewMode = "stave" | "solfa";

const VIEW_OPTIONS: { value: ViewMode; label: string }[] = [
  { value: "stave", label: "Stave" },
  { value: "solfa", label: "Sol-fa" },
];

// What the score was read from, in a singer's words. The backend's method ids
// name the engine that did the reading, which the choir has no use for, so
// they are never shown as they are.
const SOURCE_LABEL: Record<string, string> = {
  audiveris: "read from staff notation",
  claude_vision: "read from staff notation",
  claude_solfa: "read from tonic sol-fa",
  solfa: "read from tonic sol-fa",
  sample: "a sample song",
};

/** What both players answer to: where the music is, and how to move it. */
interface Transport {
  hasAudio: boolean;
  isPlaying: boolean;
  isWaiting: boolean;
  time: number;
  duration: number;
  rate: number;
  setRate(rate: number): void;
  seek(seconds: number): void;
  toggle(): void;
  stop(): void;
  now(): number;
  active: Voice;
  selectVoice(voice: Voice): void;
}

/**
 * A song with its score and something to play it with: the standard player,
 * or the one on trial for people who chose it (under their account), for
 * songs that have the notes it needs.
 */
export function PlayerScreen({ job, onReset }: { job: Job; onReset: () => void }) {
  const wantsTrial = usePlayerChoice() === "live";
  return wantsTrial && job.result.notes_url ? (
    <LivePlayer job={job} onReset={onReset} />
  ) : (
    <StandardPlayer job={job} onReset={onReset} trialUnavailable={wantsTrial} />
  );
}

/** Streams a finished recording of the chosen part: plays on with the screen off. */
function StandardPlayer({
  job,
  onReset,
  trialUnavailable,
}: {
  job: Job;
  onReset: () => void;
  trialUnavailable: boolean;
}) {
  const player = usePracticePlayer(job.result);
  const { hasAudio, sound } = player;
  usePracticeLog(job.id, player.active, sound, player.isPlaying);
  // The score is shown as soon as it has been read, a little before its
  // sound exists: until then the deck says so and play has to wait.
  const preparing = job.status !== "succeeded";

  const available = useMemo(() => {
    const tracks = job.result.sounds[sound]?.solo ?? {};
    return new Set(SINGLE_VOICES.filter((voice) => tracks[voice]));
  }, [job.result, sound]);

  return (
    <PlayerLayout
      job={job}
      onReset={onReset}
      transport={player}
      available={available}
      sound={sound}
      aside={
        player.sounds.length > 1 && (
          <Segmented
            dark
            label="Sound"
            options={player.sounds.map((option) => ({ value: option, label: SOUND_LABELS[option] }))}
            value={sound}
            onChange={player.selectSound}
          />
        )
      }
    >
      {!hasAudio && preparing && (
        <div role="status" className="mt-3">
          <div className="h-1 overflow-hidden rounded-full bg-white/15">
            <div
              className="h-full rounded-full bg-white/80 transition-all duration-700"
              style={{ width: `${Math.round(Math.max(0.08, job.progress) * 100)}%` }}
            />
          </div>
          <p className="mt-2 text-center text-xs text-white/75">
            Making the sound. It takes a few seconds; the score is ready to read.
          </p>
        </div>
      )}
      {!hasAudio && !preparing && (
        <p className="mt-3 text-center text-xs text-white/70">
          This song has no sound yet. You can still read the score.
        </p>
      )}
      {hasAudio && player.failed && (
        <p role="alert" className="mt-3 text-center text-xs font-semibold text-amber-300">
          The sound did not load. Check your connection and press play again.
        </p>
      )}
      {hasAudio && !player.failed && (
        <p className="mt-3 hidden text-center text-xs text-white/60 sm:block">
          {trialUnavailable
            ? "This song was made before the new player, so it plays in the standard one."
            : "Your part plays in front, with the other voices quietly behind it."}
        </p>
      )}
    </PlayerLayout>
  );
}

/** Plays the notes on the device: starts at once, and every voice has its own volume. */
function LivePlayer({ job, onReset }: { job: Job; onReset: () => void }) {
  const player = useLivePlayer(job.result);
  usePracticeLog(job.id, player.active, "piano", player.isPlaying);
  const [mixing, setMixing] = useState(false);
  const available = useMemo(() => new Set<Voice>(player.voices), [player.voices]);

  return (
    <PlayerLayout
      job={job}
      onReset={onReset}
      transport={player}
      available={available}
      sound="piano"
      aside={
        <button
          type="button"
          onClick={() => setMixing((open) => !open)}
          aria-expanded={mixing}
          aria-controls="mix"
          className={[
            "min-h-[44px] rounded-lg px-4 text-sm font-semibold",
            mixing ? "bg-white text-slate-900" : "bg-white/10 text-white hover:bg-white/15",
          ].join(" ")}
        >
          Mix
        </button>
      }
    >
      {mixing && (
        <MixPanel
          id="mix"
          voices={player.voices}
          mix={player.mix}
          muted={player.muted}
          onLevel={player.setLevel}
          onMute={player.toggleMuted}
        />
      )}
      {!player.hasAudio && !player.failed && (
        <p role="status" className="mt-3 text-center text-xs text-white/75">
          Fetching the piano, {Math.round(player.loaded * 100)}%
        </p>
      )}
      {player.failed && (
        <p role="alert" className="mt-3 text-center text-xs font-semibold text-amber-300">
          The piano did not load. Check your connection and open the song again.
        </p>
      )}
      {player.hasAudio && (
        <p className="mt-3 text-center text-xs text-white/60">
          New player, on trial. Keep the screen on while it plays; you can switch back under your account.
        </p>
      )}
    </PlayerLayout>
  );
}

/**
 * The page both players share: the song's name, its score or sol-fa following
 * the music, the downloads, and the deck. The deck holds the place in the
 * song, the parts, and the controls; `aside` sits beside play, and `children`
 * go under the controls.
 */
function PlayerLayout({
  job,
  onReset,
  transport,
  available,
  sound,
  aside,
  children,
}: {
  job: Job;
  onReset: () => void;
  transport: Transport;
  available: Set<Voice>;
  /** The sound the downloads are offered in. */
  sound: Sound;
  aside: React.ReactNode;
  children: React.ReactNode;
}) {
  const [musicXml, setMusicXml] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [view, setView] = useState<ViewMode>("stave");
  const solfaUrl = job.result.solfa_combined_url;
  const { hasAudio, isPlaying, active, rate, time } = transport;

  useEffect(() => {
    if (!job.result.musicxml_url) return;
    fetchText(job.result.musicxml_url)
      .then(setMusicXml)
      .catch((e) => setLoadError((e as Error).message));
  }, [job.result.musicxml_url]);

  // The same timeline arrives afresh with every check on the song while it is
  // being prepared; what follows the music should only hear of real changes.
  const timelineKey = JSON.stringify(job.result.timeline);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const timeline = useMemo(() => job.result.timeline, [timelineKey]);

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

  const source = job.omr_method ? SOURCE_LABEL[job.omr_method] : undefined;

  // The bar of controls stays over the bottom of the window; the score needs
  // to know how much of it that hides.
  const barRef = useRef<HTMLDivElement>(null);
  const bottomInset = useCallback(() => barRef.current?.offsetHeight ?? 0, []);

  // Until the audio has loaded (a phone waits for the first tap on play) the
  // length comes from the written music.
  const length = transport.duration || writtenLength(timeline);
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
    transport.seek(heldRef.current);
    heldRef.current = null;
    setHeld(null);
  };

  const speedAt = SPEEDS.indexOf(rate);
  const slower = SPEEDS[speedAt - 1];
  const faster = SPEEDS[speedAt + 1];

  return (
    <div className="mx-auto max-w-5xl px-4">
      <div className="mb-5 flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
        <div className="min-w-0">
          <h2 className="break-words text-[1.75rem] leading-[1.1] text-slate-900 sm:text-[2rem]">
            {songTitle(job.filename)}
          </h2>
          <p className="mt-1.5 text-sm text-slate-500">
            {/* A typed sol-fa file has no pages to count. */}
            {[
              job.page_count > 0 &&
                `${job.page_count} page${job.page_count === 1 ? "" : "s"}`,
              source,
            ]
              .filter(Boolean)
              .join(", ")}
          </p>
        </div>
        {solfaUrl && (
          <Segmented label="Notation" options={VIEW_OPTIONS} value={view} onChange={setView} />
        )}
      </div>

      <div className="sheet p-3 sm:p-4">
        {view === "solfa" && solfaUrl ? (
          <SolfaView
            url={solfaUrl}
            activeVoice={active}
            timeline={timeline}
            time={time}
            isPlaying={isPlaying}
            now={transport.now}
            bottomInset={bottomInset}
          />
        ) : musicXml ? (
          <ScoreView
            musicXml={musicXml}
            activeVoice={active}
            voicePartIndex={voicePartIndex}
            partCount={job.detected_parts.length}
            timeline={timeline}
            time={time}
            isPlaying={isPlaying}
            now={transport.now}
            bottomInset={bottomInset}
          />
        ) : loadError ? (
          <p className="p-8 text-center text-red-700">{loadError}</p>
        ) : (
          <p className="p-8 text-center text-slate-500">Loading the score…</p>
        )}
      </div>

      <Downloads job={job} sound={sound} />

      <p className="mt-6 text-sm text-slate-500">
        Finished with this one?{" "}
        <button onClick={onReset} className="font-semibold text-slate-900 underline underline-offset-4">
          Upload another song
        </button>
      </p>

      {/* The deck: everything that plays the song, docked to the bottom of the window. */}
      <div
        ref={barRef}
        className="sticky bottom-0 -mx-4 mt-6 rounded-t-2xl bg-slate-900 p-3 pb-4 text-white shadow-[0_-8px_24px_rgb(var(--slate-900)/0.18)] sm:bottom-3 sm:mx-0 sm:rounded-2xl sm:p-4"
      >
        {hasAudio && (
          <div className="mb-3 flex items-center gap-3">
            <span className="w-9 text-right text-xs tabular-nums text-white/70">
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
              className="h-1.5 min-w-0 flex-1 cursor-pointer accent-white disabled:cursor-default"
            />
            <span className="w-9 text-xs tabular-nums text-white/70">
              {length ? clock(length / rate) : "–:––"}
            </span>
          </div>
        )}

        <PartSelector active={active} available={available} onSelect={transport.selectVoice} />

        <div className="mt-3 grid grid-cols-2 items-center gap-y-3 sm:grid-cols-[1fr_auto_1fr]">
          <div className="order-2 justify-self-start sm:order-1">{aside}</div>

          <div className="order-1 col-span-2 flex items-center justify-center gap-4 sm:order-2 sm:col-span-1">
            <button
              onClick={transport.stop}
              disabled={!hasAudio}
              className="flex h-11 w-11 items-center justify-center rounded-full text-white/85 hover:bg-white/10 disabled:opacity-40"
              aria-label="Back to the start"
            >
              <RestartIcon />
            </button>
            <button
              onClick={transport.toggle}
              disabled={!hasAudio}
              className={[
                "flex h-14 w-14 items-center justify-center rounded-full bg-white text-slate-900 hover:bg-slate-100 disabled:opacity-40",
                isPlaying && transport.isWaiting ? "motion-safe:animate-pulse" : "",
              ].join(" ")}
              aria-label={isPlaying ? "Pause" : "Play"}
            >
              {isPlaying ? <PauseIcon className="h-6 w-6" /> : <PlayIcon className="h-6 w-6" />}
            </button>
            {/* Keeps play in the middle of the row. */}
            <span className="h-11 w-11" aria-hidden="true" />
          </div>

          <div className="order-3 justify-self-end">
            {hasAudio && (
              <div
                role="group"
                aria-label="Speed"
                className="flex items-center rounded-lg bg-white/10 p-1"
              >
                <button
                  onClick={() => transport.setRate(slower)}
                  disabled={slower === undefined}
                  className="h-9 w-9 rounded-md text-lg leading-none text-white hover:bg-white/10 disabled:opacity-30"
                  aria-label="Slower"
                >
                  −
                </button>
                <button
                  onClick={() => transport.setRate(1)}
                  className="min-h-[36px] min-w-[3.25rem] rounded-md px-1 text-sm font-semibold tabular-nums text-white hover:bg-white/10"
                  aria-label={`Speed ${Math.round(rate * 100)} percent. Tap for normal speed`}
                  title="Normal speed"
                >
                  {Math.round(rate * 100)}%
                </button>
                <button
                  onClick={() => transport.setRate(faster)}
                  disabled={faster === undefined}
                  className="h-9 w-9 rounded-md text-lg leading-none text-white hover:bg-white/10 disabled:opacity-30"
                  aria-label="Faster"
                >
                  +
                </button>
              </div>
            )}
          </div>
        </div>

        {children}
      </div>
    </div>
  );
}
