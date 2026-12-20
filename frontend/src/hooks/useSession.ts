import { useCallback, useEffect, useState } from "react";
import { fetchMe, signOut as endSession, whenSignedOut } from "../api";
import type { Me } from "../types";

/**
 * Who is signed in. `me` is undefined until the server has answered, null
 * when nobody is signed in.
 */
export function useSession() {
  const [me, setMe] = useState<Me | null | undefined>(undefined);

  /** Ask the server again: after signing in, or to pick up new practice time. */
  const refresh = useCallback(async () => {
    try {
      setMe(await fetchMe());
    } catch {
      setMe(null);
    }
  }, []);

  useEffect(() => {
    whenSignedOut(() => setMe(null));
    refresh();
  }, [refresh]);

  const signOut = useCallback(async () => {
    await endSession().catch(() => {
      /* signed out on this device either way */
    });
    setMe(null);
  }, []);

  return { me, refresh, signOut };
}
