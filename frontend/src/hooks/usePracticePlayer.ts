import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { SOUNDS } from "../types";
import type { JobResult, Sound, Voice } from "../types";

// Playback speeds on offer, as a fraction of the written tempo.
export const SPEEDS = [0.5, 0.6, 0.7, 0.8, 0.9, 1, 1.1, 1.2, 1.3, 1.4, 1.5];

const SOUND_KEY = "choir.sound";

/** The file that plays when ``voice`` is chosen in ``sound``. */
export function trackFor(
  result: JobResult,
  sound: Sound,
  voice: Voice
): string | undefined {
  const tracks = result.sounds?.[sound];
  if (tracks) {
    if (voice === "full") return tracks.solo.full;
    return tracks.practice[voice] ?? tracks.solo[voice];
  }
  // A job from before sounds existed has the sung tracks only.
  return sound === "voice" ? result.audio[voice] : undefined;
}

function rememberedSound(): Sound | null {
  try {
    const saved = window.localStorage.getItem(SOUND_KEY);
    return SOUNDS.includes(saved as Sound) ? (saved as Sound) : null;
  } catch {
    return null; // storage is off in some private modes
  }
}

/**
 * Plays a piece one part at a time. Each part is a single audio file with
 * that voice in front of the others, so the browser's own player does the
 * work: it streams the file, keeps the pitch when the speed changes, and
 * carries on with the screen off. Changing part or sound swaps the file and
 * picks up at the same moment in the music.
 */
