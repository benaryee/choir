"""Stage 2 - Optical Music Recognition.

Strategy:
    1. Primary: self-hosted Audiveris (Java) -> MusicXML + a confidence score.
       A result with almost no notes (e.g. no staves found) counts as a failure.
    2. Tonic sol-fa: if Audiveris fails or is unsure, Claude checks whether the
       pages are sol-fa and, if so, transcribes them (see ``solfa_vision``).
    3. Fallback: if confidence < ``OMR_CONFIDENCE_THRESHOLD``, ask Claude to read the staves.
    4. If confidence is still below ``OMR_MANUAL_THRESHOLD``, the runner surfaces
       the manual-correction UI.
    5. Local-dev safety net: if no engine is configured, emit a sample SATB
       score so the rest of the pipeline can be exercised end to end.

Each engine returns an :class:`OmrResult` (MusicXML text + confidence + method).
"""
from __future__ import annotations

import logging
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path

from ..config import Settings
from ..models import OmrMethod
from . import solfa as solfa_mod
from .claude_vision import read_pages
from .closed_score import normalise_closed_score
from .voice_repair import repair_voices
from .sample import sample_satb_musicxml
from .solfa_vision import transcribe_solfa_pages

logger = logging.getLogger(__name__)

STAFF_PROMPT = (
    "These images are the pages of one choral score, in order. Please output a "
    "valid MusicXML representation of all voice parts (Soprano, Alto, Tenor, "
    "Bass) that you can identify. Return only the MusicXML XML, nothing else."
)


@dataclass
class OmrResult:
    musicxml: str
    confidence: float
    method: OmrMethod


def _read_musicxml(path: Path) -> str:
    """Audiveris writes either a .mxl (zip) or a plain MusicXML file."""
    if path.suffix != ".mxl":
        return path.read_text(encoding="utf-8")
    with zipfile.ZipFile(path) as zf:
        for name in zf.namelist():
            if name.endswith((".xml", ".musicxml")) and "META-INF" not in name:
                return zf.read(name).decode("utf-8")
    return ""


def _read_musicxml_from_output(out_dir: Path, image_paths: list[Path]) -> str | None:
    """Collect Audiveris's exports into one score, in page order.

    Each input image is exported as its own file, named after the image (and
    split further into ``.mvt1``, ``.mvt2`` ... when a page holds more than one
    piece), so a three-page score arrives as three scores to be joined.
    """
    exported = sorted(
        path for path in out_dir.glob("**/*")
        if path.suffix in (".mxl", ".musicxml", ".xml")
    )
    by_page = [
        path for image in image_paths
        for path in exported if path.name.startswith(image.stem + ".")
    ]
    scores = [text for text in map(_read_musicxml, by_page or exported) if text]
    return _join_scores(scores) if scores else None


def _join_scores(scores: list[str]) -> str:
    """Append the measures of each later score to the parts of the first."""
    if len(scores) == 1:
        return scores[0]
    try:
        root = ET.fromstring(scores[0])
    except ET.ParseError:
        return scores[0]
    parts = root.findall("part")
    for page, text in enumerate(scores[1:], start=2):
        try:
            more = ET.fromstring(text).findall("part")
        except ET.ParseError:
            more = []
        if len(more) != len(parts):
            logger.warning(
                "Audiveris read %d part(s) on page %d but %d on page 1; leaving that page out",
                len(more), page, len(parts),
            )
            continue
        for part, extra in zip(parts, more):
            measures = part.findall("measure")
            last = measures[-1].get("number", "") if measures else ""
            number = int(last) if last.isdigit() else len(measures)
            for measure in extra.findall("measure"):
                number += 1
                measure.set("number", str(number))
                part.append(measure)
    return ET.tostring(root, encoding="unicode")


