import { useCallback, useEffect, useRef } from "react";
import { OpenSheetMusicDisplay } from "opensheetmusicdisplay";
import { secondsAt } from "../lib/timeline";
import { VOICE_COLORS } from "../types";
import type { Timeline, Voice } from "../types";

const INACTIVE_COLOR = "#1e293b";
// applyToStem/Beams/LedgerLines so a switch recolors a whole note, not just its head.
const COLOR_OPTIONS = { applyToStem: true, applyToBeams: true, applyToLedgerLines: true };

// The marker reaches a note a moment before it sounds: a marker that is
// early reads as "this note next", one that is late just looks wrong.
const MARKER_LEAD = 0.04;
// Room kept above and below the staves under the marker.
const MARKER_PAD = 8;
// A line of music counts as in view when it is this far inside the window.
const SCROLL_MARGIN = 16;
// When the page scrolls to a line, the room left above it for whatever sits
// over the staff: high notes, slurs, bar numbers.
const ROOM_ABOVE = 64;

/**
 * How large to draw the notation in a space ``width`` pixels wide. At full
 * size a phone fits less than a bar on a line, so the music is drawn smaller
 * there: small enough for a few bars to a line, large enough to read.
 */
function zoomFor(width: number): number {
  return Math.max(0.55, Math.min(1, width / 760));
}

// One place the marker can stand: a moment in the audio and a spot on the page.
interface Step {
  time: number;
  left: number;
  top: number;
  width: number;
  height: number;
}

/**
 * Renders the extracted MusicXML with OpenSheetMusicDisplay, colours the
 * notes of the active voice part, and runs a line of light through the notes
 * as they are played, in the colour of the part being practised.
 * ``voicePartIndex`` maps a voice onto its index among the ``partCount``
 * detected parts: one per staff in an open score, two per staff (upper voice
 * first) in a hymnal-style closed score.
 */
