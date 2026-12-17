"""Closed-score clean-up: rebuild the two sung lines of each staff.

Hymnals print four voices on two staves: soprano and alto share the treble
staff, tenor and bass the bass staff. Where the two singers move differently
the upper one is stemmed up and the lower one down; where they move together
many books hang both notes on a single stem.

OMR engines read the notes on such a page far better than they group them.
Audiveris regularly files a note under the wrong voice, glues both singers'
notes into one chord, parks a stray note in a third voice, or misses an
augmentation dot so that everything after it in that voice arrives a beat
early. Taken at face value, its voices give each singer a line with wrong,
missing and doubled notes.

So for a two-staff score the engine's grouping is discarded and each staff is
rebuilt as exactly two voices from the things it does get right:

* where a notehead sits horizontally - heads that sound together are engraved
  in one vertical line across both staves, which fixes *when* a note sounds
  even where its voice's rhythm was misread;
* its stem direction and pitch, which say *who* sings it.

Scores laid out any other way are returned untouched.
"""
from __future__ import annotations

import copy
import logging
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from fractions import Fraction
from math import lcm

logger = logging.getLogger(__name__)

# Heads that sound together are reported within a tenth or two of each other,
# or one notehead (~13 tenths) apart where two voices a second apart are nudged
# aside. The closest consecutive notes sit 20+ tenths apart.
_SLOT_TOLERANCE = 16.0

_STEP_SEMITONES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_NOTE_VALUES = [
    (Fraction(8), "breve"), (Fraction(4), "whole"), (Fraction(2), "half"),
    (Fraction(1), "quarter"), (Fraction(1, 2), "eighth"), (Fraction(1, 4), "16th"),
    (Fraction(1, 8), "32nd"), (Fraction(1, 16), "64th"),
]
_DOT_FACTORS = [Fraction(1), Fraction(3, 2), Fraction(7, 4)]
# The order MusicXML requires for the children of <note>.
_NOTE_CHILDREN = [
    "grace", "cue", "chord", "pitch", "unpitched", "rest", "duration", "tie",
    "instrument", "footnote", "level", "voice", "type", "dot", "accidental",
    "time-modification", "stem", "notehead", "notehead-text", "staff", "beam",
    "notations", "lyric", "play", "listen",
]

UPPER, LOWER = "upper", "lower"


@dataclass
class _Head:
    """One notehead or rest, as the engine reported it."""

    element: ET.Element
    bar: int
    part: int
    staff: int
    voice: str
    chord: int            # heads the engine put on one stem share this
    onset: Fraction       # quarter notes from the start of the bar
    length: Fraction
    midi: int | None      # None for a rest
    stem: str | None      # "up" or "down"; None for whole notes and stemless input
    x: float | None       # horizontal position within the bar, in tenths
    plain: bool           # undotted and not in a tuplet: may have lost its dot
    tie_start: bool
    tie_stop: bool
    astray: bool = False  # sits visibly off the column of notes it sounds with


def _midi(note: ET.Element) -> int | None:
    pitch = note.find("pitch")
    if pitch is None:
        return None
    step = (pitch.findtext("step") or "C").strip().upper()
    alter = round(float(pitch.findtext("alter") or 0))
    octave = int(pitch.findtext("octave") or 4)
    return 12 * (octave + 1) + _STEP_SEMITONES.get(step, 0) + alter


def _staff_count(part: ET.Element) -> int:
    counts = [int(s.text) for s in part.iter("staves") if (s.text or "").strip().isdigit()]
    return max(counts, default=1)


def _time_signature(measure: ET.Element) -> Fraction | None:
    """Length of a full bar in quarter notes, if this measure states a simple one."""
    for time in measure.iter("time"):
        beats = (time.findtext("beats") or "").strip()
        unit = (time.findtext("beat-type") or "").strip()
        if beats.isdigit() and unit.isdigit() and int(unit) > 0:
            return Fraction(int(beats) * 4, int(unit))
    return None


