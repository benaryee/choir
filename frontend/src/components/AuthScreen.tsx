import { useState } from "react";
import { signIn, signUp } from "../api";
import { Field } from "./Field";
import { Mark } from "./Mark";
import { Segmented } from "./Segmented";

type Mode = "signin" | "signup";

const MODES: { value: Mode; label: string }[] = [
  { value: "signin", label: "Sign in" },
  { value: "signup", label: "Create account" },
];

/** Signing in, or opening an account with the choir's referral code. */
export function AuthScreen({ onSignedIn }: { onSignedIn: () => void }) {
  const [mode, setMode] = useState<Mode>("signin");
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (mode === "signup") await signUp({ name, phone, password, code });
      else await signIn(phone, password);
      onSignedIn();
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto grid max-w-5xl items-start gap-x-16 gap-y-8 px-4 md:grid-cols-[1fr_24rem] md:pt-6">
      <div>
        {/* On a phone the mark is already in the bar just above. */}
        <Mark entering className="hidden h-20 w-[6.5rem] md:block" />
        <h2 className="max-w-[14ch] md:mt-5 text-[2.25rem] leading-[1.05] text-slate-900 md:text-[3.25rem]">
          Learn your part before rehearsal
        </h2>
        <p className="mt-4 max-w-[46ch] text-slate-600">
          Upload a hymn or an anthem, then listen to soprano, alto, tenor or bass on its own, with the
          rest of the choir quietly behind it.
        </p>
      </div>

      <div className="sheet p-5 sm:p-7">
        <div className="mb-6">
          <Segmented
            label="Sign in or create an account"
            options={MODES}
            value={mode}
            onChange={(next) => {
              setMode(next);
              setError(null);
            }}
          />
        </div>

        <form onSubmit={submit} className="space-y-4">
          {mode === "signup" && (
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
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete={mode === "signup" ? "new-password" : "current-password"}
            minLength={mode === "signup" ? 8 : undefined}
            hint={mode === "signup" ? "At least 8 characters." : undefined}
            required
          />
          {mode === "signup" && (
            <Field
              label="Referral code"
              className="uppercase"
              value={code}
              onChange={(e) => setCode(e.target.value)}
              autoCapitalize="characters"
              autoComplete="off"
              hint="Your choir director gives you this."
              required
            />
          )}

          {error && (
            <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-600">
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={busy}
            className="btn-primary w-full"
          >
            {busy ? "One moment…" : mode === "signup" ? "Create account" : "Sign in"}
          </button>
        </form>

        <p className="mt-5 text-xs text-slate-500">
          {mode === "signup"
            ? "Your choir director can see your name, phone number, the songs you upload and how long you practise."
            : "Forgotten your password? Ask your choir director for a new one."}
        </p>
      </div>
    </div>
  );
}
