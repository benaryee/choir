/** A song's name: its file name without the ending. */
export function songTitle(filename: string): string {
  return filename.replace(/\.[^.]+$/, "").trim() || "Untitled";
}

/** A length of practice in words: "45 sec", "12 min", "1 h 05 min". */
export function duration(seconds: number): string {
  if (seconds < 60) return `${Math.round(seconds)} sec`;
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} min`;
  return `${Math.floor(minutes / 60)} h ${String(minutes % 60).padStart(2, "0")} min`;
}

/** A moment as a short date and time: "20 Dec, 14:05". */
export function when(timestamp: number | null): string {
  if (!timestamp) return "never";
  return new Date(timestamp * 1000).toLocaleString(undefined, {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}
