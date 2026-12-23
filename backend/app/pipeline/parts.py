"""Stage 3 - voice-part extraction with music21.

Parses the OMR MusicXML, works out which line belongs to which singer
(Soprano/Alto/Tenor/Bass) and writes per-voice MusicXML + MIDI plus a merged
full-SATB MIDI. The sol-fa stage reads the same parsed voices, so the score is
parsed once and every output agrees on who sings what.
"""
from __future__ import annotations

import copy
import logging
from dataclasses import dataclass, field
from pathlib import Path

from ..models import SATB, DetectedPart, VoicePart

logger = logging.getLogger(__name__)

# Keyword hints used to map a part's printed name onto an SATB voice.
_VOICE_KEYWORDS: dict[VoicePart, tuple[str, ...]] = {
    VoicePart.SOPRANO: ("soprano", "sop", "s.", "descant", "treble 1"),
    VoicePart.ALTO: ("alto", "alt", "a.", "contralto", "mezzo"),
    VoicePart.TENOR: ("tenor", "ten", "t.", "tenore"),
    VoicePart.BASS: ("bass", "bari", "baritone", "b.", "basso"),
}

# The tempo MIDI plays at when a score sets none.
DEFAULT_BPM = 120.0


@dataclass
class Voices:
    """A score split into the lines its singers follow."""

    score: object  # the parsed music21 score, its bars lined up
    parts: list = field(default_factory=list)  # every line found, top to bottom
    assigned: dict[int, VoicePart] = field(default_factory=dict)  # index in ``parts`` -> voice

    @property
    def sung(self) -> list[tuple[VoicePart, object]]:
        """The lines that have a singer, in score order."""
        return [
            (self.assigned[idx], part)
            for idx, part in enumerate(self.parts) if idx in self.assigned
        ]

    @property
    def detected(self) -> list[DetectedPart]:
        """Every line as the correction screen lists it."""
        found = []
        for idx, part in enumerate(self.parts):
            label = str(part.partName or part.id or f"Part {idx + 1}")
            found.append(DetectedPart(
                id=_part_id(idx),
                label=label,
                suggested_voice=self.assigned.get(idx),
                # A printed name is better evidence than a place in the score.
                confidence=0.9 if _classify_by_name(label) is not None else 0.5,
            ))
        return found


@dataclass
class ExtractedParts:
    musicxml_paths: dict[VoicePart, Path] = field(default_factory=dict)
    midi_paths: dict[VoicePart, Path] = field(default_factory=dict)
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

    staves = list(score.parts)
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


def _set_timing(voices: Voices, result: ExtractedParts) -> None:
    """Share the tempo between the voices and note where each bar falls."""
    score = voices.score
    result.tempo_map = share_tempo(score, voices.parts)
    staves = list(score.parts)
    if staves:
        result.measure_offsets = [
            float(m.offset) for m in staves[0].getElementsByClass("Measure")
        ]
    result.length = float(score.highestTime)


def _part_id(idx: int) -> str:
    return f"p{idx}"


def _classify_by_name(name: str) -> VoicePart | None:
    lowered = (name or "").lower()
    for voice, keywords in _VOICE_KEYWORDS.items():
        if any(kw in lowered for kw in keywords):
            return voice
    return None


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


def _assign_by_layout(parts: list) -> dict[int, VoicePart]:
    """Work out who sings each line: by its printed name, then by its place."""
    assigned: dict[int, VoicePart] = {}
    unnamed: list[int] = []
    for idx, part in enumerate(parts):
        voice = _classify_by_name(str(part.partName or part.id or ""))
        if voice is not None and voice not in assigned.values():
            assigned[idx] = voice
        else:
            unnamed.append(idx)

    # The leftovers take the remaining voices in the score's top-to-bottom
    # staff order (the standard SATB layout; Audiveris often exports every
    # part as "Voice"). This is far more robust than averaging pitches, which
    # misfires on octave-displaced parts such as a tenor line notated an
    # octave up on a treble-8 clef.
    remaining = [v for v in SATB if v not in assigned.values()]
    assigned.update(zip(unnamed, remaining))
    return assigned


