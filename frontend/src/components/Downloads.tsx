import { SINGLE_VOICES, SOUND_LABELS, VOICE_LABELS } from "../types";
import { songTitle } from "../lib/format";
import type { Job, Sound } from "../types";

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
      className="inline-flex min-h-[36px] items-center rounded-lg border border-slate-300 bg-white px-3 text-sm font-medium text-slate-700 hover:border-slate-900 hover:text-slate-900"
    >
      {label}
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
  const audio = job.result.sounds[sound]?.solo ?? {};
  // The sung tracks carry no tag: the file name alone means "the choir".
  const soundTag = sound !== "voice" ? ` (${SOUND_LABELS[sound].toLowerCase()})` : "";
  const solfaPdf = job.result.solfa_pdf;
  const solfaCombinedPdf = job.result.solfa_combined_pdf_url;
  const voices = SINGLE_VOICES;

  // Saved files carry the song's name, so parts of different songs can be
  // told apart on a phone. Sol-fa comes as a PDF sheet, which any phone
  // opens; where a sheet could not be written the plain text stands in.
  const song = songTitle(job.filename);
  const solfaFile = (what: string, pdf: boolean) =>
    `${song} - ${what} sol-fa.${pdf ? "pdf" : "txt"}`;

  const hasPerVoice = voices.some((v) => audio[v] || solfa[v]);
  if (!musicxml_url && !solfa_combined_url && !hasPerVoice) return null;

  const row = "flex flex-wrap items-center gap-2";
  const heading = "w-full text-sm font-semibold text-slate-900 sm:w-20";

  return (
    <details className="group mt-4 border-y border-slate-200">
      <summary className="flex min-h-[48px] cursor-pointer list-none items-center justify-between font-semibold text-slate-900 [&::-webkit-details-marker]:hidden">
        Download the tracks and sheets
        <span aria-hidden="true" className="text-xl leading-none text-slate-500 group-open:hidden">+</span>
        <span aria-hidden="true" className="hidden text-xl leading-none text-slate-500 group-open:inline">−</span>
      </summary>
      <div className="space-y-4 pb-4">
        <div className={row}>
          <span className={heading}>Whole score</span>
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
              label="Tonic sol-fa"
              filename={solfaFile("all parts", Boolean(solfaCombinedPdf))}
            />
          )}
        </div>

        {voices.map((voice) =>
          audio[voice] || solfaPdf[voice] || solfa[voice] ? (
            <div key={voice} className={row}>
              <span className={heading}>{VOICE_LABELS[voice]}</span>
              {audio[voice] && (
                <DownloadLink
                  href={audio[voice]!}
                  label="Sound (MP3)"
                  filename={`${song} - ${VOICE_LABELS[voice]}${soundTag}.mp3`}
                />
              )}
              {(solfaPdf[voice] || solfa[voice]) && (
                <DownloadLink
                  href={(solfaPdf[voice] || solfa[voice])!}
                  label="Sol-fa sheet"
                  filename={solfaFile(VOICE_LABELS[voice], Boolean(solfaPdf[voice]))}
                />
              )}
            </div>
          ) : null
        )}
      </div>
    </details>
  );
}
