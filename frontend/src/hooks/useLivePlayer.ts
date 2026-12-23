import { useCallback, useEffect, useRef, useState } from "react";
import { LiveEngine, TRACKS } from "../lib/liveEngine";
import type { Sung, Track, VoiceNotes } from "../lib/liveEngine";
import type { JobResult, Voice } from "../types";

/** How loud each track is, from 0 to 1. */
export type Mix = Record<Track, number>;

// The mix a part starts from: the chosen voice in front of the others, or
// the whole choir evenly, with the chords quietly underneath either way.
function mixFor(focus: Voice): Mix {
  const voice = (track: Track) => (focus === "full" ? 0.8 : track === focus ? 1 : 0.3);
  return {
    soprano: voice("soprano"),
    alto: voice("alto"),
    tenor: voice("tenor"),
    bass: voice("bass"),
    chords: 0.35,
  };
}

interface ScreenLock {
  release(): Promise<void>;
}

/**
 * Plays a piece on the device itself, note by note (see ``LiveEngine``). It
 * answers to the same controls as the standard player, and adds a mix: each
 * voice, and the chords under them, has a volume of its own.
 */
export function useLivePlayer(result: JobResult) {
  const engineRef = useRef<LiveEngine | null>(null);
  const [loaded, setLoaded] = useState(0); // how much of the piano has arrived, 0 to 1
  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState(false);
  const [voices, setVoices] = useState<Sung[]>([]);
  const [isPlaying, setIsPlaying] = useState(false);
  const [time, setTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [rate, setRateState] = useState(1);
  const [active, setActive] = useState<Voice>("full");
  const [mix, setMix] = useState<Mix>(() => mixFor("full"));
  const [muted, setMuted] = useState<Set<Track>>(new Set());

  const notesUrl = result.notes_url ?? null;
  const timelineKey = JSON.stringify(result.timeline);

  // Fetch the song's notes and the piano, once for the song.
  useEffect(() => {
    const timeline = result.timeline;
    if (!notesUrl || !timeline) return;
    let cancelled = false;
    let engine: LiveEngine | null = null;
    setReady(false);
    setFailed(false);
    setLoaded(0);
    (async () => {
      const response = await fetch(notesUrl);
      if (!response.ok) throw new Error(`The notes could not be fetched (${response.status})`);
      const notes = (await response.json()) as VoiceNotes;
      if (cancelled) return;
      engine = new LiveEngine(notes, timeline);
      engine.onEnded = () => {
        setIsPlaying(false);
        setTime(engine ? engine.duration : 0);
      };
      await engine.load((fraction) => !cancelled && setLoaded(fraction));
      if (cancelled) return;
      engineRef.current = engine;
      setVoices(engine.voices);
      setDuration(engine.duration);
      setReady(true);
    })().catch(() => !cancelled && setFailed(true));
    return () => {
      cancelled = true;
      engine?.close();
      engineRef.current = null;
      setIsPlaying(false);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [notesUrl, timelineKey]);

  // The mix on the page is the mix in the ear.
  useEffect(() => {
    const engine = engineRef.current;
    if (!engine || !ready) return;
    for (const track of TRACKS) engine.setLevel(track, muted.has(track) ? 0 : mix[track]);
  }, [mix, muted, ready]);

  // While the music plays, keep the clock on the page moving and the screen awake:
  // a phone that locks its screen stops sound made this way.
  useEffect(() => {
    if (!isPlaying) return;
    const clock = window.setInterval(() => setTime(engineRef.current?.now() ?? 0), 125);
    let lock: ScreenLock | null = null;
    const stayAwake = () => {
      const wakeLock = (navigator as unknown as { wakeLock?: { request(kind: "screen"): Promise<ScreenLock> } })
        .wakeLock;
      if (document.visibilityState !== "visible" || !wakeLock) return;
      wakeLock.request("screen").then(
        (held) => (lock = held),
        () => undefined // the phone may refuse, when its battery is low for one
      );
    };
    stayAwake();
    document.addEventListener("visibilitychange", stayAwake);
    return () => {
      window.clearInterval(clock);
      document.removeEventListener("visibilitychange", stayAwake);
      void lock?.release();
    };
  }, [isPlaying]);

  const toggle = useCallback(() => {
    const engine = engineRef.current;
    if (!engine) return;
    if (engine.isPlaying) {
      engine.pause();
      setTime(engine.now());
      setIsPlaying(false);
    } else {
      void engine.play().then(() => setIsPlaying(engine.isPlaying));
    }
  }, []);

  const seek = useCallback((seconds: number) => {
    const engine = engineRef.current;
    if (!engine) return;
    engine.seek(seconds);
    setTime(engine.now());
  }, []);

  const stop = useCallback(() => {
    const engine = engineRef.current;
    if (!engine) return;
    engine.pause();
    engine.seek(0);
    setIsPlaying(false);
    setTime(0);
  }, []);

  const setRate = useCallback((next: number) => {
    setRateState(next);
    engineRef.current?.setRate(next);
  }, []);

  const selectVoice = useCallback((voice: Voice) => {
    setActive(voice);
    setMix(mixFor(voice));
    setMuted(new Set());
  }, []);

  const setLevel = useCallback((track: Track, level: number) => {
    setMix((current) => ({ ...current, [track]: level }));
    // Moving a silenced track's slider is asking to hear it.
    setMuted((current) => {
      if (!current.has(track)) return current;
      const next = new Set(current);
      next.delete(track);
      return next;
    });
  }, []);

  const toggleMuted = useCallback((track: Track) => {
    setMuted((current) => {
      const next = new Set(current);
      if (!next.delete(track)) next.add(track);
      return next;
    });
  }, []);

  const now = useCallback(() => engineRef.current?.now() ?? 0, []);

  return {
    hasAudio: ready,
    isWaiting: false,
    failed,
    loaded,
    voices,
    isPlaying,
    time,
    duration,
    rate,
    setRate,
    active,
    selectVoice,
    mix,
    muted,
    setLevel,
    toggleMuted,
    seek,
    toggle,
    stop,
    now,
  };
}
