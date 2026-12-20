import { useState } from "react";
import { changePassword } from "../api";
import { Field } from "./Field";
import type { User } from "../types";

/** A person's own details, and where they change their password. */
export function AccountScreen({ user }: { user: User }) {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setNotice(null);
    try {
      await changePassword(current, next);
      setCurrent("");
      setNext("");
      setNotice({ ok: true, text: "Your password has been changed." });
    } catch (err) {
      setNotice({ ok: false, text: (err as Error).message });
    }
    setBusy(false);
  };

  return (
    <div className="mx-auto max-w-md px-4">
      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
        <h2 className="text-xl font-semibold text-slate-800">{user.name}</h2>
        <p className="text-sm text-slate-500">{user.phone}</p>

        <form onSubmit={submit} className="mt-6 space-y-4">
          <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-400">
            Change password
          </h3>
          <Field
            label="Current password"
            type="password"
            value={current}
            onChange={(e) => setCurrent(e.target.value)}
            autoComplete="current-password"
            required
          />
          <Field
            label="New password"
            type="password"
            value={next}
            onChange={(e) => setNext(e.target.value)}
            autoComplete="new-password"
            minLength={8}
            hint="At least 8 characters."
            required
          />
          {notice && (
            <p
              role="status"
              className={`rounded-lg p-3 text-sm ${
                notice.ok ? "bg-emerald-50 text-emerald-700" : "bg-red-50 text-red-600"
              }`}
            >
              {notice.text}
            </p>
          )}
          <button
            type="submit"
            disabled={busy}
            className="w-full rounded-lg bg-indigo-600 px-4 py-2.5 font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            {busy ? "One moment…" : "Change password"}
          </button>
        </form>
      </div>
    </div>
  );
}
