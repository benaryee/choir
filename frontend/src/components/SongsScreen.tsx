import { useEffect, useState } from "react";
import { fetchMySongs } from "../api";
import { duration } from "../lib/format";
import { navigate } from "../lib/router";
import { useTheme } from "../lib/theme";
import { Card } from "./Card";
import { SongList } from "./SongList";
import type { JobSummary, Me } from "../types";

/** A person's own page: their songs and how much they have practised. */
export function SongsScreen({ me, onShown }: { me: Me; onShown: () => void }) {
  const [songs, setSongs] = useState<JobSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    onShown();
    fetchMySongs()
      .then(setSongs)
      .catch((e) => setError((e as Error).message));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const theme = useTheme();
  const { week_seconds: week, total_seconds: total } = me.practice;
  const greeting = `Welcome, ${me.user.name.split(" ")[0]}`;
  const nothingYet = "Upload a song and press play to start practising.";
  const upload = () => navigate("/upload");

  const songs_ = error ? (
    <p className="p-8 text-center text-sm text-red-500">{error}</p>
  ) : songs === null ? (
    <p className="p-8 text-center text-sm text-slate-400">Loading your songs…</p>
  ) : (
    <SongList songs={songs} empty="You have not uploaded a song yet." />
  );

  // Modern: a big greeting, practice time as two tiles, one wide button, an open list.
  if (theme === "modern") {
    return (
      <div className="mx-auto flex max-w-3xl flex-col gap-6 px-4">
        <h2 className="text-[28px] leading-tight text-slate-800">{greeting}</h2>
        {total > 0 ? (
          <div className="grid grid-cols-2 gap-4">
            {[
              [duration(week), "last 7 days"],
              [duration(total), "in all"],
            ].map(([figure, label]) => (
              <div key={label} className="rounded-xl bg-slate-100 p-4 text-center">
                <span className="block text-xl font-extrabold text-slate-800">{figure}</span>
                <span className="block text-xs font-medium text-slate-500">practised, {label}</span>
              </div>
            ))}
          </div>
        ) : (
          <p className="text-sm text-slate-500">{nothingYet}</p>
        )}
        <button
          onClick={upload}
          className="w-full rounded-full bg-indigo-500 px-6 py-4 text-[15px] font-bold text-white hover:opacity-90"
        >
          Upload a song
        </button>
        <div>
          <h3 className="mb-1 text-lg font-bold text-slate-800">My songs</h3>
          <div className="-mx-4">{songs_}</div>
        </div>
      </div>
    );
  }

  // Royal: a tinted panel that greets, shows the practice time large and holds the button.
  if (theme === "royal") {
    return (
      <div className="mx-auto max-w-3xl px-4">
        <div className="mb-8 flex flex-col items-center rounded-xl border border-slate-200 bg-slate-100 p-6 text-center">
          <h2 className="mb-3 text-2xl font-bold text-slate-800">{greeting}</h2>
          {total > 0 ? (
            <div className="mb-6">
              <p className="font-semibold text-slate-500">You practised</p>
              <p className="text-4xl font-bold text-[#A16207]">{duration(week)}</p>
              <p className="mt-1 text-sm font-semibold text-slate-500">
                in the last 7 days, <span className="text-[#A16207]">{duration(total)}</span> in all.
              </p>
            </div>
          ) : (
            <p className="mb-6 text-sm font-semibold text-slate-500">{nothingYet}</p>
          )}
          <button
            onClick={upload}
            className="min-h-[44px] w-full max-w-[240px] rounded-full bg-indigo-600 px-8 text-sm font-bold text-white shadow-md hover:bg-indigo-700"
          >
            Upload a song
          </button>
        </div>
        <h3 className="mb-1 px-2 text-xs font-bold uppercase tracking-wider text-slate-500">My songs</h3>
        <div className="-mx-3">{songs_}</div>
      </div>
    );
  }

  // Classic and Hymnal: greeting and button side by side, the songs in a card.
  const hymnal = theme === "hymnal";
  return (
    <div className="mx-auto max-w-3xl px-4">
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className={`font-semibold text-slate-800 ${hymnal ? "text-2xl" : "text-xl"}`}>{greeting}</h2>
          <p className={`text-sm text-slate-500 ${hymnal ? "mt-1 border-l-2 border-[#B8892B] py-1 pl-3" : ""}`}>
            {total > 0
              ? `You practised ${duration(week)} in the last 7 days, ${duration(total)} in all.`
              : nothingYet}
          </p>
        </div>
        <button
          onClick={upload}
          className="min-h-[44px] rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
        >
          Upload a song
        </button>
      </div>
      <Card title="My songs">{songs_}</Card>
    </div>
  );
}
