import { useState } from "react";
import { signIn, signUp } from "../api";
import { Field } from "./Field";

type Mode = "signin" | "signup";

const COPY: Record<Mode, { title: string; lead: string; submit: string; other: string; switchTo: string }> = {
  signin: {
    title: "Welcome back",
    lead: "Sign in with your phone number to get to your songs.",
    submit: "Sign in",
    other: "New here?",
    switchTo: "Create an account",
  },
  signup: {
    title: "Create your account",
    lead: "You need the referral code your choir director gave you.",
    submit: "Create account",
    other: "Already have an account?",
    switchTo: "Sign in",
  },
};

// The four voices as they read on the dark panel: their own colours, lightened.
const VOICES = [
  ["Soprano", "#fb7185"],
  ["Alto", "#a78bfa"],
  ["Tenor", "#22d3ee"],
  ["Bass", "#4ade80"],
] as const;

/**
 * Signing in, or opening an account with the choir's referral code. It has
 * the window to itself: a dark panel that says what the app is for, and the
 * form on a sheet that rises over it on a phone and sits beside it on a
 * computer.
 */
export function AuthScreen({ onSignedIn }: { onSignedIn: () => void }) {
  const [mode, setMode] = useState<Mode>("signin");
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const copy = COPY[mode];
  const joining = mode === "signup";

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (joining) await signUp({ name, phone, password, code });
      else await signIn(phone, password);
      onSignedIn();
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-screen flex-col bg-slate-900 md:grid md:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
      <div className="px-6 pb-12 pt-8 text-white md:flex md:min-h-screen md:flex-col md:justify-between md:p-10 lg:p-14">
        <p className="font-display text-lg font-bold">Practise App</p>
        <div className="mt-6 md:mt-0">
          <p
            aria-hidden="true"
            className="flex flex-wrap gap-x-3 font-display text-[1.3rem] font-bold leading-tight md:block md:text-[clamp(2.5rem,5.4vw,4.5rem)] md:leading-[1.02]"
          >
            {VOICES.map(([voice, colour]) => (
              <span key={voice} className="md:block" style={{ color: colour }}>
                {voice}
              </span>
            ))}
          </p>
          <p className="mt-3 max-w-[38ch] text-[15px] text-white/75 md:mt-8 md:text-base">
            Hear your own part on its own, with the rest of the choir quietly behind it, before you
            get to rehearsal.
          </p>
        </div>
      </div>

      <main className="-mt-5 flex-1 rounded-t-2xl bg-[var(--page)] px-6 pb-10 pt-8 md:mt-0 md:flex md:min-h-screen md:items-center md:rounded-none md:px-14">
        <div className="mx-auto w-full max-w-sm">
          <h1 className="text-[2rem] leading-[1.1] text-slate-900">{copy.title}</h1>
          <p className="mt-2 text-slate-600">{copy.lead}</p>

          <form onSubmit={submit} className="mt-7 space-y-4">
            {joining && (
              <Field
                label="Referral code"
                className="uppercase"
                value={code}
                onChange={(e) => setCode(e.target.value)}
                autoCapitalize="characters"
                autoComplete="off"
                required
              />
            )}
            {joining && (
              <Field
                label="Your name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                autoComplete="name"
                required
              />
            )}
            <Field
              label="Phone number"
              type="tel"
              inputMode="tel"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              autoComplete="tel"
              placeholder="024 000 0000"
              required
            />
            <Field
              label="Password"
              type={showPassword ? "text" : "password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete={joining ? "new-password" : "current-password"}
              minLength={joining ? 8 : undefined}
              hint={
                joining
                  ? "At least 8 characters."
                  : "Forgotten it? Ask your choir director for a new one."
              }
              required
              action={
                <button
                  type="button"
                  onClick={() => setShowPassword((shown) => !shown)}
                  aria-pressed={showPassword}
                  className="min-h-[36px] rounded-md px-2 text-sm font-semibold text-slate-600 hover:text-slate-900"
                >
                  {showPassword ? "Hide" : "Show"}
                </button>
              }
            />

            {error && (
              <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-700">
                {error}
              </p>
            )}

            <button type="submit" disabled={busy} className="btn-primary min-h-[48px] w-full">
              {busy ? "One moment…" : copy.submit}
            </button>
          </form>

          {joining && (
            <p className="mt-4 text-xs text-slate-500">
              Your choir director can see your name, phone number, the songs you upload and how long
              you practise.
            </p>
          )}

          <p className="mt-8 border-t border-slate-200 pt-5 text-sm text-slate-600">
            {copy.other}{" "}
            <button
              type="button"
              onClick={() => {
                setMode(joining ? "signin" : "signup");
                setError(null);
              }}
              className="font-semibold text-slate-900 underline underline-offset-4"
            >
              {copy.switchTo}
            </button>
          </p>
        </div>
      </main>
    </div>
  );
}
