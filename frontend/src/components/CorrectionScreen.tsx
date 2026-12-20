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
      <h2 className="text-[2rem] leading-[1.1] text-slate-900">Who sings each line?</h2>
      <p className="mb-6 mt-3 max-w-prose text-slate-600">
        We were not sure when reading this score. Choose the voice for each line we found, then
        carry on.
      </p>

      <div className="grid gap-6 md:grid-cols-2">
        <div className="space-y-3">
          {job.detected_parts.map((part) => (
            <div
              key={part.id}
              className="sheet p-4"
            >
              <div className="flex items-center justify-between">
                <span className="font-medium text-slate-700">{part.label}</span>
                <span className="text-xs text-slate-500">
                  {Math.round(part.confidence * 100)}% sure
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
                      className="min-h-[40px] rounded-lg px-3.5 text-sm font-semibold transition-colors"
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
          className="btn-primary"
        >
          {submitting ? "Carrying on…" : "Carry on"}
        </button>
      </div>
    </div>
  );
}
