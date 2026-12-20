"""Stage 3 - voice-part extraction with music21.

Parses the OMR MusicXML, classifies each part as Soprano/Alto/Tenor/Bass and
writes per-voice MusicXML + MIDI plus a merged full-SATB MIDI.
"""
from __future__ import annotations

import copy
import logging
from dataclasses import dataclass, field
from pathlib import Path

from ..models import DetectedPart, VoicePart

logger = logging.getLogger(__name__)

# Keyword hints used to map a part's printed name onto an SATB voice.
_VOICE_KEYWORDS: dict[VoicePart, tuple[str, ...]] = {
    VoicePart.SOPRANO: ("soprano", "sop", "s.", "descant", "treble 1"),
    VoicePart.ALTO: ("alto", "alt", "a.", "contralto", "mezzo"),
    VoicePart.TENOR: ("tenor", "ten", "t.", "tenore"),
    VoicePart.BASS: ("bass", "bari", "baritone", "b.", "basso"),
}

# Standard choral score layout, top staff to bottom. Used as the fallback when
# parts carry no usable name (Audiveris often exports every part as "Voice").
_VOICE_TOP_TO_BOTTOM = [VoicePart.SOPRANO, VoicePart.ALTO, VoicePart.TENOR, VoicePart.BASS]


# The tempo MIDI plays at when a score sets none.
DEFAULT_BPM = 120.0


@dataclass
class ExtractedParts:
    musicxml_paths: dict[VoicePart, Path] = field(default_factory=dict)
    midi_paths: dict[VoicePart, Path] = field(default_factory=dict)
    detected: list[DetectedPart] = field(default_factory=list)
    # What the player needs to work out which note is sounding at a given
    # time, in quarter notes from the start of the piece: the tempo as
    # (position, quarter notes per minute), where each bar starts, and where
    # the last one ends.
    tempo_map: list[tuple[float, float]] = field(
        default_factory=lambda: [(0.0, DEFAULT_BPM)]
    )
    measure_offsets: list[float] = field(default_factory=list)
    length: float = 0.0


def _apply_choral_timbre(part, program: int) -> None:
    """Force a sung GM patch on ``part`` unless the score already chose one.

    Audiveris exports carry no ``<midi-instrument>``, so music21 writes the
    MIDI with no program change and every part plays back as GM program 0,
    Acoustic Grand Piano. These are vocal practice tracks, so a part with no
    declared instrument gets a choral patch instead. Scores that *do* name an
    instrument (hand-authored MusicXML, sol-fa input) keep their own choice.
    """
    from music21 import instrument

    existing = part.getElementsByClass(instrument.Instrument)
    if any(getattr(i, "midiProgram", None) not in (None, 0) for i in existing):
        return
    for stale in existing:
        part.remove(stale)

    voice = instrument.Instrument()
    voice.midiProgram = program
    voice.instrumentName = "Voice"
    part.insert(0, voice)


def share_tempo(score, parts: list) -> list[tuple[float, float]]:
    """Give every voice the score's tempo marks, and return them as a tempo map.

    A tempo is set once for the whole choir, and MusicXML files it under the
    top part only. Each voice is rendered to its own audio track, so a voice
    without its own copy falls back to MIDI's default 120 bpm and runs away
    from the one that has it.
    """
    from music21 import tempo

    marks: dict[float, tempo.MetronomeMark] = {}
    for mark in score.recurse().getElementsByClass(tempo.MetronomeMark):
        marks.setdefault(float(mark.getOffsetInHierarchy(score)), mark)
    if not marks:
        return [(0.0, DEFAULT_BPM)]
    for part in parts:
        for own in list(part.recurse().getElementsByClass(tempo.MetronomeMark)):
            own.activeSite.remove(own)
        measures = list(part.getElementsByClass("Measure"))
        for offset, mark in sorted(marks.items()):
            home = next(
                (m for m in reversed(measures) if float(m.offset) <= offset), None
            )
            if home is None:
                part.insert(offset, copy.deepcopy(mark))
            else:
                home.insert(offset - float(home.offset), copy.deepcopy(mark))

    tempo_map = [
        (offset, float(mark.getQuarterBPM() or DEFAULT_BPM))
        for offset, mark in sorted(marks.items())
    ]
    if tempo_map[0][0] > 0:
        tempo_map.insert(0, (0.0, DEFAULT_BPM))
    return tempo_map


def _bar_content(measure) -> float:
    return float(max([v.highestTime for v in measure.voices] or [measure.highestTime]))


def align_bars(score) -> None:
    """Start every bar at the same moment in every voice.

    Each voice is laid out from its own notes, so one misread note length
    makes that voice's bar longer or shorter than everyone else's, and from
    there to the end it sings ahead of or behind the choir. A bar is as long
    as the time signature says (or as long as its fullest staff, for a
    pickup); what a voice has beyond that is cut, and a voice that falls
    short waits for the barline.
    """
    from statistics import median

    staves = list(score.parts) if hasattr(score, "parts") else []
    rows = [list(staff.getElementsByClass("Measure")) for staff in staves]
    if len(rows) < 2 or len({len(row) for row in rows}) != 1:
        return
    start = 0.0
    for bars in zip(*rows):
        contents = [_bar_content(bar) for bar in bars]
        nominal = float(bars[0].barDuration.quarterLength) or 4.0
        if 0 < max(contents) < nominal:
            length = max(contents)  # a pickup, or a bar cut short by a line end
        else:
            # Two bars read as one when a barline was missed on every staff.
            length = nominal * max(1, round(median(contents) / nominal))
        for staff, bar, content in zip(staves, bars, contents):
            if content > length + 1e-6:
                for item in list(bar.recurse().notesAndRests):
                    at = float(item.getOffsetInHierarchy(bar))
                    if at >= length - 1e-6:
                        item.activeSite.remove(item)
                    elif at + float(item.quarterLength) > length:
                        item.quarterLength = length - at
            staff.setElementOffset(bar, start)
        start += length


