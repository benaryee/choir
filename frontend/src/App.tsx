import { AccountScreen } from "./components/AccountScreen";
import { AuthScreen } from "./components/AuthScreen";
import { SongScreen } from "./components/SongScreen";
import { SongsScreen } from "./components/SongsScreen";
import { UploadScreen } from "./components/UploadScreen";
import { AdminScreen } from "./components/admin/AdminScreen";
import { useSession } from "./hooks/useSession";
import { navigate, usePath } from "./lib/router";
import type { Me } from "./types";

function NavLink({ to, path, children }: { to: string; path: string; children: React.ReactNode }) {
  const here = to === "/" ? path === "/" : path.startsWith(to);
  return (
    <a
      href={to}
      onClick={(e) => {
        e.preventDefault();
        navigate(to);
      }}
      aria-current={here ? "page" : undefined}
      className={[
        "rounded-md px-2.5 py-1.5 text-sm font-medium",
        here ? "bg-indigo-50 text-indigo-700" : "text-slate-600 hover:bg-slate-100",
      ].join(" ")}
    >
      {children}
    </a>
  );
}

/** The page a signed-in person is on, from the address. */
function Page({ path, me, refresh }: { path: string; me: Me; refresh: () => void }) {
  const song = path.match(/^\/songs\/([0-9a-f]+)$/);
  if (song) return <SongScreen jobId={song[1]} />;
  if (path === "/upload") {
    return <UploadScreen onUploaded={(jobId) => navigate(`/songs/${jobId}`)} />;
  }
  if (path === "/account") return <AccountScreen user={me.user} />;
  if (path.startsWith("/admin") && me.user.is_admin) {
    return <AdminScreen path={path.slice("/admin".length)} />;
  }
  // Coming back to the list is when new practice time should show.
  return <SongsScreen me={me} onShown={refresh} />;
}

export default function App() {
  const { me, refresh, signOut } = useSession();
  const path = usePath();

  return (
    <div className="min-h-screen">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-3">
          <a
            href="/"
            onClick={(e) => {
              e.preventDefault();
              navigate("/");
            }}
            className="flex items-center gap-2"
          >
            <span className="text-2xl">🎵</span>
            <h1 className="text-lg font-bold text-slate-800">Dominion Classical Choir Practice App</h1>
          </a>
          {me && (
            <nav className="flex flex-wrap items-center gap-1">
              <NavLink to="/" path={path}>My songs</NavLink>
              {me.user.is_admin && <NavLink to="/admin" path={path}>Admin</NavLink>}
              <NavLink to="/account" path={path}>{me.user.name.split(" ")[0]}</NavLink>
              <button
                onClick={async () => {
                  await signOut();
                  navigate("/");
                }}
                className="rounded-md px-2.5 py-1.5 text-sm font-medium text-slate-600 hover:bg-slate-100"
              >
                Sign out
              </button>
            </nav>
          )}
        </div>
      </header>

      <main className="py-10">
        {me === undefined ? (
          <p className="text-center text-slate-400">Loading…</p>
        ) : me === null ? (
          <AuthScreen onSignedIn={refresh} />
        ) : (
          <Page path={path} me={me} refresh={refresh} />
        )}
      </main>
    </div>
  );
}