def _assign_as_told(parts: list, overrides: dict[str, VoicePart]) -> dict[int, VoicePart]:
    """The voices a user confirmed, keyed by the ids ``Voices.detected`` gave.

    A line the user left out is not sung, and a voice named twice goes to the
    first line that claimed it.
    """
    assigned: dict[int, VoicePart] = {}
    for idx in range(len(parts)):
        voice = overrides.get(_part_id(idx))
        if voice in SATB and voice not in assigned.values():
            assigned[idx] = voice
    return assigned


def read_voices(
    musicxml: str, overrides: dict[str, VoicePart] | None = None
) -> Voices:
    """Parse ``musicxml`` and split it into the lines its singers follow.

    ``overrides`` replaces the app's own guess at who sings what with the
    user's, as ``{detected part id: voice}``.
    """
    from music21 import converter, stream

    score = converter.parseData(musicxml, format="musicxml")
    if not isinstance(score, stream.Score):
        return Voices(score=stream.Score())
    align_bars(score)
    parts = _expand_voices(list(score.parts))
    assigned = _assign_as_told(parts, overrides) if overrides else _assign_by_layout(parts)
    return Voices(score=score, parts=parts, assigned=assigned)


def voice_notes(voices: Voices) -> dict[str, list[list[float]]]:
    """Every note each singer sings, as ``[start, length, pitch]``.

    Start and length are in quarter notes from the beginning of the piece,
    the same measure the timeline uses; pitch is a MIDI note number. A note
    tied over a beat or a barline is one note, as it is one sound.
    """
    out: dict[str, list[list[float]]] = {}
    for voice, part in voices.sung:
        notes: list[list[float]] = []
        held: dict[int, int] = {}  # pitch -> the note in ``notes`` still tied on
        for el in part.flatten().notes:
            start = float(el.offset)
            length = float(el.quarterLength)
            if length <= 0:
                continue  # grace notes take no time of their own
            for single in (el.notes if el.isChord else [el]):
                pitch = single.pitch.midi
                tie = single.tie.type if single.tie is not None else None
                index = held.pop(pitch, None)
                carried = (
                    index is not None
                    and tie in ("stop", "continue")
                    and abs(notes[index][0] + notes[index][1] - start) < 1e-3
                )
                if carried:
                    notes[index][1] = round(notes[index][1] + length, 4)
                else:
                    index = len(notes)
                    notes.append([round(start, 4), round(length, 4), pitch])
                if tie in ("start", "continue"):
                    held[pitch] = index
        out[voice.value] = notes
    return out


def _write_midi(music, path: Path) -> Path:
    from music21 import midi

    mf = midi.translate.streamToMidiFile(music)
    mf.open(str(path), "wb")
    mf.write()
    mf.close()
    return path


def extract_parts(
    voices: Voices, out_dir: Path, choir_midi_program: int = 53
) -> ExtractedParts:
    """Write each voice's MusicXML and MIDI, and the full choir's MIDI."""
    from music21 import stream

    out_dir.mkdir(parents=True, exist_ok=True)
    result = ExtractedParts()
    if not voices.parts:
        return result
    _set_timing(voices, result)

    full_score = stream.Score()
    for voice, part in voices.sung:
        full_score.insert(0, part)

        # The voice's own score is kept for reference and nothing later needs
        # it. A part that cannot be written out (an engine can report a note
        # of no length) must not cost the singer their practice tracks.
        xml_path = out_dir / f"part_{voice.value}.musicxml"
        try:
            part.write("musicxml", fp=str(xml_path))
            result.musicxml_paths[voice] = xml_path
        except Exception as exc:  # noqa: BLE001 - music21 raises several kinds here
            logger.warning("Could not write the %s part as a score: %s", voice.value, exc)

        # Applied after the MusicXML write so the notated score keeps the
        # engraver's own part naming; only the MIDI playback timbre changes.
        _apply_choral_timbre(part, choir_midi_program)
        result.midi_paths[voice] = _write_midi(part, out_dir / f"part_{voice.value}.mid")

    if len(full_score.parts) > 0:
        result.midi_paths[VoicePart.FULL] = _write_midi(full_score, out_dir / "part_full.mid")
    return result