def set_timing(score, parts: list, result: ExtractedParts) -> None:
    """Share the tempo between the voices and note where each bar falls."""
    result.tempo_map = share_tempo(score, parts)
    staves = list(score.parts) if hasattr(score, "parts") else []
    if staves:
        result.measure_offsets = [
            float(m.offset) for m in staves[0].getElementsByClass("Measure")
        ]
    result.length = float(score.highestTime)


def _classify_by_name(name: str) -> VoicePart | None:
    lowered = (name or "").lower()
    for voice, keywords in _VOICE_KEYWORDS.items():
        if any(kw in lowered for kw in keywords):
            return voice
    return None


def _confidence_for(name_match: bool) -> float:
    return 0.9 if name_match else 0.5


def _expand_voices(parts: list) -> list:
    """Flatten closed-score staves into one stream per voice.

    Hymn/piano-style choral scores notate multiple voices on a single staff
    (e.g. Soprano+Alto on the treble staff). music21 cannot write such a
    multi-voice part to MusicXML (it raises ``KeyError`` in ``makeTies``), and
    treating the staff as one voice would also drop half the singers. We split
    each multi-voice staff with ``voicesToParts`` (which separates the voices
    and back-fills rests, so each result writes cleanly) and discard the
    fragmentary phantom voices OMR engines often emit. Single-voice staves are
    returned unchanged.
    """
    expanded: list = []
    for part in parts:
        measures = part.getElementsByClass("Measure")
        if not any(len(m.voices) > 1 for m in measures):
            expanded.append(part)
            continue

        split = part.voicesToParts()
        subparts = list(split.parts) if hasattr(split, "parts") else [split]
        counts = [len(sp.recurse().notes) for sp in subparts]
        peak = max(counts) if counts else 0
        for subpart, count in zip(subparts, counts):
            # Drop empty/fragmentary voices (OMR noise) relative to the staff's
            # strongest voice; keep the genuine simultaneous lines.
            if count == 0 or count < 0.25 * peak:
                continue
            subpart.partName = part.partName
            expanded.append(subpart)
    return expanded


def extract_parts(
    musicxml: str,
    out_dir: Path,
    basename: str = "part",
    choir_midi_program: int = 53,
) -> ExtractedParts:
    """Split ``musicxml`` into per-voice streams and render MIDI for each."""
    from music21 import converter, midi, stream

    out_dir.mkdir(parents=True, exist_ok=True)
    score = converter.parseData(musicxml, format="musicxml")
    align_bars(score)
    parts = _expand_voices(list(score.parts) if hasattr(score, "parts") else [])

    result = ExtractedParts()
    if not parts:
        return result
    set_timing(score, parts, result)

    # First pass: name-based classification.
    assignments: dict[int, VoicePart] = {}
    unassigned: list[int] = []
    for idx, part in enumerate(parts):
        name = part.partName or part.id or ""
        voice = _classify_by_name(str(name))
        if voice is not None and voice not in assignments.values():
            assignments[idx] = voice
        else:
            unassigned.append(idx)

    # Second pass: assign leftovers to the remaining voices following the score's
    # top-to-bottom staff order (the standard SATB layout). This is far more
    # robust than averaging pitches, which misfires on octave-displaced parts
    # such as a tenor line notated an octave up on a treble-8 clef.
    remaining = [v for v in _VOICE_TOP_TO_BOTTOM if v not in assignments.values()]
    for i, part_idx in enumerate(sorted(unassigned)):
        if i < len(remaining):
            assignments[part_idx] = remaining[i]

    full_score = stream.Score()

    for idx, part in enumerate(parts):
        voice = assignments.get(idx)
        printed = str(part.partName or part.id or f"Part {idx + 1}")
        name_match = _classify_by_name(printed) is not None
        result.detected.append(
            DetectedPart(
                id=f"p{idx}",
                label=printed,
                suggested_voice=voice,
                confidence=_confidence_for(name_match),
            )
        )
        if voice is None:
            continue

        full_score.insert(0, part)

        # The voice's own score is kept for reference and nothing later needs
        # it. A part that cannot be written out (an engine can report a note
        # of no length) must not cost the singer their practice tracks.
        xml_path = out_dir / f"{basename}_{voice.value}.musicxml"
        try:
            part.write("musicxml", fp=str(xml_path))
            result.musicxml_paths[voice] = xml_path
        except Exception as exc:  # noqa: BLE001 - music21 raises several kinds here
            logger.warning("Could not write the %s part as a score: %s", voice.value, exc)

        # Applied after the MusicXML write so the notated score keeps the
        # engraver's own part naming; only the MIDI playback timbre changes.
        _apply_choral_timbre(part, choir_midi_program)

        midi_path = out_dir / f"{basename}_{voice.value}.mid"
        mf = midi.translate.streamToMidiFile(part)
        mf.open(str(midi_path), "wb")
        mf.write()
        mf.close()
        result.midi_paths[voice] = midi_path

    # Merged full-choir MIDI.
    if len(full_score.parts) > 0:
        full_midi = out_dir / f"{basename}_full.mid"
        mf = midi.translate.streamToMidiFile(full_score)
        mf.open(str(full_midi), "wb")
        mf.write()
        mf.close()
        result.midi_paths[VoicePart.FULL] = full_midi

    return result
