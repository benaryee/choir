"""Claude transcription of tonic sol-fa page images.

Audiveris and the staff-notation prompt in ``omr`` both expect staff notation, so a score printed
in tonic sol-fa (common for West African and British hymnal choirs) comes back
near-empty. This module asks Claude to read the page images, decide which
notation they use and, for sol-fa, rewrite every voice in the text grammar that
:mod:`.solfa` parses. The caller then renders it to MusicXML the same way as an
uploaded ``.solfa`` file.
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path

from ..config import Settings
from ..models import SATB
from .claude_vision import read_pages

logger = logging.getLogger(__name__)

_VOICES = tuple(voice.value for voice in SATB)

# How much work the model puts into a transcription. Measured on seven real
# uploads read side by side (2026-12-23): "medium" gave the same notes as
# "high" (as close as two "high" readings of one page are to each other) in
# about a sixth less time; "low" was four times faster but got the bars or
# the repeats wrong on four of the seven.
_EFFORT = "medium"

TRANSCRIBE_PROMPT = """\
These images are the pages of one choral score, in order. First decide which \
notation it is written in:
- "tonic_solfa": Curwen tonic sol-fa (syllables d r m f s l t with : and | \
rhythm marks, no five-line staves)
- "staff": ordinary staff notation on five-line staves
- "other": anything else, or not music

If it is not tonic sol-fa, return that notation with empty strings for the \
other fields. Otherwise transcribe every voice into the plain-text grammar \
below. A program parses your output, so follow the grammar exactly.

Grammar (one string per voice):
- "|" ends every measure; ":" separates beats within a measure. Every measure \
of every voice must contain exactly the number of beats in the time signature, \
including the first (pickup) measure; pad a pickup with rest beats in front.
- "." splits a beat into EQUAL parts. Write the printed uneven divisions as \
equal quarters: ".," (3/4 + 1/4) such as "d .,r" becomes "d.-.-.r"; a beat \
that starts ".,s" (rest then a quarter-beat note) becomes "R.R.R.s"; "-.,s" \
becomes "-.-.-.s".
- Syllables: d r m f s l t; raised de re fe se le; flattened ta (and ma). Use \
lowercase only.
- Octave marks go right after the syllable: "," for each octave down \
(subscript 1 in print, e.g. s₁ -> "s,", s₂ -> "s,,") and "'" for each octave \
up (superscript 1 in print, e.g. d¹ -> "d'"). Copy the marks exactly as printed; \
do not transpose the tenor or bass lines yourself.
- "-" continues (holds) the previous note for that slot. "R" is a rest; an \
empty beat or empty slot in print is a rest, so write "R" for it.
- Ignore lyrics, dynamics, bar numbers and slurs. Ignore the underlines that \
some scores draw under groups of notes.

Voices: in a four-part system the rows are, top to bottom, soprano, alto, \
tenor, bass; a row of lyrics may sit between alto and tenor. If the score has \
fewer parts, leave the missing voices empty.

Repeats: write the music out in performance order. Expand D.C. / D.S. / \
repeat signs so each voice is one continuous line, stopping at Fine or at the \
marked ending. If you can't tell where a D.C. or D.S. should stop, don't \
expand it; transcribe the pages once in order.

key: the printed doh key, e.g. "KEY: G" or "Doh is G" -> "G" (use "Bb", "F#" \
etc. for accidentals, and add " minor" only if the score says so).
time: the time signature as "beats/4"; sol-fa scores often print only the beat \
count, so "Time: 2" -> "2/4".

Before answering, check that all voices have the same number of measures and \
every measure has the right number of beats. Fix any mismatch by re-reading \
that measure in the image.
"""

_OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "notation": {"type": "string", "enum": ["tonic_solfa", "staff", "other"]},
        "key": {"type": "string"},
        "time": {"type": "string"},
        **{voice: {"type": "string"} for voice in _VOICES},
    },
    "required": ["notation", "key", "time", *_VOICES],
    "additionalProperties": False,
}


def _fit_measures(voice_text: str, beats: int) -> tuple[str, list[int]]:
    """Pad/trim each measure to ``beats`` beats so a misread can't desync voices.

    Returns the fixed text and the 1-based numbers of the measures it changed.
    """
    measures = [m.strip() for m in voice_text.split("|") if m.strip()]
    fixed: list[str] = []
    changed: list[int] = []
    for number, measure in enumerate(measures, start=1):
        cells = [c.strip() for c in measure.split(":")]
        if len(cells) != beats:
            changed.append(number)
            cells = (cells + ["-"] * beats)[:beats]
        fixed.append(" : ".join(cells))
    return " | ".join(fixed) + " |", changed


def _normalise_grid(data: dict) -> None:
    """Keep every voice on the time signature's beat grid, logging any repairs."""
    time = data.get("time", "")
    if not re.match(r"^\d+/\d+$", time):
        return
    beats = int(time.split("/")[0])
    counts: dict[str, int] = {}
    for voice in _VOICES:
        if not data.get(voice, "").strip():
            continue
        data[voice], changed = _fit_measures(data[voice], beats)
        counts[voice] = data[voice].count("|")
        if changed:
            logger.warning(
                "Sol-fa transcription %s: padded/trimmed measures %s to %d beats",
                voice, changed[:10], beats,
            )
    if len(set(counts.values())) > 1:
        logger.warning("Sol-fa transcription measure counts differ: %s", counts)


def transcribe_solfa_pages(image_paths: list[Path], settings: Settings) -> str | None:
    """Return the pages as sol-fa text for :func:`.solfa.solfa_to_musicxml`.

    Returns ``None`` when Claude isn't configured, the call fails, or the pages
    aren't tonic sol-fa - the caller then continues down the OMR cascade.
    """
    text = read_pages(
        image_paths,
        TRANSCRIBE_PROMPT,
        settings,
        max_tokens=64000,
        output_format={"type": "json_schema", "schema": _OUTPUT_SCHEMA},
        effort=_EFFORT,
    )
    if text is None:
        return None
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        logger.warning("Claude sol-fa transcription returned invalid JSON")
        return None

    if data.get("notation") != "tonic_solfa":
        logger.info("Claude reports %s notation; not a sol-fa score", data.get("notation"))
        return None
    if not any(data.get(v, "").strip() for v in _VOICES):
        return None

    _normalise_grid(data)

    lines = [f"key: {data.get('key') or 'C'}"]
    if data.get("time"):
        lines.append(f"time: {data['time']}")
    lines.append("")
    for voice in _VOICES:
        if data.get(voice, "").strip():
            lines.append(f"{voice}: {data[voice].strip()}")
    return "\n".join(lines) + "\n"
