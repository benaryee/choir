import { useEffect } from "react";
import { reportPractice } from "../api";
import type { Sound, Voice } from "../types";

// How often time is sent while the music keeps playing.
const REPORT_EVERY_MS = 20_000;

/**
 * Tells the server how long each part is listened to. Time is counted by the
 * clock while the music plays, whatever speed it plays at, and sent every so
 * often, when the part or sound changes, when the music stops, and when the
 * page is closed.
 */
export function usePracticeLog(jobId: string, voice: Voice, sound: Sound, isPlaying: boolean) {
  useEffect(() => {
    if (!isPlaying) return;
    let since = performance.now();
    const send = () => {
      const now = performance.now();
      const seconds = (now - since) / 1000;
      since = now;
      // Less than a second is a slip of the finger, not practice.
      if (seconds >= 1) reportPractice(jobId, voice, sound, seconds);
    };
    const timer = window.setInterval(send, REPORT_EVERY_MS);
    window.addEventListener("pagehide", send);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("pagehide", send);
      send();
    };
  }, [jobId, voice, sound, isPlaying]);
}
