import { navigate } from "../lib/router";
import { songTitle, when } from "../lib/format";
import { useTheme } from "../lib/theme";
import type { JobSummary } from "../types";

const STATUS: Record<JobSummary["status"], { label: string; tone: string; dot: string }> = {
  queued: { label: "Waiting", tone: "bg-slate-100 text-slate-600", dot: "bg-slate-400" },
  running: { label: "Being prepared", tone: "bg-indigo-50 text-indigo-700", dot: "bg-indigo-500" },
  needs_review: { label: "Needs your help", tone: "bg-amber-50 text-amber-700", dot: "bg-amber-600" },
  succeeded: { label: "Ready", tone: "bg-emerald-50 text-emerald-700", dot: "bg-green-600" },
  failed: { label: "Could not be read", tone: "bg-red-50 text-red-700", dot: "bg-red-600" },
};

// Cover tiles for the Modern look. None of these is a voice's colour.
const COVERS = ["#94A3B8", "#818CF8", "#34D399", "#FBBF24", "#F472B6", "#60A5FA"];

function coverFor(title: string): string {
  let sum = 0;
  for (const letter of title) sum += letter.charCodeAt(0);
  return COVERS[sum % COVERS.length];
}

/** Songs as rows that open the song; `owner` is shown where it is known. */
export function SongList({ songs, empty }: { songs: JobSummary[]; empty: string }) {
  const theme = useTheme();
  if (songs.length === 0) {
    return <p className="p-8 text-center text-sm text-slate-400">{empty}</p>;
  }

  // Modern: a cover tile, a bold name, and the status as a dot and a word.
  // Royal: each song a card of its own. Classic and Hymnal: rows under hairlines.
  const list = { modern: "flex flex-col gap-4 p-4", royal: "flex flex-col gap-3 p-3" }[theme as string]
    ?? "divide-y divide-slate-100";
  const row = {
    modern: "flex w-full items-center gap-4 text-left",
    royal:
      "flex min-h-[72px] w-full items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 text-left shadow-[0_8px_24px_rgba(91,33,182,0.08)] hover:bg-slate-50",
  }[theme as string] ?? "flex min-h-[60px] w-full items-center justify-between gap-3 px-4 py-3 text-left hover:bg-slate-50";
  const name = {
    modern: "text-[15px] font-bold",
    royal: "text-[15px] font-bold",
    hymnal: "font-serif text-base font-semibold",
  }[theme as string] ?? "font-medium";

  return (
    <ul className={list}>
      {songs.map((song) => {
        const title = songTitle(song.filename);
        const status = STATUS[song.status];
        return (
          <li key={song.id}>
            <button onClick={() => navigate(`/songs/${song.id}`)} className={row}>
              {theme === "modern" && (
                <span
                  aria-hidden="true"
                  className="flex h-12 w-12 shrink-0 items-center justify-center rounded-lg text-lg font-bold text-white"
                  style={{ backgroundColor: coverFor(title) }}
                >
                  {title.charAt(0).toUpperCase()}
                </span>
              )}
              <span className="min-w-0 flex-1">
                <span className={`block truncate text-slate-800 ${name}`}>{title}</span>
                <span className="mt-0.5 block text-xs text-slate-400">
                  {[song.owner, when(song.created_at)].filter(Boolean).join(" · ")}
                </span>
              </span>
              {theme === "modern" ? (
                <span className="flex shrink-0 items-center gap-1.5 text-xs font-medium text-slate-500">
                  <span className={`h-2 w-2 rounded-full ${status.dot}`} />
                  {status.label}
                </span>
              ) : (
                <span className={`shrink-0 rounded-full px-2.5 py-1 text-xs font-medium ${status.tone}`}>
                  {status.label}
                </span>
              )}
            </button>
          </li>
        );
      })}
    </ul>
  );
}
