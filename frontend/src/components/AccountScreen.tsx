import { useState } from "react";
import { changePassword } from "../api";
import { choosePlayer, usePlayerChoice } from "../lib/playerChoice";
import type { PlayerChoice } from "../lib/playerChoice";
import { THEMES, applyTheme, savedTheme } from "../lib/theme";
import { Field } from "./Field";
import type { User } from "../types";

const PLAYERS: { id: PlayerChoice; name: string; note: string }[] = [
  {
    id: "standard",
    name: "Standard",
    note: "Plays a finished recording. Carries on with the screen off.",
  },
  {
    id: "live",
    name: "New player (trial)",
    note: "Starts at once, with a volume for every voice. On a phone it needs the screen on.",
  },
];

/** A person's own details: the look and the player they use, and their password. */
export function AccountScreen({ user, onSignOut }: { user: User; onSignOut: () => void }) {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [busy, setBusy] = useState(false);
  const [theme, setTheme] = useState(savedTheme);
  const player = usePlayerChoice();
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
      <div>
        <h2 className="text-[2rem] leading-[1.1] text-slate-900">{user.name}</h2>
        <p className="mt-1.5 text-slate-600">{user.phone}</p>

        <h3 className="mt-10 border-b-2 border-slate-900 pb-2 text-lg text-slate-900">Look</h3>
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
                "rounded-lg border-2 bg-white p-3 text-left",
                theme === option.id ? "border-slate-900" : "border-slate-200 hover:border-slate-400",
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
        <p className="mt-2 text-xs text-slate-500">Remembered on this phone or computer.</p>

        <h3 className="mt-10 border-b-2 border-slate-900 pb-2 text-lg text-slate-900">Player</h3>
        <div role="radiogroup" aria-label="Player" className="mt-3 grid gap-2">
          {PLAYERS.map((option) => (
            <button
              key={option.id}
              type="button"
              role="radio"
              aria-checked={player === option.id}
              onClick={() => choosePlayer(option.id)}
              className={[
                "rounded-lg border-2 bg-white p-3 text-left",
                player === option.id ? "border-slate-900" : "border-slate-200 hover:border-slate-400",
              ].join(" ")}
            >
              <span className="block text-sm font-medium text-slate-800">{option.name}</span>
              <span className="block text-xs text-slate-500">{option.note}</span>
            </button>
          ))}
        </div>
        <p className="mt-2 text-xs text-slate-500">
          Remembered on this phone or computer. The new player's piano is the Salamander Grand Piano by
          Alexander Holm, used under the Creative Commons Attribution 3.0 licence.
        </p>

        <form onSubmit={submit} className="mt-10 space-y-4">
          <h3 className="border-b-2 border-slate-900 pb-2 text-lg text-slate-900">Password</h3>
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
            className="btn-primary w-full"
          >
            {busy ? "One moment…" : "Change password"}
          </button>
        </form>

        <button onClick={onSignOut} className="btn-quiet mt-10 w-full">
          Sign out
        </button>
      </div>
    </div>
  );
}