export function ScoreView({
  musicXml,
  activeVoice,
  voicePartIndex,
  partCount,
  timeline,
  time,
  isPlaying,
  now,
  bottomInset,
}: {
  musicXml: string;
  activeVoice: Voice;
  voicePartIndex: Partial<Record<Voice, number>>;
  partCount: number;
  timeline: Timeline | null;
  /** Where playback stands, in seconds; moves the marker while paused. */
  time: number;
  isPlaying: boolean;
  /** The same, read at the moment of asking; moves the marker while playing. */
  now: () => number;
  /** How much of the bottom of the window something else is covering. */
  bottomInset: () => number;
}) {
  const scrollerRef = useRef<HTMLDivElement>(null);
  const wrapperRef = useRef<HTMLDivElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const markerRef = useRef<HTMLDivElement>(null);
  const osmdRef = useRef<OpenSheetMusicDisplay | null>(null);
  const loadedRef = useRef(false);
  const stepsRef = useRef<Step[]>([]);
  const atRef = useRef(-1);

  // The props the marker reads, kept where callbacks that outlive a render
  // can find the latest ones.
  const latest = { activeVoice, voicePartIndex, partCount, timeline, isPlaying, now, bottomInset };
  const live = useRef(latest);
  live.current = latest;

  /**
   * Stand the marker on the note sounding at ``seconds``.
   *
   * ``reveal`` says when the page may scroll to show the marker's line of
   * music: on reaching a new "line" (while playing, so a singer who scrolls
   * away is not dragged back at every note), whenever the marker has "moved"
   * (a jump made while paused), "now" regardless, or "never".
   */
  const placeMarker = useCallback(
    (seconds: number, reveal: "line" | "moved" | "now" | "never") => {
      const marker = markerRef.current;
      const steps = stepsRef.current;
      if (!marker) return;
      if (steps.length === 0) {
        marker.style.display = "none";
        atRef.current = -1;
        return;
      }

      // The last step that has started.
      let low = 0;
      let high = steps.length - 1;
      while (low < high) {
        const mid = (low + high + 1) >> 1;
        if (steps[mid].time <= seconds + MARKER_LEAD) low = mid;
        else high = mid - 1;
      }
      const step = steps[low];
      const before = steps[atRef.current];
      const moved = low !== atRef.current;
      const newLine = !before || before.top !== step.top;
      atRef.current = low;

      // The line leaves a note as it sounds and reaches the next as that one
      // sounds, gliding between them; at the end of a line of music it runs
      // out to the note's edge and starts again on the line below.
      const next = steps[low + 1];
      const from = step.left + step.width / 2;
      let x = from;
      if (next && next.time > step.time) {
        const through = Math.max(
          0,
          Math.min(1, (seconds + MARKER_LEAD - step.time) / (next.time - step.time))
        );
        const to = next.top === step.top ? next.left + next.width / 2 : step.left + step.width;
        x = from + (to - from) * through;
      }
      marker.style.display = "block";
      marker.style.height = `${step.height + 2 * MARKER_PAD}px`;
      marker.style.transform = `translate(${x}px, ${step.top - MARKER_PAD}px)`;

      const show =
        reveal === "now" ||
        (reveal === "moved" && moved) ||
        (reveal === "line" && moved && newLine);
      if (!show || !wrapperRef.current) return;
      // Bring the line being sung into the part of the window that can be seen.
      const top = wrapperRef.current.getBoundingClientRect().top + step.top - MARKER_PAD;
      const bottom = top + step.height + 2 * MARKER_PAD;
      const floor = window.innerHeight - live.current.bottomInset() - SCROLL_MARGIN;
      if (top < SCROLL_MARGIN || bottom > floor) {
        window.scrollBy({ top: top - ROOM_ABOVE, behavior: "smooth" });
      }
    },
    []
  );

  /** Draw the score, colour it and work out where the marker can stand. */
  const draw = useCallback(() => {
    const osmd = osmdRef.current;
    if (!osmd || !loadedRef.current) return;
    const { activeVoice: voice, voicePartIndex: index, partCount: count } = live.current;
    if (scrollerRef.current) osmd.zoom = zoomFor(scrollerRef.current.clientWidth);
    osmd.render();
    colorActive(osmd, voice, index, count);
    stepsRef.current = wrapperRef.current
      ? findSteps(osmd, wrapperRef.current, live.current.timeline)
      : [];
    atRef.current = -1;
    placeMarker(live.current.now(), "never");
  }, [placeMarker]);

  // Load the score once.
  useEffect(() => {
    if (!containerRef.current) return;
    const osmd = new OpenSheetMusicDisplay(containerRef.current, {
      // Redrawn from here instead (see below), so the marker's places can be
      // worked out again each time.
      autoResize: false,
      // The library's own cursor is only walked through the score to measure
      // it; it must not scroll the page as it goes.
      followCursor: false,
      drawingParameters: "default",
      drawPartNames: true,
    });
    osmdRef.current = osmd;
    loadedRef.current = false;
    let cancelled = false;

    osmd
      .load(musicXml)
      .then(() => {
        if (cancelled) return;
        loadedRef.current = true;
        draw();
      })
      .catch(() => {
        /* invalid MusicXML - leave container empty */
      });

    return () => {
      cancelled = true;
      osmdRef.current = null;
      loadedRef.current = false;
      stepsRef.current = [];
      if (containerRef.current) containerRef.current.innerHTML = "";
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [musicXml]);

  // Draw again when the space for the score changes width: the music is laid
  // out to fit it. A phone hiding its address bar changes only the height.
  useEffect(() => {
    const scroller = scrollerRef.current;
    if (!scroller) return;
    let width = scroller.clientWidth;
    let timer: number | undefined;
    const observer = new ResizeObserver(() => {
      if (Math.abs(scroller.clientWidth - width) < 2) return;
      width = scroller.clientWidth;
      window.clearTimeout(timer);
      timer = window.setTimeout(draw, 200);
    });
    observer.observe(scroller);
    return () => {
      observer.disconnect();
      window.clearTimeout(timer);
    };
  }, [draw]);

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

  // The timeline can arrive after the score is drawn; measure again with it.
  useEffect(() => {
    const osmd = osmdRef.current;
    if (!osmd || !loadedRef.current || !wrapperRef.current) return;
    stepsRef.current = findSteps(osmd, wrapperRef.current, timeline);
    atRef.current = -1;
    placeMarker(live.current.now(), "never");
  }, [timeline, placeMarker]);

  // Follow the music on every frame while it plays, starting from wherever
  // the singer had scrolled to.
  useEffect(() => {
    if (!isPlaying) return;
    placeMarker(live.current.now(), "now");
    let frame = requestAnimationFrame(function tick() {
      placeMarker(live.current.now(), "line");
      frame = requestAnimationFrame(tick);
    });
    return () => cancelAnimationFrame(frame);
  }, [isPlaying, placeMarker]);

  // While paused the marker only moves when the singer jumps somewhere.
  useEffect(() => {
    if (!live.current.isPlaying) placeMarker(time, "moved");
  }, [time, placeMarker]);

  return (
    <div ref={scrollerRef} className="w-full overflow-x-auto">
      <div ref={wrapperRef} className="relative">
        <div ref={containerRef} />
        <div
          ref={markerRef}
          aria-hidden="true"
          className="playhead hidden"
          style={{ "--playhead": VOICE_COLORS[activeVoice] } as React.CSSProperties}
        />
      </div>
    </div>
  );
}

/**
 * Every place the marker can stand, in the order the music reaches them.
 *
 * The library's cursor already knows where each note sits on the page, so it
 * is walked through the score, unseen, and its position noted at every stop.
 * When each stop is reached comes from the server's ``timeline``, which was
 * worked out from the same notes the audio was made from.
 */
function findSteps(
  osmd: OpenSheetMusicDisplay,
  wrapper: HTMLElement,
  timeline: Timeline | null
): Step[] {
  const cursor = osmd.cursor;
  const bars = osmd.Sheet?.SourceMeasures?.length ?? 0;
  if (!cursor || bars === 0) return [];
  // Bar starts from the server are used only when they describe this score.
  const barStarts = timeline && timeline.measures.length === bars ? timeline.measures : null;

  const image = cursor.cursorElement;
  image.style.visibility = "hidden";
  cursor.show();
  cursor.reset();

  // The cursor is placed within the page the library drew, which need not
  // start at the wrapper's corner.
  const page = (image.offsetParent as HTMLElement | null)?.getBoundingClientRect();
  const frame = wrapper.getBoundingClientRect();
  const dx = page ? page.left - frame.left : 0;
  const dy = page ? page.top - frame.top : 0;

  const steps: Step[] = [];
  // A score has far fewer stops than this; the limit only guards the loop.
  for (let guard = 0; guard < 50000 && !cursor.iterator.EndReached; guard++) {
    const at = cursor.iterator;
    const position = barStarts
      ? barStarts[at.CurrentMeasureIndex] + at.CurrentRelativeInMeasureTimestamp.RealValue * 4
      : at.CurrentSourceTimestamp.RealValue * 4;
    const seconds = secondsAt(position, timeline);
    // Read as the library wrote them: asking the image for its size instead
    // would make the browser lay the page out again at every stop.
    const left = parseFloat(image.style.left);
    const top = parseFloat(image.style.top);
    const width = Number(image.getAttribute("width"));
    const height = Number(image.getAttribute("height"));
    // A repeat sends the cursor back over bars the audio plays once: keep
    // only stops that move forward in time.
    const last = steps[steps.length - 1];
    if (
      [left, top, width, height].every(Number.isFinite) &&
      (!last || seconds > last.time)
    ) {
      steps.push({ time: seconds, left: left + dx, top: top + dy, width, height });
    }
    cursor.next();
  }

  cursor.hide();
  return steps;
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
            // -rendered SVG, so a later full render (the page changing width)
            // would otherwise repaint from the stale model colour.
            if (note.sourceNote) note.sourceNote.NoteheadColor = color;
            note.setColor(color, COLOR_OPTIONS);
          }
        }
      }
    });
  }
}
