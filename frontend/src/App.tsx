import { AccountScreen } from "./components/AccountScreen";
import { AuthScreen } from "./components/AuthScreen";
import { SongScreen } from "./components/SongScreen";
import { SongsScreen } from "./components/SongsScreen";
import { TopBar } from "./components/TopBar";
import { UploadScreen } from "./components/UploadScreen";
import { AdminScreen } from "./components/admin/AdminScreen";
import { useSession } from "./hooks/useSession";
import { navigate, usePath } from "./lib/router";
import type { Me } from "./types";

/** The page a signed-in person is on, from the address. */
function Page({
  path,
  me,
  refresh,
  onSignOut,
}: {
  path: string;
  me: Me;
  refresh: () => void;
  onSignOut: () => void;
}) {
  const song = path.match(/^\/songs\/([0-9a-f]+)$/);
  if (song) return <SongScreen jobId={song[1]} />;
  if (path === "/upload") {
    return <UploadScreen onUploaded={(jobId) => navigate(`/songs/${jobId}`)} />;
  }
  if (path === "/account") return <AccountScreen user={me.user} onSignOut={onSignOut} />;
  if (path.startsWith("/admin") && me.user.is_admin) {
    return <AdminScreen path={path.slice("/admin".length)} />;
  }
  // Coming back to the list is when new practice time should show.
  return <SongsScreen me={me} onShown={refresh} />;
}

export default function App() {
  const { me, refresh, signOut } = useSession();
  const path = usePath();

  const leave = async () => {
    await signOut();
    navigate("/");
  };

  return (
    <div className="min-h-screen">
      <TopBar user={me?.user ?? null} path={path} onSignOut={leave} />

      <main className="py-8 sm:py-12">
        {me === undefined ? (
          <p className="text-center text-slate-500">Loading…</p>
        ) : me === null ? (
          <AuthScreen onSignedIn={refresh} />
        ) : (
          <Page path={path} me={me} refresh={refresh} onSignOut={leave} />
        )}
      </main>
    </div>
  );
}
