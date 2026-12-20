import { useEffect, useState } from "react";
import { fetchMySongs } from "../api";
import { duration } from "../lib/format";
import { navigate } from "../lib/router";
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

  return (
    <div className="mx-auto max-w-3xl px-4">
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-slate-800">
            Welcome, {me.user.name.split(" ")[0]}
          </h2>
          <p className="text-sm text-slate-500">
            {me.practice.total_seconds > 0
              ? `You practised ${duration(me.practice.week_seconds)} in the last 7 days, ${duration(me.practice.total_seconds)} in all.`
              : "Upload a song and press play to start practising."}
          </p>
        </div>
        <button
          onClick={() => navigate("/upload")}
          className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
        >
          Upload a song
        </button>
      </div>

      <Card title="My songs">
        {error ? (
          <p className="p-8 text-center text-sm text-red-500">{error}</p>
        ) : songs === null ? (
          <p className="p-8 text-center text-sm text-slate-400">Loading your songs…</p>
        ) : (
          <SongList songs={songs} empty="You have not uploaded a song yet." />
        )}
      </Card>
    </div>
  );
}
