import { useEffect, useState } from "react";
import { fetchPerson, resetPassword, setActive } from "../../api";
import { duration, songTitle, when } from "../../lib/format";
import { navigate } from "../../lib/router";
import { SOUND_LABELS, VOICE_LABELS } from "../../types";
import type { AdminPersonDetail } from "../../types";
import { Card } from "../Card";
import { SongList } from "../SongList";

const BUTTON =
  "rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium text-slate-600 hover:bg-slate-100 disabled:opacity-50";

/** One member, as the admin sees them: their songs, their practice, their account. */
export function PersonScreen({ userId }: { userId: number }) {
  const [person, setPerson] = useState<AdminPersonDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [newPassword, setNewPassword] = useState<string | null>(null);
  // Their old password stops working at once, so a reset is asked for twice.
  const [confirmingReset, setConfirmingReset] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    fetchPerson(userId)
      .then(setPerson)
      .catch((e) => setError((e as Error).message));
  }, [userId]);

  if (!person) {
    return (
      <p className={`p-8 text-center text-sm ${error ? "text-red-500" : "text-slate-400"}`}>
        {error ?? "Loading…"}
      </p>
    );
  }
  const { user } = person;

  const act = async (action: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (e) {
      setError((e as Error).message);
    }
    setBusy(false);
  };

  const reset = () =>
    act(async () => {
      setConfirmingReset(false);
      setNewPassword((await resetPassword(user.id)).password);
    });

  const toggle = () =>
    act(async () => {
      const updated = await setActive(user.id, !user.is_active);
      setPerson({ ...person, user: updated });
    });

  return (
    <div className="mx-auto max-w-5xl space-y-6 px-4">
      <button onClick={() => navigate("/admin/people")} className="text-sm text-indigo-600 hover:underline">
        ← All people
      </button>

      <Card className="p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="text-xl font-semibold text-slate-800">
              {user.name}
              {user.is_admin && <span className="ml-2 text-sm font-normal text-indigo-600">admin</span>}
              {!user.is_active && <span className="ml-2 text-sm font-normal text-red-600">turned off</span>}
            </h2>
            <p className="text-sm text-slate-500">
              {user.phone} · code {user.signup_code} · joined {when(user.created_at)} · last seen{" "}
              {when(user.last_seen_at)}
            </p>
            <p className="mt-1 text-sm text-slate-500">
              Practised {duration(person.practice.week_seconds)} in the last 7 days,{" "}
              {duration(person.practice.total_seconds)} in all.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {confirmingReset ? (
              <>
                <button
                  onClick={reset}
                  disabled={busy}
                  className="rounded-lg bg-amber-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-amber-700 disabled:opacity-50"
                >
                  Yes, give a new password
                </button>
                <button onClick={() => setConfirmingReset(false)} className={BUTTON}>
                  Cancel
                </button>
              </>
            ) : (
              <button onClick={() => setConfirmingReset(true)} disabled={busy} className={BUTTON}>
                Reset password
              </button>
            )}
            <button onClick={toggle} disabled={busy} className={BUTTON}>
              {user.is_active ? "Turn account off" : "Turn account on"}
            </button>
          </div>
        </div>
        {confirmingReset && (
          <p className="mt-3 text-sm text-amber-700">
            {user.name}’s current password will stop working, and they will be signed out.
          </p>
        )}
        {newPassword && (
          <p role="status" className="mt-4 rounded-lg bg-amber-50 p-3 text-sm text-amber-800">
            New password for {user.name}:{" "}
            <code className="select-all rounded bg-white px-2 py-0.5 font-mono text-base">{newPassword}</code>
            <br />
            Pass it on to them now. It is not shown again, and they can change it under their account.
          </p>
        )}
        {error && (
          <p role="alert" className="mt-4 rounded-lg bg-red-50 p-3 text-sm text-red-600">
            {error}
          </p>
        )}
      </Card>

      <Card title="What they practised">
        {person.practised.length === 0 ? (
          <p className="p-8 text-center text-sm text-slate-400">No practice yet.</p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {person.practised.map((row) => (
              <li
                key={`${row.job_id}/${row.voice}/${row.sound}`}
                className="flex flex-wrap justify-between gap-x-4 px-4 py-2.5 text-sm"
              >
                <span className="text-slate-700">
                  <span className="font-medium text-slate-900">{songTitle(row.song)}</span> —{" "}
                  {VOICE_LABELS[row.voice]}, {SOUND_LABELS[row.sound].toLowerCase()}
                </span>
                <span className="text-xs text-slate-500">
                  {duration(row.seconds)} · last on {row.last_day}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card title="Their songs">
        <SongList songs={person.songs} empty="No songs uploaded yet." />
      </Card>
    </div>
  );
}
