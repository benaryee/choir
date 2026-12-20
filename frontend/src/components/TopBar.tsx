import { navigate } from "../lib/router";
import { Mark } from "./Mark";
import { useTheme } from "../lib/theme";
import type { Theme } from "../lib/theme";
import type { User } from "../types";

// How each look draws the bar, its name and its links.
const LOOK: Record<Theme, { bar: string; name: string; link: string; active: string }> = {
  classic: {
    bar: "border-b border-slate-200 bg-white",
    name: "text-slate-800",
    link: "rounded-md px-2.5 py-1.5 text-slate-600 hover:bg-slate-100",
    active: "rounded-md px-2.5 py-1.5 bg-indigo-50 text-indigo-700",
  },
  hymnal: {
    bar: "border-b border-[#B8892B] bg-white",
    name: "text-slate-800",
    link: "rounded-md px-3 py-2 text-slate-500 hover:bg-slate-50",
    active: "rounded-md px-3 py-2 bg-indigo-50 text-indigo-600",
  },
  modern: {
    bar: "border-b border-slate-200",
    name: "text-slate-900",
    link: "rounded-lg px-3 py-2 text-slate-600 hover:bg-slate-100",
    active: "rounded-lg px-3 py-2 font-semibold text-slate-900 underline decoration-2 underline-offset-8",
  },
  royal: {
    bar: "bg-indigo-600",
    name: "text-white",
    link: "rounded-full px-4 py-2 font-semibold text-white/80 hover:bg-white/10",
    active: "rounded-full px-4 py-2 font-semibold bg-white/20 text-white",
  },
};

function go(to: string) {
  return (e: React.MouseEvent) => {
    e.preventDefault();
    navigate(to);
  };
}

/** The bar across the top of every page: the choir's name, and the signed-in person's links. */
export function TopBar({
  user,
  path,
  onSignOut,
}: {
  user: User | null;
  path: string;
  onSignOut: () => void;
}) {
  const theme = useTheme();
  const look = LOOK[theme];

  const link = (to: string, label: string, extra = "") => {
    const here = to === "/" ? path === "/" : path.startsWith(to);
    return (
      <a
        href={to}
        onClick={go(to)}
        aria-current={here ? "page" : undefined}
        className={`text-sm font-medium ${here ? look.active : look.link} ${extra}`}
      >
        {label}
      </a>
    );
  };

  // Modern: the mark and the choir's name on the page itself, the links on
  // one line with them, and the account as a round badge. Signing out is on
  // the account page.
  if (theme === "modern") {
    return (
      <header className={look.bar}>
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-3 px-4 py-3">
          <a href="/" onClick={go("/")} className="flex min-w-0 items-center gap-2.5 rounded-lg">
            <Mark className="h-6 w-8 shrink-0" />
            <h1 className={`text-[15px] leading-[1.15] sm:text-lg ${look.name}`}>
              Dominion Classical Choir
            </h1>
          </a>
          {user && (
            <nav className="flex shrink-0 items-center gap-1">
              {/* On a phone the choir's name already leads to the songs. */}
              {link("/", "My songs", "hidden sm:block")}
              {user.is_admin && link("/admin", "Admin")}
              <a
                href="/account"
                onClick={go("/account")}
                aria-label={`${user.name}, your account`}
                aria-current={path === "/account" ? "page" : undefined}
                className={[
                  "ml-1 flex h-10 w-10 items-center justify-center rounded-full text-[15px] font-bold",
                  path === "/account"
                    ? "bg-slate-900 text-white"
                    : "border border-slate-300 bg-white text-slate-900 hover:bg-slate-100",
                ].join(" ")}
              >
                {user.name.charAt(0).toUpperCase()}
              </a>
            </nav>
          )}
        </div>
      </header>
    );
  }

  return (
    <header className={look.bar}>
      <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-3">
        <a href="/" onClick={go("/")} className="flex items-center gap-2">
          <span className="text-2xl">🎵</span>
          <h1 className={`text-lg font-bold leading-tight ${look.name}`}>
            Dominion Classical Choir Practice App
          </h1>
        </a>
        {user && (
          <nav className={`flex flex-wrap items-center gap-1 ${theme === "royal" ? "w-full" : ""}`}>
            {link("/", "My songs")}
            {user.is_admin && link("/admin", "Admin")}
            {link("/account", user.name.split(" ")[0])}
            <button onClick={onSignOut} className={`text-sm font-medium ${look.link}`}>
              Sign out
            </button>
          </nav>
        )}
      </div>
    </header>
  );
}
