"""Clef and key repairs for a voice the engine read differently from the rest.

A choir sings in one key, and a voice keeps one clef from the first system to
the last. An engine reading a worn print does not know that: it decides the
clef and the key afresh on every system, so one voice can come out a note
away from itself half the time, or with no sharps while the others have two.
Those mistakes are easy to hear and, because the other staves and the other
systems say what was meant, safe to put right.
"""
from __future__ import annotations

import logging
import xml.etree.ElementTree as ET
from collections import Counter

logger = logging.getLogger(__name__)

_STEPS = "CDEFGAB"
_SHARP_ORDER = "FCGDAEB"
# Where each clef sign sits, as a diatonic note number (C0 = 0).
_SIGN_NOTE = {"G": 4 * 7 + 4, "C": 4 * 7, "F": 3 * 7 + 3}
_DEFAULT_LINE = {"G": 2, "C": 3, "F": 4}

Clef = tuple[str, int, int]  # sign, line, octave change
_TREBLE_OCTAVE_DOWN: Clef = ("G", 2, -1)


def _read_clef(element: ET.Element) -> Clef | None:
    sign = (element.findtext("sign") or "").strip()
    if sign not in _SIGN_NOTE:
        return None
    line = int(element.findtext("line") or _DEFAULT_LINE[sign])
    return sign, line, int(element.findtext("clef-octave-change") or 0)


def _write_clef(element: ET.Element, clef: Clef) -> None:
    for child in list(element):
        element.remove(child)
    ET.SubElement(element, "sign").text = clef[0]
    ET.SubElement(element, "line").text = str(clef[1])
    if clef[2]:
        ET.SubElement(element, "clef-octave-change").text = str(clef[2])


def _bottom_line(clef: Clef) -> int:
    sign, line, octave = clef
    return _SIGN_NOTE[sign] - 2 * (line - 1) + 7 * octave


def _implied(fifths: int, step: str) -> int:
    """The sharp or flat a key signature puts on ``step``."""
    if fifths > 0 and step in _SHARP_ORDER[:fifths]:
        return 1
    if fifths < 0 and step in _SHARP_ORDER[::-1][:-fifths]:
        return -1
    return 0


def _alter(pitch: ET.Element) -> int:
    return int(float(pitch.findtext("alter") or 0))


def _set_alter(pitch: ET.Element, alter: int) -> None:
    element = pitch.find("alter")
    if alter == 0:
        if element is not None:
            pitch.remove(element)
        return
    if element is None:
        element = ET.Element("alter")
        pitch.insert(1, element)  # between <step> and <octave>
    element.text = str(alter)


def _single_staff(part: ET.Element) -> bool:
    return all(int(s.text or 1) < 2 for s in part.iter("staves"))


def _clefs(part: ET.Element) -> list[Clef]:
    return [c for c in map(_read_clef, part.iter("clef")) if c is not None]


def _key_of(measure: ET.Element) -> int | None:
    fifths = measure.findtext("attributes/key/fifths")
    return int(fifths) if fifths is not None else None


def _intended_clef(clefs: list[Clef], treble_elsewhere: bool) -> Clef | None:
    """The one clef a voice was printed in, when its systems disagree."""
    if len(set(clefs)) < 2:
        return None
    c_lines = {line for sign, line, _ in clefs if sign == "C"}
    if len(c_lines) > 1 and treble_elsewhere:
        # Older vocal scores print the tenor in a ladder-shaped clef that
        # means "treble, an octave down". It looks like a C clef sitting in a
        # space, so it is read as one on the line above or the line below,
        # a note out either way. A real C clef does not wander.
        return _TREBLE_OCTAVE_DOWN
    if len({(sign, line) for sign, line, _ in clefs}) == 1:
        # Same clef throughout, but a stray "8" seen above or below it on a
        # system or two.
        (clef, votes), = Counter(clefs).most_common(1)
        if votes * 2 > len(clefs):
            return clef
    return None