def _read_measure(
    measure: ET.Element, bar: int, part: int, divisions: int, chord: int
) -> tuple[list[_Head], int, int]:
    """Lay one part's measure out in time. Grace and cue notes are left out."""
    heads: list[_Head] = []
    cursor = onset = Fraction(0)
    for el in measure:
        if el.tag == "attributes":
            text = (el.findtext("divisions") or "").strip()
            if text:
                divisions = max(1, int(float(text)))
        elif el.tag in ("backup", "forward"):
            step = Fraction((el.findtext("duration") or "0").strip()) / divisions
            cursor += step if el.tag == "forward" else -step
        elif el.tag == "note" and el.find("grace") is None and el.find("cue") is None:
            length = Fraction((el.findtext("duration") or "0").strip()) / divisions
            if el.find("chord") is None:
                onset = cursor
                cursor += length
                chord += 1
            stem = (el.findtext("stem") or "").strip()
            x = el.get("default-x")
            ties = {t.get("type") for t in el.findall("tie")}
            heads.append(_Head(
                element=el,
                bar=bar,
                part=part,
                staff=int((el.findtext("staff") or "1").strip()),
                voice=(el.findtext("voice") or "1").strip(),
                chord=chord,
                onset=onset,
                length=length,
                midi=_midi(el),
                stem=stem if stem in ("up", "down") else None,
                x=float(x) if x is not None else None,
                plain=el.find("dot") is None and el.find("time-modification") is None,
                tie_start="start" in ties,
                tie_stop="stop" in ties,
            ))
    return heads, divisions, chord


def _measure_length(heads: list[_Head], nominal: Fraction | None) -> Fraction:
    """How long this bar really is, in quarter notes."""
    ends: dict[tuple[int, str], Fraction] = {}
    for h in heads:
        key = (h.part, h.voice)
        ends[key] = max(ends.get(key, Fraction(0)), h.onset + h.length)
    if not any(ends.values()):
        return nominal or Fraction(4)
    if nominal in ends.values():
        return nominal
    # No voice ends on the barline the time signature predicts: a pickup, a
    # final bar, a bar split by a double barline, or a misread (or unprinted)
    # time signature. Go by where most voices end, so that one misread note
    # can't stretch or squeeze the bar for everyone.
    counts = Counter(ends.values())
    return max(counts, key=lambda end: (counts[end], end))


def _complete_voices(heads: list[_Head], length: Fraction) -> set[tuple[int, str]]:
    """Voices whose notes and rests fill the bar exactly: their rhythm is trusted."""
    spans: dict[tuple[int, str], dict[int, tuple[Fraction, Fraction]]] = defaultdict(dict)
    for h in heads:
        spans[(h.part, h.voice)][h.chord] = (h.onset, h.length)
    complete = set()
    for voice, chords in spans.items():
        cursor = Fraction(0)
        for onset, duration in sorted(chords.values()):
            if onset != cursor:
                break
            cursor += duration
        else:
            if cursor == length:
                complete.add(voice)
    return complete


