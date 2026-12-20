import { useState } from "react";
import { changePassword } from "../api";
import { THEMES, applyTheme, savedTheme } from "../lib/theme";
import { Field } from "./Field";
import type { User } from "../types";

/** A person's own details, and where they change their password. */
export function AccountScreen({ user }: { user: User }) {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [busy, setBusy] = useState(false);
  const [theme, setTheme] = useState(savedTheme);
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

        <h3 className="mt-6 text-sm font-semibold uppercase tracking-wide text-slate-400">Look</h3>
        <div role="radiogroup" aria-label="Look" className="mt-3 grid grid-cols-2 gap-2">
          {THEMES.map((option) => (
            <button
              key={option.id}
              type="button"
              role="radio"
              aria-checked={theme === option.id}
              onClick={() => {
                applyTheme(option.id);
                setTheme(option.id);
              }}
              className={[
                "rounded-lg border-2 p-3 text-left",
                theme === option.id ? "border-indigo-600" : "border-slate-200 hover:border-indigo-400",
              ].join(" ")}
            >
              <span className="flex gap-1" aria-hidden="true">
                {option.swatch.map((colour) => (
                  <span
                    key={colour}
                    className="h-5 w-5 rounded-full border border-black/10"
                    style={{ backgroundColor: colour }}
                  />
                ))}
              </span>
              <span className="mt-2 block text-sm font-medium text-slate-800">{option.name}</span>
              <span className="block text-xs text-slate-500">{option.note}</span>
            </button>
          ))}
        </div>
        <p className="mt-2 text-xs text-slate-400">Remembered on this phone or computer.</p>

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
