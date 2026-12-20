import { useEffect, useRef, useState } from "react";
import { ApiError, fetchJob } from "../api";
import type { Job } from "../types";

const TERMINAL = new Set(["succeeded", "failed"]);
const POLL_MS = 1500;

/**
 * Polls the backend for a job's status until it reaches a terminal state.
 * `needs_review` keeps polling so the UI auto-resumes once the user submits
 * corrections and the server flips the job back to `running`.
 */
export function useJobStatus(jobId: string | null) {
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState<string | null>(null);
  const timer = useRef<number | null>(null);

  useEffect(() => {
    // The job on screen belongs to the last upload; a new one starts clean.
    setJob(null);
    setError(null);
    if (!jobId) return;
    let cancelled = false;

    const poll = async () => {
      try {
        const next = await fetchJob(jobId);
        if (cancelled) return;
        setJob(next);
        if (!TERMINAL.has(next.status)) {
          timer.current = window.setTimeout(poll, POLL_MS);
        }
      } catch (e) {
        if (cancelled) return;
        // A song that is not there (or not this person's) will not appear by
        // asking again; anything else is likely a dropped connection.
        const gone = e instanceof ApiError && (e.status === 404 || e.status === 401);
        setError(gone ? "This song could not be found." : (e as Error).message);
        if (!gone) timer.current = window.setTimeout(poll, POLL_MS * 2);
      }
    };

    poll();
    return () => {
      cancelled = true;
      if (timer.current) window.clearTimeout(timer.current);
    };
  }, [jobId]);

  return { job, error };
}
