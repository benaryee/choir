import { CorrectionScreen } from "./CorrectionScreen";
import { PlayerScreen } from "./PlayerScreen";
import { ProgressBar } from "./ProgressBar";
import { useJobStatus } from "../hooks/useJobStatus";
import { navigate } from "../lib/router";

/** One song, from the moment it is uploaded to the player it ends up in. */
export function SongScreen({ jobId }: { jobId: string }) {
  const { job, error } = useJobStatus(jobId);

  if (!job) {
    return (
      <div className="text-center">
        <p className={error ? "text-sm text-red-500" : "text-slate-400"}>
          {error ?? "Loading the song…"}
        </p>
        {error && (
          <button
            onClick={() => navigate("/")}
            className="mt-4 rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-600 hover:bg-slate-100"
          >
            Back to my songs
          </button>
        )}
      </div>
    );
  }

  if (job.status === "needs_review") return <CorrectionScreen job={job} />;

  if (job.status === "succeeded") {
    return <PlayerScreen key={job.id} job={job} onReset={() => navigate("/upload")} />;
  }

  if (job.status === "failed") {
    return (
      <div className="mx-auto max-w-2xl px-4">
        <div className="rounded-xl border border-red-200 bg-red-50 p-6">
          <h2 className="font-semibold text-red-700">
            We could not turn “{job.filename}” into practice tracks
          </h2>
          {job.error && (
            <p className="mt-2 whitespace-pre-wrap break-words text-sm text-red-600">
              {job.error}
            </p>
          )}
          <button
            onClick={() => navigate("/upload")}
            className="mt-4 rounded-lg bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700"
          >
            Try another file
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-2xl px-4">
      <div className="rounded-xl border border-slate-200 bg-white p-8 shadow-sm">
        <h2 className="mb-6 text-center text-lg font-semibold text-slate-700">
          Processing “{job.filename}”
        </h2>
        <ProgressBar job={job} />
        <p className="mt-6 text-center text-xs text-slate-400">
          You can leave this page. The song will be waiting under My songs.
        </p>
      </div>
    </div>
  );
}
