import { SOUND_LABELS, VOICES, VOICE_LABELS } from "../types";
import type { Job, Sound, Voice } from "../types";

function DownloadLink({
  href,
  label,
  filename,
}: {
  href: string;
  label: string;
  filename: string;
}) {
  return (
    <a
      href={href}
      download={filename}
      className="rounded-full border border-slate-300 bg-white px-3 py-1 text-xs font-medium text-slate-600 hover:border-indigo-400 hover:text-indigo-600"
    >
      ↓ {label}
    </a>
  );
}

/**
 * Download links for everything the pipeline produced: the stave (MusicXML),
 * the whole-piece tonic sol-fa, and per-voice audio + sol-fa. The audio comes
 * in the sound the player is set to.
 */
export function Downloads({ job, sound }: { job: Job; sound: Sound }) {
  const { musicxml_url, solfa_combined_url, solfa } = job.result;
  const inSound = job.result.sounds?.[sound]?.solo;
  const audio = inSound ?? job.result.audio;
  // The sung tracks keep the plain name they have always been saved under.
  const soundTag = inSound && sound !== "voice" ? ` (${SOUND_LABELS[sound].toLowerCase()})` : "";
  const solfaPdf = job.result.solfa_pdf ?? {};
  const solfaCombinedPdf = job.result.solfa_combined_pdf_url;
  const voices = VOICES.filter((v) => v !== "full") as Voice[];

  // Saved files carry the song's name, so parts of different songs can be
  // told apart on a phone. Sol-fa comes as a PDF sheet, which any phone
  // opens; jobs from before the sheets existed fall back to plain text.
  const song = job.filename.replace(/\.[^.]+$/, "").trim() || "score";
  const solfaFile = (what: string, pdf: boolean) =>
    `${song} - ${what} sol-fa.${pdf ? "pdf" : "txt"}`;

  const hasPerVoice = voices.some((v) => audio[v] || solfa[v]);
  if (!musicxml_url && !solfa_combined_url && !hasPerVoice) return null;

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs font-semibold uppercase tracking-wide text-slate-400">
          Score
        </span>
        {musicxml_url && (
          <DownloadLink
            href={musicxml_url}
            label="Stave (MusicXML)"
            filename={`${song}.musicxml`}
          />
        )}
        {(solfaCombinedPdf || solfa_combined_url) && (
          <DownloadLink
            href={(solfaCombinedPdf || solfa_combined_url)!}
            label="Tonic Sol-fa"
            filename={solfaFile("all parts", Boolean(solfaCombinedPdf))}
          />
        )}
      </div>

      {hasPerVoice && (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-semibold uppercase tracking-wide text-slate-400">
            Parts
          </span>
          {voices.map((voice) => (
            <span key={voice} className="flex items-center gap-1">
              {audio[voice] && (
                <DownloadLink
                  href={audio[voice]!}
                  label={`${VOICE_LABELS[voice]} MP3`}
                  filename={`${song} - ${VOICE_LABELS[voice]}${soundTag}.mp3`}
                />
              )}
              {(solfaPdf[voice] || solfa[voice]) && (
                <DownloadLink
                  href={(solfaPdf[voice] || solfa[voice])!}
                  label={`${VOICE_LABELS[voice]} Sol-fa`}
                  filename={solfaFile(VOICE_LABELS[voice], Boolean(solfaPdf[voice]))}
                />
              )}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