def _repair_clef(part: ET.Element, target: Clef) -> int:
    """Re-read every note of ``part`` as written in ``target``."""
    moved = 0
    current: Clef | None = None
    key = 0
    for measure in part.findall("measure"):
        for child in measure:
            if child.tag == "attributes":
                fifths = child.findtext("key/fifths")
                if fifths is not None:
                    key = int(fifths)
                for element in child.findall("clef"):
                    current = _read_clef(element) or current
                    _write_clef(element, target)
            elif child.tag == "note" and current is not None:
                pitch = child.find("pitch")
                shift = _bottom_line(target) - _bottom_line(current)
                if pitch is None or shift == 0:
                    continue
                step = (pitch.findtext("step") or "C").strip()
                octave = int(pitch.findtext("octave") or 4)
                number = octave * 7 + _STEPS.index(step) + shift
                new_step = _STEPS[number % 7]
                # A sharp that came from the key belongs to the old note name.
                if child.find("accidental") is None and _alter(pitch) == _implied(key, step):
                    _set_alter(pitch, _implied(key, new_step))
                pitch.find("step").text = new_step
                pitch.find("octave").text = str(number // 7)
                moved += 1
    return moved


def _repair_clefs(parts: list[ET.Element]) -> None:
    voices = [p for p in parts if _single_staff(p)]
    for part in voices:
        treble_elsewhere = any(
            clef[0] == "G" for other in voices if other is not part for clef in _clefs(other)
        )
        target = _intended_clef(_clefs(part), treble_elsewhere)
        if target is None:
            continue
        moved = _repair_clef(part, target)
        logger.info("Part %s: re-read %d notes in one clef %s", part.get("id"), moved, target)


def _rekey_measure(measure: ET.Element, wrong: int, right: int) -> None:
    marked: set[tuple[str, str]] = set()  # notes with a printed sign in this bar
    for note in measure.findall("note"):
        pitch = note.find("pitch")
        if pitch is None:
            continue
        step = (pitch.findtext("step") or "C").strip()
        spot = (step, pitch.findtext("octave") or "")
        if note.find("accidental") is not None:
            marked.add(spot)
        elif spot not in marked and _alter(pitch) == _implied(wrong, step):
            _set_alter(pitch, _implied(right, step))


def _set_key(measure: ET.Element, fifths: int) -> None:
    attributes = measure.find("attributes")
    if attributes is None:
        attributes = ET.Element("attributes")
        at = next((i for i, c in enumerate(measure) if c.tag != "print"), len(measure))
        measure.insert(at, attributes)
    key = attributes.find("key")
    if key is None:
        key = ET.Element("key")
        at = 1 if len(attributes) and attributes[0].tag == "divisions" else 0
        attributes.insert(at, key)
        ET.SubElement(key, "fifths")
    key.find("fifths").text = str(fifths)


def _repair_keys(parts: list[ET.Element]) -> None:
    """Give every bar of every voice the key most staves have there."""
    rows = [part.findall("measure") for part in parts]
    in_force: list[int | None] = [None] * len(parts)
    shown: list[int | None] = [None] * len(parts)  # the key the voice now prints
    fixed = Counter()
    for index in range(max((len(row) for row in rows), default=0)):
        for p, row in enumerate(rows):
            if index < len(row):
                stated = _key_of(row[index])
                if stated is not None:
                    in_force[p] = stated
        votes = Counter(key for key in in_force if key is not None)
        if not votes:
            continue
        agreed, count = votes.most_common(1)[0]
        if count < 2 or count * 2 <= sum(votes.values()):
            continue
        for p, (part, row) in enumerate(zip(parts, rows)):
            if index >= len(row) or not _single_staff(part):
                continue
            measure = row[index]
            if in_force[p] != agreed:
                _rekey_measure(measure, in_force[p] or 0, agreed)
                fixed[part.get("id")] += 1
            if _key_of(measure) not in (None, agreed) or shown[p] != agreed:
                _set_key(measure, agreed)
            shown[p] = agreed
    for part_id, bars in fixed.items():
        logger.info("Part %s: put %d bars into the key of the other staves", part_id, bars)


def repair_voices(musicxml: str) -> str:
    """Put right a voice whose clef or key disagrees with the rest of the score."""
    try:
        root = ET.fromstring(musicxml.encode("utf-8"))
    except ET.ParseError:
        return musicxml
    parts = root.findall("part")
    if len(parts) < 2:
        return musicxml
    before = ET.tostring(root)
    _repair_clefs(parts)
    _repair_keys(parts)
    if ET.tostring(root) == before:
        return musicxml
    return ET.tostring(root, encoding="unicode")
