import { useEffect, useState } from "react";
import { fetchAllSongs, fetchOverview, fetchPeople } from "../../api";
import { duration, songTitle, when } from "../../lib/format";
import { navigate } from "../../lib/router";
import { SOUND_LABELS, VOICE_LABELS } from "../../types";
import type { Activity, AdminOverview, AdminPerson, JobSummary } from "../../types";
import { Card } from "../Card";
import { Segmented } from "../Segmented";
import { SongList } from "../SongList";
import { PersonScreen } from "./PersonScreen";

type Tab = "overview" | "people" | "songs";

const TABS: { value: Tab; label: string }[] = [
  { value: "overview", label: "Overview" },
  { value: "people", label: "People" },
  { value: "songs", label: "Songs" },
];

/** Loads one thing from the server when the screen opens. */
function useLoaded<T>(load: () => Promise<T>) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    load()
      .then(setData)
      .catch((e) => setError((e as Error).message));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return { data, error };
}

function Waiting({ error }: { error: string | null }) {
  return (
    <p className={`p-8 text-center text-sm ${error ? "text-red-500" : "text-slate-400"}`}>
      {error ?? "Loading…"}
    </p>
  );
}

/**
 * The admin portal: who has joined, what they have uploaded and how much
 * they practise. `path` is the part of the address after /admin.
 */
export function AdminScreen({ path }: { path: string }) {
  const [, section, id] = path.split("/");
  if (section === "people" && id) return <PersonScreen userId={Number(id)} />;
  const tab: Tab = section === "people" || section === "songs" ? section : "overview";

  return (
    <div className="mx-auto max-w-5xl px-4">
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-semibold text-slate-800">Admin portal</h2>
        <Segmented
          label="Section"
          options={TABS}
          value={tab}
          onChange={(next) => navigate(next === "overview" ? "/admin" : `/admin/${next}`)}
        />
      </div>
      {tab === "overview" && <Overview />}
      {tab === "people" && <People />}
      {tab === "songs" && <Songs />}
    </div>
  );
}

function Stat({ label, value, note }: { label: string; value: string | number; note?: string }) {
  return (
    <Card className="p-4">
      <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">{label}</p>
      <p className="mt-1 text-2xl font-semibold text-slate-800">{value}</p>
      {note && <p className="text-xs text-slate-500">{note}</p>}
    </Card>
  );
}

function describe(item: Activity): string {
  if (item.what === "joined") return `joined with code ${item.detail}`;
  if (item.what === "uploaded") {
    const outcome =
      item.status === "succeeded" ? "" : item.status === "failed" ? " (could not be read)" : " (in progress)";
    return `uploaded “${songTitle(item.detail)}”${outcome}`;
  }
  const part = item.voice ? VOICE_LABELS[item.voice] : "";
  const sound = item.sound ? SOUND_LABELS[item.sound].toLowerCase() : "";
  return `practised “${songTitle(item.detail)}” — ${part}, ${sound}, ${duration(item.seconds ?? 0)} that day`;
}

function Overview() {
  const { data, error } = useLoaded<AdminOverview>(fetchOverview);
  if (!data) return <Waiting error={error} />;
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Members" value={data.members} note={`${data.new_members_week} new in 7 days`} />
        <Stat label="Practised in 7 days" value={data.active_week} note="people" />
        <Stat
          label="Practice time"
          value={duration(data.practice_week_seconds)}
          note={`in 7 days · ${duration(data.practice_total_seconds)} in all`}
        />
        <Stat label="Songs" value={data.songs} note={`${data.songs_week} uploaded in 7 days`} />
      </div>

      <Card title="Latest activity">
        {data.activity.length === 0 ? (
          <p className="p-8 text-center text-sm text-slate-400">Nothing has happened yet.</p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {data.activity.map((item, index) => (
              <li key={index} className="flex flex-wrap justify-between gap-x-4 px-4 py-2.5 text-sm">
                <span className="text-slate-700">
                  <span className="font-medium text-slate-900">{item.who}</span> {describe(item)}
                </span>
                <span className="text-xs text-slate-400">{when(item.at)}</span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

function People() {
  const { data, error } = useLoaded<AdminPerson[]>(fetchPeople);
  if (!data) return <Waiting error={error} />;
  return (
    <Card className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="border-b border-slate-100 text-xs uppercase tracking-wide text-slate-400">
          <tr>
            {["Name", "Phone", "Code", "Joined", "Last seen", "Songs", "Practice, 7 days", "Practice, all"].map(
              (heading) => (
                <th key={heading} className="whitespace-nowrap px-4 py-3 font-semibold">
                  {heading}
                </th>
              )
            )}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {data.map(({ user, songs, week_seconds, total_seconds }) => (
            <tr
              key={user.id}
              onClick={() => navigate(`/admin/people/${user.id}`)}
              className="cursor-pointer hover:bg-slate-50"
            >
              <td className="whitespace-nowrap px-4 py-2.5 font-medium text-slate-800">
                {user.name}
                {user.is_admin && <span className="ml-2 text-xs font-normal text-indigo-600">admin</span>}
                {!user.is_active && <span className="ml-2 text-xs font-normal text-red-600">off</span>}
              </td>
              <td className="whitespace-nowrap px-4 py-2.5 text-slate-600">{user.phone}</td>
              <td className="whitespace-nowrap px-4 py-2.5 text-slate-600">{user.signup_code}</td>
              <td className="whitespace-nowrap px-4 py-2.5 text-slate-600">{when(user.created_at)}</td>
              <td className="whitespace-nowrap px-4 py-2.5 text-slate-600">{when(user.last_seen_at)}</td>
              <td className="px-4 py-2.5 text-slate-600">{songs}</td>
              <td className="whitespace-nowrap px-4 py-2.5 text-slate-600">{duration(week_seconds)}</td>
              <td className="whitespace-nowrap px-4 py-2.5 text-slate-600">{duration(total_seconds)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}

function Songs() {
  const { data, error } = useLoaded<JobSummary[]>(fetchAllSongs);
  if (!data) return <Waiting error={error} />;
  return (
    <Card>
      <SongList songs={data} empty="Nobody has uploaded a song yet." />
    </Card>
  );
}