export function usePracticePlayer(result: JobResult) {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const loadedRef = useRef<string | null>(null);
  // Where to pick up once a newly chosen file can be played.
  const resumeRef = useRef<{ at: number; playing: boolean } | null>(null);
  const rateRef = useRef(1);

  const sounds = useMemo(
    () => SOUNDS.filter((s) => trackFor(result, s, "full") !== undefined),
    [result]
  );
  const [sound, setSoundState] = useState<Sound>(() => {
    const saved = rememberedSound();
    return saved && sounds.includes(saved) ? saved : sounds[0] ?? "voice";
  });
  const [active, setActive] = useState<Voice>("full");
  const [rate, setRateState] = useState(1);
  const [isPlaying, setIsPlaying] = useState(false);
  const [isWaiting, setIsWaiting] = useState(false);
  const [time, setTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [failed, setFailed] = useState(false);

  const hasAudio = sounds.length > 0;

  const load = useCallback((url: string | undefined, keepPlace: boolean) => {
    const audio = audioRef.current;
    if (!audio || !url || url === loadedRef.current) return;
    // A file that is still on its way in has no place of its own yet: carry
    // over the one it was itself asked to pick up.
    const from = resumeRef.current ?? {
      at: audio.currentTime,
      playing: !audio.paused && !audio.ended,
    };
    const playing = keepPlace && from.playing;
    resumeRef.current = { at: keepPlace ? from.at : 0, playing };
    loadedRef.current = url;
    setFailed(false);
    audio.src = url;
    audio.load();
    // Asked for here, while still inside the tap that chose the new part:
    // phones refuse a play() that does not come from a touch.
    if (playing) audio.play().catch(() => setIsPlaying(false));
  }, []);

  // One audio element for the life of the screen.
  useEffect(() => {
    const audio = new Audio();
    audio.preload = "auto";
    audioRef.current = audio;

    const onMetadata = () => {
      // A new file starts at normal speed and at the beginning.
      audio.playbackRate = rateRef.current;
      setDuration(Number.isFinite(audio.duration) ? audio.duration : 0);
      const resume = resumeRef.current;
      if (resume && resume.at > 0) {
        audio.currentTime = Math.min(resume.at, audio.duration || resume.at);
      }
    };
    const onCanPlay = () => {
      // Some phones ignore a jump made before the file is ready: make it again.
      const resume = resumeRef.current;
      resumeRef.current = null;
      if (resume && Math.abs(audio.currentTime - resume.at) > 0.3) {
        audio.currentTime = Math.min(resume.at, audio.duration || resume.at);
      }
      setIsWaiting(false);
    };
    const onTime = () => {
      // While a new file loads the clock reads zero; keep showing the old place.
      if (!resumeRef.current) setTime(audio.currentTime);
    };
    const onPlay = () => setIsPlaying(true);
    const onPause = () => setIsPlaying(false);
    const onWaiting = () => setIsWaiting(true);
    const onPlaying = () => setIsWaiting(false);
    const onError = () => {
      setFailed(true);
      setIsPlaying(false);
      setIsWaiting(false);
    };

    audio.addEventListener("loadedmetadata", onMetadata);
    audio.addEventListener("durationchange", onMetadata);
    audio.addEventListener("canplay", onCanPlay);
    audio.addEventListener("timeupdate", onTime);
    audio.addEventListener("seeked", onTime);
    audio.addEventListener("play", onPlay);
    audio.addEventListener("pause", onPause);
    audio.addEventListener("ended", onPause);
    audio.addEventListener("waiting", onWaiting);
    audio.addEventListener("playing", onPlaying);
    audio.addEventListener("error", onError);

    return () => {
      audio.pause();
      audio.removeAttribute("src");
      audio.load();
      audioRef.current = null;
      loadedRef.current = null;
    };
  }, []);

  // Line up the first file, and a new one whenever the piece changes.
  const url = trackFor(result, sound, active);
  useEffect(() => {
    load(url, loadedRef.current !== null);
  }, [url, load]);

  const selectVoice = useCallback(
    (voice: Voice) => {
      setActive(voice);
      load(trackFor(result, sound, voice), true);
    },
    [load, result, sound]
  );

  const selectSound = useCallback(
    (next: Sound) => {
      setSoundState(next);
      try {
        window.localStorage.setItem(SOUND_KEY, next);
      } catch {
        /* nothing to remember it in */
      }
      load(trackFor(result, next, active), true);
    },
    [active, load, result]
  );

  const setRate = useCallback((next: number) => {
    rateRef.current = next;
    setRateState(next);
    const audio = audioRef.current;
    if (!audio) return;
    // The default too, or the next file chosen would drop back to full speed.
    audio.defaultPlaybackRate = next;
    audio.playbackRate = next;
  }, []);

  const seek = useCallback((seconds: number) => {
    const audio = audioRef.current;
    if (!audio) return;
    const limit = Number.isFinite(audio.duration) ? audio.duration : seconds;
    const target = Math.max(0, Math.min(seconds, limit));
    if (resumeRef.current) {
      resumeRef.current.at = target;
    } else if (audio.readyState === 0) {
      // Nothing is loaded yet (a phone waits for the first tap on play):
      // remember the place and go there once the file arrives.
      resumeRef.current = { at: target, playing: false };
    } else {
      audio.currentTime = target;
    }
    setTime(target);
  }, []);

  const toggle = useCallback(() => {
    const audio = audioRef.current;
    if (!audio) return;
    if (audio.paused || audio.ended) {
      if (audio.error) {
        // The last attempt to fetch the file failed: ask for it again.
        resumeRef.current = { at: audio.currentTime, playing: true };
        setFailed(false);
        audio.load();
      }
      audio.play().catch(() => setIsPlaying(false));
    } else {
      audio.pause();
    }
  }, []);

  const stop = useCallback(() => {
    const audio = audioRef.current;
    if (!audio) return;
    audio.pause();
    seek(0);
  }, [seek]);

  /** The position right now, for anything that follows the music closely. */
  const now = useCallback(() => {
    const audio = audioRef.current;
    if (!audio) return 0;
    return resumeRef.current ? resumeRef.current.at : audio.currentTime;
  }, []);

  return {
    hasAudio,
    sounds,
    sound,
    selectSound,
    active,
    selectVoice,
    rate,
    setRate,
    isPlaying,
    isWaiting,
    failed,
    time,
    duration,
    seek,
    toggle,
    stop,
    now,
  };
}
