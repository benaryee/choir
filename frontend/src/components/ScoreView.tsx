import { useEffect, useRef } from "react";
import { OpenSheetMusicDisplay } from "opensheetmusicdisplay";
import { VOICE_COLORS } from "../types";
import type { Voice } from "../types";

const INACTIVE_COLOR = "#1e293b";
// applyToStem/Beams/LedgerLines so a switch recolors a whole note, not just its head.
const COLOR_OPTIONS = { applyToStem: true, applyToBeams: true, applyToLedgerLines: true };

/**
 * Renders the extracted MusicXML with OpenSheetMusicDisplay and colours the
 * notes of the active voice part. ``voicePartIndex`` maps a voice onto its
 * index among the ``partCount`` detected parts: one per staff in an open
 * score, two per staff (upper voice first) in a hymnal-style closed score.
 */
export function ScoreView({
  musicXml,
  activeVoice,
  voicePartIndex,
  partCount,
}: {
  musicXml: string;
  activeVoice: Voice;
  voicePartIndex: Partial<Record<Voice, number>>;
  partCount: number;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const osmdRef = useRef<OpenSheetMusicDisplay | null>(null);
  const loadedRef = useRef(false);

  // Load the score once.
  useEffect(() => {
    if (!containerRef.current) return;
    const osmd = new OpenSheetMusicDisplay(containerRef.current, {
      autoResize: true,
      drawingParameters: "default",
      drawPartNames: true,
    });
    osmdRef.current = osmd;
    loadedRef.current = false;

    osmd
      .load(musicXml)
      .then(() => {
        loadedRef.current = true;
        osmd.render();
        colorActive(osmd, activeVoice, voicePartIndex, partCount);
      })
      .catch(() => {
        /* invalid MusicXML - leave container empty */
      });

    return () => {
      osmdRef.current = null;
      if (containerRef.current) containerRef.current.innerHTML = "";
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [musicXml]);

  // Recolour when the selected voice changes. This paints each note's
  // already-rendered SVG directly via OSMD's setColor() instead of mutating
  // the model and calling osmd.render() again - a full render re-lays out
  // the whole score (800ms+ on a real multi-page anthem), which is what made
  // switching parts feel sluggish.
  useEffect(() => {
    const osmd = osmdRef.current;
    if (!osmd || !loadedRef.current) return;
    colorActive(osmd, activeVoice, voicePartIndex, partCount);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeVoice]);

  return <div ref={containerRef} className="w-full overflow-x-auto" />;
}

function colorFor(
  partIndex: number,
  activeVoice: Voice,
  voicePartIndex: Partial<Record<Voice, number>>
): string {
  if (activeVoice === "full") {
    const entry = Object.entries(voicePartIndex).find(
      ([, idx]) => idx === partIndex
    );
    return entry ? VOICE_COLORS[entry[0] as Voice] : INACTIVE_COLOR;
  }
  return voicePartIndex[activeVoice] === partIndex
    ? VOICE_COLORS[activeVoice]
    : INACTIVE_COLOR;
}

function colorActive(
  osmd: OpenSheetMusicDisplay,
  activeVoice: Voice,
  voicePartIndex: Partial<Record<Voice, number>>,
  partCount: number
) {
  const measureList = osmd.GraphicSheet?.MeasureList;
  if (!measureList) return;

  // A closed score puts two singers on each staff, so twice as many parts are
  // detected as there are staves. The upper singer is the staff's
  // lowest-numbered voice.
  const staffCount = measureList[0]?.length ?? 0;
  const twoPerStaff = staffCount > 0 && partCount === 2 * staffCount;
  const upperVoice: number[] = [];
  if (twoPerStaff) {
    for (const row of measureList) {
      row.forEach((measure, staffIndex) => {
        for (const entry of measure?.staffEntries ?? []) {
          for (const gve of entry.graphicalVoiceEntries) {
            const id = gve.parentVoiceEntry.ParentVoice.VoiceId;
            upperVoice[staffIndex] = Math.min(upperVoice[staffIndex] ?? id, id);
          }
        }
      });
    }
  }

  for (const row of measureList) {
    row.forEach((measure, staffIndex) => {
      if (!measure) return;
      for (const entry of measure.staffEntries) {
        for (const gve of entry.graphicalVoiceEntries) {
          const lower =
            gve.parentVoiceEntry.ParentVoice.VoiceId !== upperVoice[staffIndex];
          const partIndex = twoPerStaff
            ? 2 * staffIndex + (lower ? 1 : 0)
            : staffIndex;
          const color = colorFor(partIndex, activeVoice, voicePartIndex);
          for (const note of gve.notes) {
            // Keep the model in sync too: setColor() only paints the already
            // -rendered SVG, so OSMD's autoResize (or any other future full
            // render) would otherwise repaint from the stale model colour.
            if (note.sourceNote) note.sourceNote.NoteheadColor = color;
            note.setColor(color, COLOR_OPTIONS);
          }
        }
      }
    });
  }
}
