import { useEffect, useState } from "react";

// The app has a handful of pages, so the address bar is read directly rather
// than through a routing library. The server sends the same page for every
// address (see nginx.conf), so a refresh or a shared link lands where it was.

const CHANGED = "choir:navigate";

/** Go to another page of the app without reloading it. */
export function navigate(path: string) {
  if (path !== window.location.pathname) window.history.pushState(null, "", path);
  window.dispatchEvent(new Event(CHANGED));
  window.scrollTo(0, 0);
}

/** The current address, kept up to date as the person moves around. */
export function usePath(): string {
  const [path, setPath] = useState(window.location.pathname);
  useEffect(() => {
    const update = () => setPath(window.location.pathname);
    window.addEventListener("popstate", update);
    window.addEventListener(CHANGED, update);
    return () => {
      window.removeEventListener("popstate", update);
      window.removeEventListener(CHANGED, update);
    };
  }, []);
  return path;
}
