import { useState } from "react";
import { submitCorrections } from "../api";
import { SINGLE_VOICES, VOICE_COLORS, VOICE_LABELS } from "../types";
import type { Job, Voice } from "../types";

/**
 * Manual correction UI shown when OMR confidence is low. The detected parts are
 * listed beside the user's page image so they can confirm or fix voice labels
 * before the pipeline continues. A part left as "Not sung" (an organ staff,
 * say) gets no practice track. Polling picks the job up again once the server
 * has the answers.
 */
export function CorrectionScreen({ job }: { job: Job }) {
  const [assignments, setAssignments] = useState<Record<string, Voice | null>>(() =>
    Object.fromEntries(job.detected_parts.map((p) => [p.id, p.suggested_voice]))
  );
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async () => {
    setSubmitting(true);
    setError(null);
    try {
      await submitCorrections(
        job.id,
        Object.entries(assignments).flatMap(([part_id, voice]) =>
          voice ? [{ part_id, voice }] : []
        )
      );
    } catch (e) {
      setError((e as Error).message);
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-5xl px-4">
      <div className="mb-6 rounded-xl bg-amber-50 p-4 text-amber-800">
        <p className="font-semibold">We need your help reading this score.</p>
        <p className="text-sm">
          Confidence was low
          {job.omr_confidence != null
            ? ` (${Math.round(job.omr_confidence * 100)}%)`
            : ""}
          . Confirm the voice for each detected part.
        </p>
      </div>

      <div className="grid gap-6 md:grid-cols-2">
        <div className="space-y-3">
          {job.detected_parts.map((part) => (
            <div
              key={part.id}
              className="rounded-lg border border-slate-200 bg-white p-4"
            >
              <div className="flex items-center justify-between">
                <span className="font-medium text-slate-700">{part.label}</span>
                <span className="text-xs text-slate-400">
                  {Math.round(part.confidence * 100)}% conf.
                </span>
              </div>
              <div className="mt-3 flex flex-wrap gap-2">
                {[...SINGLE_VOICES, null].map((voice) => {
                  const selected = assignments[part.id] === voice;
                  return (
                    <button
                      key={voice ?? "none"}
                      onClick={() =>
                        setAssignments((a) => ({ ...a, [part.id]: voice }))
                      }
                      aria-pressed={selected}
                      className="rounded-full px-3 py-1 text-sm font-medium transition-colors"
                      style={{
                        backgroundColor: selected
                          ? voice
                            ? VOICE_COLORS[voice]
                            : "#64748b"
                          : "#f1f5f9",
                        color: selected ? "white" : "#475569",
                      }}
                    >
                      {voice ? VOICE_LABELS[voice] : "Not sung"}
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </div>

        <div className="space-y-3">
          {job.page_image_urls.map((url, i) => (
            <img
              key={url}
              src={url}
              alt={`Page ${i + 1}`}
              className="w-full rounded-lg border border-slate-200 bg-white"
            />
          ))}
        </div>
      </div>

      {error && (
        <p className="mt-4 rounded-lg bg-red-50 p-3 text-sm text-red-600">{error}</p>
      )}

      <div className="mt-6 flex justify-end">
        <button
          onClick={submit}
          disabled={submitting}
          className="rounded-lg bg-indigo-600 px-6 py-2 font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
        >
          {submitting ? "Continuing…" : "Confirm parts & continue"}
        </button>
      </div>
    </div>
  );
}
