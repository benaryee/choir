import { navigate } from "../lib/router";
import { songTitle, when } from "../lib/format";
import type { JobSummary } from "../types";

const STATUS: Record<JobSummary["status"], { label: string; tone: string }> = {
  queued: { label: "Waiting", tone: "bg-slate-100 text-slate-600" },
  running: { label: "Being prepared", tone: "bg-indigo-50 text-indigo-700" },
  needs_review: { label: "Needs your help", tone: "bg-amber-50 text-amber-700" },
  succeeded: { label: "Ready", tone: "bg-emerald-50 text-emerald-700" },
  failed: { label: "Could not be read", tone: "bg-red-50 text-red-700" },
};

/** Songs as rows that open the song; `owner` is shown where it is known. */
export function SongList({ songs, empty }: { songs: JobSummary[]; empty: string }) {
  if (songs.length === 0) {
    return <p className="p-8 text-center text-sm text-slate-400">{empty}</p>;
  }
  return (
    <ul className="divide-y divide-slate-100">
      {songs.map((song) => (
        <li key={song.id}>
          <button
            onClick={() => navigate(`/songs/${song.id}`)}
            className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left hover:bg-slate-50"
          >
            <span className="min-w-0">
              <span className="block truncate font-medium text-slate-800">
                {songTitle(song.filename)}
              </span>
              <span className="block text-xs text-slate-400">
                {[song.owner, when(song.created_at)].filter(Boolean).join(" · ")}
              </span>
            </span>
            <span
              className={`shrink-0 rounded-full px-2.5 py-1 text-xs font-medium ${STATUS[song.status].tone}`}
            >
              {STATUS[song.status].label}
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}
