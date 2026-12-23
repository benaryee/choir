// Which player a person uses: the standard one, which streams a finished
// recording, or the one on trial, which plays the notes on the device. The
// choice is remembered on the device, like the look.

import { useSyncExternalStore } from "react";

export type PlayerChoice = "standard" | "live";

const KEY = "choir.player";
const CHANGED = "choir:player";

export function savedPlayer(): PlayerChoice {
  try {
    return window.localStorage.getItem(KEY) === "live" ? "live" : "standard";
  } catch {
    return "standard"; // storage is off in some private modes
  }
}

export function choosePlayer(choice: PlayerChoice) {
  try {
    window.localStorage.setItem(KEY, choice);
  } catch {
    /* nothing to remember it in */
  }
  window.dispatchEvent(new Event(CHANGED));
}

function subscribe(onChange: () => void) {
  window.addEventListener(CHANGED, onChange);
  return () => window.removeEventListener(CHANGED, onChange);
}

export function usePlayerChoice(): PlayerChoice {
  return useSyncExternalStore(subscribe, savedPlayer);
}
