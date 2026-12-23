import { CorrectionScreen } from "./CorrectionScreen";
import { PagesBeingRead } from "./PagesBeingRead";
import { PlayerScreen } from "./PlayerScreen";
import { ProgressBar } from "./ProgressBar";
import { useJobStatus } from "../hooks/useJobStatus";
import { songTitle } from "../lib/format";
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
            className="btn-quiet mt-4"
          >
            Back to my songs
          </button>
        )}
      </div>
    );
  }

  if (job.status === "needs_review") return <CorrectionScreen job={job} />;

  // The score is on the page as soon as it has been read; its sound follows
  // a few seconds later, and the player waits for it.
  const scoreReady =
    job.status === "running" &&
    job.stage === "generating_audio" &&
    job.result.timeline !== null &&
    job.result.musicxml_url !== null;
  if (job.status === "succeeded" || scoreReady) {
    return <PlayerScreen key={job.id} job={job} onReset={() => navigate("/upload")} />;
  }

  if (job.status === "failed") {
    return (
      <div className="mx-auto max-w-2xl px-4">
        <div className="rounded-xl border border-red-200 bg-red-50 p-6">
          <h2 className="text-xl text-red-800">
            We could not turn “{songTitle(job.filename)}” into practice tracks
          </h2>
          {job.error && (
            <p className="mt-2 whitespace-pre-wrap break-words text-sm text-red-700">
              {job.error}
            </p>
          )}
          <button
            onClick={() => navigate("/upload")}
            className="btn-primary mt-5"
          >
            Try another file
          </button>
        </div>
      </div>
    );
  }

  // While pages are read, the stage's progress runs from 0.2 to 1 as they finish.
  const thumbs = job.page_thumb_urls ?? [];
  const reading = job.stage === "reading_score";
  const pagesRead = Math.max(
    0,
    Math.min(thumbs.length, Math.floor(((job.progress - 0.2) / 0.8) * thumbs.length + 1e-6))
  );

  return (
    <div className="mx-auto max-w-2xl px-4">
      <h2 className="text-[2rem] leading-[1.1] text-slate-900">{songTitle(job.filename)}</h2>
      <p className="mt-3 text-slate-600">
        We are preparing your practice tracks. You can leave this page; the song will be waiting
        under My songs.
      </p>
      <div className="sheet mt-6 p-5 sm:p-6">
        <PagesBeingRead thumbs={thumbs} done={pagesRead} reading={reading} />
        <ProgressBar job={job} />
      </div>
    </div>
  );
}