def _align_to_slots(heads: list[_Head], length: Fraction) -> int:
    """Move each note to the moment its horizontal position says it sounds.

    Notes in one vertical line sound together, whatever staff or voice they
    are in. Each such column is given the onset most of its notes agree on,
    with voices that fill the bar exactly counting double, and stragglers are
    pulled onto it. Returns how many notes moved; the bar is left alone if the
    positions give no clear answer.
    """
    stems: dict[int, list[_Head]] = defaultdict(list)
    for h in heads:
        if h.midi is not None:
            if h.x is None:
                return 0
            stems[h.chord].append(h)
    if not stems:
        return 0

    complete = _complete_voices(heads, length)
    columns: list[list[list[_Head]]] = []
    left = None
    for group in sorted(stems.values(), key=lambda g: min(h.x for h in g)):
        x = min(h.x for h in group)
        if left is None or x - left > _SLOT_TOLERANCE:
            columns.append([])
            left = x
        columns[-1].append(group)

    for column in columns:
        xs = sorted(h.x for group in column for h in group)
        middle = xs[len(xs) // 2]
        for group in column:
            for h in group:
                h.astray = abs(h.x - middle) > _SLOT_TOLERANCE / 4

    times: list[Fraction] = []
    for column in columns:
        votes: Counter[Fraction] = Counter()
        claimed: dict[tuple[int, str], Fraction] = {}
        for group in column:
            voice = (group[0].part, group[0].voice)
            if claimed.setdefault(voice, group[0].onset) != group[0].onset:
                return 0  # two notes of one voice in one column: too tight to call
            votes[group[0].onset] += 2 if voice in complete else 1
        ranked = votes.most_common()
        if len(ranked) > 1 and ranked[0][1] == ranked[1][1]:
            return 0
        times.append(ranked[0][0])
    if any(b <= a for a, b in zip(times, times[1:])) or times[-1] >= length:
        return 0

    moved = 0
    for column, time in zip(columns, times):
        for group in column:
            for h in group:
                moved += h.onset != time
                h.onset = time
    return moved


def _staff_style(heads: list[_Head]) -> str | None:
    """How a staff carries two voices: by "stems", by "chords", or not at all."""
    moments: dict[tuple[int, Fraction], list[_Head]] = defaultdict(list)
    for h in heads:
        if h.midi is not None:
            moments[(h.bar, h.onset)].append(h)
    if len(moments) < 4:
        return None
    opposed = sum(1 for m in moments.values() if {"up", "down"} <= {h.stem for h in m})
    stacked = sum(1 for m in moments.values() if len({h.midi for h in m}) > 1)
    if 3 * opposed >= len(moments):
        return "stems"
    if 2 * stacked >= len(moments):
        return "chords"
    return None


def _voice_rank(voice: str) -> tuple[int, str]:
    return (int(voice), "") if voice.isdigit() else (10**6, voice)


def _choose(
    group: list[_Head], others: list[_Head], previous: int | None, want_high: bool
) -> _Head:
    """The one note a singer has at this moment, out of the heads on their stem."""
    by_pitch = {h.midi: h for h in group}
    if len(by_pitch) > 1:
        # A head the engine hung on both stems belongs to the other singer.
        theirs = {h.midi for h in others}
        by_pitch = {m: h for m, h in by_pitch.items() if m not in theirs} or by_pitch
    # Still more than one: a dot, tie or smudge was read as a notehead. The real
    # head lines up with the other voices' notes, and sung lines move in small
    # steps, so prefer the head in the column, then the one nearest the
    # singer's last note, then the outer one.
    return min(
        by_pitch.values(),
        key=lambda h: (
            h.astray,
            abs(h.midi - previous) if previous is not None else 0,
            -h.midi if want_high else h.midi,
        ),
    )


def _split(
    heads: list[_Head], style: str, last: dict[str, int | None]
) -> dict[str, list[_Head]]:
    """Share one bar of one staff between its upper and lower singer."""
    moments: dict[Fraction, list[_Head]] = defaultdict(list)
    for h in heads:
        if h.midi is not None:
            moments[h.onset].append(h)
    rests = [(h.onset, h.onset + h.length) for h in heads if h.midi is None]
    first_voice = min((h.voice for h in heads if h.midi is not None), key=_voice_rank, default="1")
    lines: dict[str, list[_Head]] = {UPPER: [], LOWER: []}
    free_at = {UPPER: Fraction(0), LOWER: Fraction(0)}

    def give(line: str, head: _Head) -> None:
        lines[line].append(head)
        free_at[line] = head.onset + head.length
        last[line] = head.midi

    # A bar with one note at a time but stems pointing both ways is a single
    # line stemmed by pitch (both singers in unison), not two voices taking
    # turns: keep it whole rather than cutting it up by stem direction.
    stems = Counter(h.stem for here in moments.values() for h in here if h.stem)
    if style == "stems" and len(stems) == 2 and all(
        len({h.midi for h in here}) == 1 and len({h.stem for h in here if h.stem}) < 2
        for here in moments.values()
    ):
        line = UPPER if stems["up"] >= stems["down"] else LOWER
        for onset in sorted(moments):
            give(line, moments[onset][0])
        return lines

    for onset in sorted(moments):
        here = moments[onset]
        up = [h for h in here if h.stem == "up"]
        down = [h for h in here if h.stem == "down"]
        bare = [h for h in here if h.stem is None]
        if bare and (up or down):
            # A whole note beside a stemmed one is the other singer's.
            if not down:
                down = bare
            elif not up:
                up = bare
            else:
                for h in bare:
                    (up if h.midi >= min(u.midi for u in up) else down).append(h)

        if up and down:
            give(UPPER, _choose(up, down, last[UPPER], want_high=True))
            give(LOWER, _choose(down, up, last[LOWER], want_high=False))
            continue

        group = up or down or bare
        idle = [line for line in (UPPER, LOWER) if free_at[line] <= onset]
        stemmed = bool(up or down)
        if len({h.midi for h in group}) > 1 and (style == "chords" or not stemmed or len(idle) == 2):
            # Both singers on one stem.
            give(UPPER, max(group, key=lambda h: h.midi))
            give(LOWER, min(group, key=lambda h: h.midi))
        elif style == "stems" and stemmed:
            line = UPPER if up else LOWER
            give(line, _choose(group, [], last[line], want_high=line == UPPER))
        else:
            head = group[0]
            voices = {h.voice for h in group}
            resting = any(start <= onset < end for start, end in rests)
            shared = style == "chords" and not resting or len(voices) > 1
            if len(idle) == 2 and shared:
                # One head sung by both.
                twin = copy.deepcopy(head.element)
                for lyric in twin.findall("lyric"):
                    twin.remove(lyric)
                give(UPPER, head)
                give(LOWER, replace(head, element=twin))
            elif len(idle) == 1:
                give(idle[0], head)
            elif head.stem:
                give(UPPER if head.stem == "up" else LOWER, head)
            else:
                give(UPPER if head.voice == first_voice else LOWER, head)
    return lines


def _fit(
    line: list[_Head], length: Fraction, rests: list[tuple[Fraction, Fraction]]
) -> tuple[list[tuple[Fraction, Fraction, _Head]], int]:
    """Give each note of a line its sounding length; returns the line and dots restored."""
    fitted: list[tuple[Fraction, Fraction, _Head]] = []
    restored = 0
    for i, head in enumerate(line):
        if head.onset >= length:
            break
        until = min(line[i + 1].onset if i + 1 < len(line) else length, length)
        duration = min(head.length, until - head.onset)
        end = head.onset + duration
        gap = until - end
        # A silence exactly half as long as the note before it, with no rest
        # printed there, is an augmentation dot the engine missed.
        if (
            gap > 0
            and 2 * gap == duration
            and head.plain
            and not any(start < until and stop > end for start, stop in rests)
        ):
            duration += gap
            restored += 1
        if duration > 0:
            fitted.append((head.onset, duration, head))
    return fitted, restored


def _spell(length: Fraction) -> tuple[str, int] | None:
    """Note type and dot count for a length, where one notehead can show it."""
    for value, name in _NOTE_VALUES:
        for dots, factor in enumerate(_DOT_FACTORS):
            if value * factor == length:
                return name, dots
    return None


def _order_children(note: ET.Element) -> None:
    rank = {tag: i for i, tag in enumerate(_NOTE_CHILDREN)}
    note[:] = sorted(note, key=lambda child: rank.get(child.tag, len(rank)))


def _restyle(
    head: _Head,
    length: Fraction,
    voice: int,
    staff: int | None,
    line: str,
    divisions: int,
    ties: tuple[bool, bool],
) -> ET.Element:
    """Rewrite a kept <note> for its new voice, length and stem."""
    note = head.element
    for tag in ("chord", "duration", "voice", "staff", "stem", "beam", "tie"):
        for child in note.findall(tag):
            note.remove(child)
    for notations in note.findall("notations"):
        for tied in notations.findall("tied"):
            notations.remove(tied)
        if len(notations) == 0:
            note.remove(notations)

    spelled = _spell(length)
    if spelled and note.find("time-modification") is None:
        for tag in ("type", "dot"):
            for child in note.findall(tag):
                note.remove(child)
        ET.SubElement(note, "type").text = spelled[0]
        for _ in range(spelled[1]):
            ET.SubElement(note, "dot")
    ET.SubElement(note, "duration").text = str(int(length * divisions))
    ET.SubElement(note, "voice").text = str(voice)
    if note.findtext("type") not in ("whole", "breve"):
        ET.SubElement(note, "stem").text = "up" if line == UPPER else "down"
    if staff is not None:
        ET.SubElement(note, "staff").text = str(staff)
    starts, stops = ties
    if starts or stops:
        notations = note.find("notations")
        if notations is None:
            notations = ET.SubElement(note, "notations")
        for kind, wanted in (("stop", stops), ("start", starts)):
            if wanted:
                ET.SubElement(note, "tie", {"type": kind})
                ET.SubElement(notations, "tied", {"type": kind})
    _order_children(note)
    return note


def _rest_piece(
    remaining: Fraction, divisions: int
) -> tuple[Fraction, tuple[str, int] | None, bool]:
    """The next rest to write into a gap: its length, its spelling, and whether
    it is a triplet.

    A length is only usable if the score can count it, that is, if it comes to
    a whole number of the score's divisions. A gap left by notes the engine
    read as a tuplet is often a third of a beat, which no plain rest fills:
    cutting it into plain rests anyway used to end in rests of no length at
    all, and a score holding one of those cannot be written out again.
    """
    def countable(length: Fraction) -> bool:
        return (length * divisions).denominator == 1

    spelled = _spell(remaining)
    if spelled and countable(remaining):
        return remaining, spelled, False
    for value, name in _NOTE_VALUES:
        if value <= remaining and countable(value):
            return value, (name, 0), False
    for value, name in _NOTE_VALUES:
        third = value * Fraction(2, 3)
        if third <= remaining and countable(third):
            return third, (name, 0), True
    # Nothing a rest can show: one unnamed rest of exactly the missing length.
    return remaining, None, False


def _rests(length: Fraction, voice: int, staff: int | None, divisions: int) -> list[ET.Element]:
    """Rests filling ``length``, largest values first."""
    out: list[ET.Element] = []
    remaining = length
    while remaining > 0:
        piece, spelled, triplet = _rest_piece(remaining, divisions)
        units = int(piece * divisions)
        if units == 0:
            # A sliver too short for the score to count: leave it unfilled.
            break
        note = ET.Element("note")
        ET.SubElement(note, "rest")
        ET.SubElement(note, "duration").text = str(units)
        ET.SubElement(note, "voice").text = str(voice)
        if spelled:
            ET.SubElement(note, "type").text = spelled[0]
            for _ in range(spelled[1]):
                ET.SubElement(note, "dot")
        if triplet:
            ratio = ET.SubElement(note, "time-modification")
            ET.SubElement(ratio, "actual-notes").text = "3"
            ET.SubElement(ratio, "normal-notes").text = "2"
        if staff is not None:
            ET.SubElement(note, "staff").text = str(staff)
        _order_children(note)
        out.append(note)
        remaining -= piece
    return out


def _write_line(
    line: list[tuple[Fraction, Fraction, _Head]],
    length: Fraction,
    voice: int,
    staff: int | None,
    which: str,
    divisions: int,
    ties: dict[int, tuple[bool, bool]],
) -> list[ET.Element]:
    out: list[ET.Element] = []
    cursor = Fraction(0)
    for onset, duration, head in line:
        out += _rests(onset - cursor, voice, staff, divisions)
        out.append(_restyle(
            head, duration, voice, staff, which, divisions, ties.get(id(head), (False, False))
        ))
        cursor = onset + duration
    out += _rests(length - cursor, voice, staff, divisions)
    return out


def _confirm_ties(
    lines: list[list[tuple[Fraction, Fraction, _Head]]], lengths: list[Fraction]
) -> dict[int, tuple[bool, bool]]:
    """Keep a tie only where the next note of the line really continues the pitch."""
    notes: list[tuple[Fraction, Fraction, _Head]] = []
    start = Fraction(0)
    for bar, length in zip(lines, lengths):
        notes += [(start + onset, duration, head) for onset, duration, head in bar]
        start += length
    ties: dict[int, tuple[bool, bool]] = {}
    for (at, duration, head), (then, _, following) in zip(notes, notes[1:]):
        if (
            (head.tie_start or following.tie_stop)
            and head.midi == following.midi
            and at + duration == then
        ):
            ties[id(head)] = (True, ties.get(id(head), (False, False))[1])
            ties[id(following)] = (False, True)
    return ties


def normalise_closed_score(musicxml: str) -> str:
    """Rebuild a two-staff SATB score as two clean voices per staff.

    Returns the input unchanged when it isn't such a score.
    """
    try:
        return _rebuild(musicxml)
    except Exception:  # noqa: BLE001 - engine output is untrusted; never lose the score to a clean-up
        logger.exception("Closed-score clean-up failed; keeping the engine's own voices")
        return musicxml


def _rebuild(musicxml: str) -> str:
    try:
        root = ET.fromstring(musicxml)
    except ET.ParseError:
        return musicxml
    parts = root.findall("part")
    staves = [_staff_count(part) for part in parts]
    columns = [part.findall("measure") for part in parts]
    if (
        root.tag != "score-partwise"
        or sum(staves) != 2
        or len({len(column) for column in columns}) != 1
    ):
        return musicxml

    # Read every bar across all parts, and settle when each note sounds.
    bars: list[list[_Head]] = []
    lengths: list[Fraction] = []
    divisions = [1] * len(parts)
    chord = moved = 0
    nominal: Fraction | None = None
    for bar in range(len(columns[0])):
        heads: list[_Head] = []
        for part, column in enumerate(columns):
            nominal = _time_signature(column[bar]) or nominal
            read, divisions[part], chord = _read_measure(
                column[bar], bar, part, divisions[part], chord
            )
            heads += read
        length = _measure_length(heads, nominal)
        moved += _align_to_slots(heads, length)
        bars.append(heads)
        lengths.append(length)

    keys = [(part, staff) for part, count in enumerate(staves) for staff in range(1, count + 1)]
    styles = {
        key: _staff_style([h for heads in bars for h in heads if (h.part, h.staff) == key])
        for key in keys
    }
    if not all(styles.values()):
        return musicxml  # a staff with a single line on it: not a closed score

    # Share each staff between its two singers.
    restored = 0
    lines: dict[tuple[int, int, str], list[list[tuple[Fraction, Fraction, _Head]]]] = {}
    for key in keys:
        last: dict[str, int | None] = {UPPER: None, LOWER: None}
        for which in (UPPER, LOWER):
            lines[(*key, which)] = []
        for heads, length in zip(bars, lengths):
            mine = [h for h in heads if (h.part, h.staff) == key]
            rests = [(h.onset, h.onset + h.length) for h in mine if h.midi is None]
            split = _split(mine, styles[key], last)
            for which in (UPPER, LOWER):
                fitted, dots = _fit(split[which], length, rests)
                restored += dots
                lines[(*key, which)].append(fitted)

    ties: dict[int, tuple[bool, bool]] = {}
    for line in lines.values():
        ties.update(_confirm_ties(line, lengths))

    moments = [f for line in lines.values() for bar in line for o, d, _ in bar for f in (o, d)]
    unit = lcm(*(f.denominator for f in moments + lengths))

    # Write each measure back: what wasn't a note stays, then one block per voice.
    for part, column in enumerate(columns):
        numbered = staves[part] > 1
        for bar, measure in enumerate(column):
            front: list[ET.Element] = []
            back: list[ET.Element] = []
            seen_note = False
            for el in list(measure):
                measure.remove(el)
                if el.tag == "note":
                    seen_note = True
                elif el.tag not in ("backup", "forward"):
                    (back if seen_note and el.tag == "barline" else front).append(el)
            for attributes in front:
                for div in attributes.iter("divisions"):
                    div.text = str(unit)
            blocks: list[list[ET.Element]] = []
            for staff in range(1, staves[part] + 1):
                for offset, which in enumerate((UPPER, LOWER), start=1):
                    blocks.append(_write_line(
                        lines[(part, staff, which)][bar],
                        lengths[bar],
                        4 * (staff - 1) + offset,
                        staff if numbered else None,
                        which,
                        unit,
                        ties,
                    ))
            measure.extend(front)
            for i, block in enumerate(blocks):
                if i:
                    backup = ET.SubElement(measure, "backup")
                    ET.SubElement(backup, "duration").text = str(int(lengths[bar] * unit))
                measure.extend(block)
            measure.extend(back)

    logger.info(
        "Closed score rebuilt as two voices per staff (%s): %d notes re-timed, %d dots restored",
        ", ".join(str(style) for style in styles.values()), moved, restored,
    )
    return ET.tostring(root, encoding="unicode")