def run_audiveris(image_paths: list[Path], settings: Settings) -> OmrResult | None:
    """Invoke the Audiveris CLI in batch mode to export MusicXML."""
    if not settings.audiveris_cmd:
        return None

    with tempfile.TemporaryDirectory() as tmp:
        out_dir = Path(tmp)
        # Audiveris 5.3 CLI: options first, then "--" separator, then inputs.
        cmd = [
            settings.audiveris_cmd,
            "-batch",
            "-export",
            "-output", str(out_dir),
            "--",
            *[str(p) for p in image_paths],
        ]
        try:
            # A page takes Audiveris 20-50s, so the allowance grows with the score.
            proc = subprocess.run(
                cmd, capture_output=True, text=True,
                timeout=max(600, 120 * len(image_paths)), check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            # Misconfigured AUDIVERIS_CMD (missing/dir/not executable), launch
            # timeout, etc. Don't fail the job - fall back to the next engine.
            logger.warning("Audiveris launch failed (%s): %s", settings.audiveris_cmd, exc)
            return None

        musicxml = _read_musicxml_from_output(out_dir, image_paths)
        if not musicxml:
            return None
        confidence = _parse_audiveris_confidence(proc.stdout + proc.stderr)
        return OmrResult(musicxml=musicxml, confidence=confidence, method=OmrMethod.AUDIVERIS)


def _parse_audiveris_confidence(log_text: str) -> float:
    """Best-effort extraction of a 0..1 confidence from Audiveris logs."""
    matches = re.findall(r"(?:grade|confidence)[^0-9]*([01]?\.\d+)", log_text, re.I)
    if not matches:
        # No explicit grade reported; assume a usable-but-unverified result.
        return 0.6
    vals = [float(m) for m in matches]
    return max(0.0, min(1.0, sum(vals) / len(vals)))


def _expand_multi_measure_rests(musicxml: str) -> str:
    """Expand compressed <measure-style><multiple-rest> spans into real measures.

    Audiveris (and hand-engraved scores generally) encode a printed
    multi-measure rest as a single <measure> carrying
    <measure-style><multiple-rest count="N">, standing in for N measures.
    music21's importer keeps only that one measure's duration and drops the
    count, so any part with such a rest resumes N-1 measures too early -
    it falls out of sync with every other voice for the rest of the piece.
    Expanding it into N individual whole-rest measures before parsing keeps
    every voice's timeline aligned.
    """
    try:
        root = ET.fromstring(musicxml)
    except ET.ParseError:
        return musicxml

    changed = False
    for part in root.findall("part"):
        for measure in list(part.findall("measure")):
            attributes = measure.find("attributes")
            style = attributes.find("measure-style") if attributes is not None else None
            count_el = style.find("multiple-rest") if style is not None else None
            if count_el is None or not (count_el.text or "").strip().isdigit():
                continue
            count = int(count_el.text.strip())
            attributes.remove(style)
            if len(attributes) == 0:
                measure.remove(attributes)
            if count <= 1:
                continue

            rest_note = measure.find("note")
            duration_el = rest_note.find("duration") if rest_note is not None else None
            if duration_el is None or not (duration_el.text or "").strip():
                continue

            idx = list(part).index(measure)
            base_number = measure.get("number")
            for i in range(1, count):
                clone = ET.Element("measure")
                if base_number and base_number.isdigit():
                    clone.set("number", str(int(base_number) + i))
                note_el = ET.SubElement(clone, "note")
                ET.SubElement(note_el, "rest", {"measure": "yes"})
                dur_el = ET.SubElement(note_el, "duration")
                dur_el.text = duration_el.text
                part.insert(idx + i, clone)
            changed = True

    if not changed:
        return musicxml
    return ET.tostring(root, encoding="unicode")


def _note_count(musicxml: str) -> int:
    """Number of pitched notes (not rests) in a MusicXML document."""
    try:
        root = ET.fromstring(musicxml)
    except ET.ParseError:
        return 0
    return sum(1 for note in root.iter("note") if note.find("pitch") is not None)


def _has_enough_notes(result: OmrResult, page_count: int, settings: Settings) -> bool:
    """False when OMR "succeeded" but found next to nothing on the pages."""
    notes = _note_count(result.musicxml)
    if notes >= settings.omr_min_notes_per_page * max(1, page_count):
        return True
    logger.warning(
        "%s found only %d notes on %d page(s); treating as a failed read",
        result.method.value, notes, page_count,
    )
    return False


def run_claude_solfa(image_paths: list[Path], settings: Settings) -> OmrResult | None:
    """Transcribe tonic sol-fa pages with Claude and render them to MusicXML."""
    text = transcribe_solfa_pages(image_paths, settings)
    if text is None:
        return None
    try:
        musicxml = solfa_mod.solfa_to_musicxml(text)
    except ValueError as exc:
        logger.warning("Claude sol-fa transcription didn't parse: %s", exc)
        return None
    # The sol-fa parser validates syllables but not rhythm alignment, so this
    # sits just below Audiveris-trusted territory rather than at 1.0.
    return OmrResult(musicxml=musicxml, confidence=0.8, method=OmrMethod.CLAUDE_SOLFA)


def _strip_code_fence(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\n", "", text)
        text = re.sub(r"\n```$", "", text)
    return text.strip()


def run_claude_vision(image_paths: list[Path], settings: Settings) -> OmrResult | None:
    """Have Claude read staff-notation pages and parse the returned MusicXML."""
    raw = read_pages(image_paths, STAFF_PROMPT, settings, max_tokens=128000)
    if raw is None:
        return None

    musicxml = _strip_code_fence(raw)
    if "<score-partwise" not in musicxml and "<score-timewise" not in musicxml:
        return None
    # Vision output is plausible but unverified; keep below the Audiveris band so
    # the runner still recommends a manual review.
    return OmrResult(musicxml=musicxml, confidence=0.55, method=OmrMethod.CLAUDE_VISION)


def _finalise(result: OmrResult) -> OmrResult:
    """Repairs a staff-notation read needs before its parts are pulled apart."""
    musicxml = normalise_closed_score(_expand_multi_measure_rests(result.musicxml))
    musicxml = repair_voices(musicxml)
    # ElementTree drops the XML declaration whenever a repair rewrites the
    # score, and the score viewer in the browser refuses a document without it.
    if not musicxml.lstrip().startswith("<?xml"):
        musicxml = '<?xml version="1.0" encoding="UTF-8"?>\n' + musicxml
    result.musicxml = musicxml
    return result


def run_omr(image_paths: list[Path], settings: Settings) -> OmrResult:
    """Execute the OMR cascade and return the best available result."""
    pages = len(image_paths)
    result = run_audiveris(image_paths, settings)
    if result and not _has_enough_notes(result, pages, settings):
        result = None
    if result and result.confidence >= settings.omr_confidence_threshold:
        return _finalise(result)

    # Audiveris can't read sol-fa at all, so an empty or unsure read may mean
    # the score isn't staff notation. Claude returns None for staff scores.
    solfa = run_claude_solfa(image_paths, settings)
    if solfa is not None:
        return solfa

    fallback = run_claude_vision(image_paths, settings)
    if fallback is not None and not _has_enough_notes(fallback, pages, settings):
        fallback = None
    if fallback is not None:
        # Prefer whichever engine reported higher confidence.
        if result is None or fallback.confidence >= result.confidence:
            result = fallback

    if result is not None:
        return _finalise(result)

    # Nothing configured -> deterministic sample so the pipeline still completes.
    return OmrResult(
        musicxml=sample_satb_musicxml(), confidence=1.0, method=OmrMethod.SAMPLE
    )
