"""Stage 4 - audio synthesis.

Renders each part MIDI to WAV with FluidSynth, then encodes to MP3 with ffmpeg.
A piece is rendered once per sound on offer (the sung voice and a piano), and
each sound gets:

* every voice on its own, and the full choir;
* a practice mix per voice: that voice in front, the other three behind it.

The practice mixes are what the player plays. Mixing them here rather than in
the browser means a phone streams one ordinary audio file, which it can slow
down without changing the pitch, keep playing with the screen off, and seek in.
It also keeps the sound clean: four full-volume tracks added together in a
browser overload its output, which is heard as distortion.

Three things matter for a usable practice track, and each shapes this module:

* **Timbre** - the parts carry a sung GM patch (set in ``parts.py``), not the
  Acoustic Grand Piano that an instrument-less Audiveris export defaults to.
  The piano is offered beside it because every note starts cleanly on a piano.
* **Separation** - the full mix is built by panning the individually rendered
  voices across the stereo field rather than synthesising the merged MIDI, so a
  singer can pick their line out of the texture. This is also *cheaper*: it
  reuses audio we already rendered instead of running a fifth FluidSynth pass.
* **Level** - every track is brought to the same loudness, so switching parts
  in the player doesn't jump in volume. Each track is measured and then turned
  up or down as a whole: nothing rides the volume while the music plays, so
  what the synthesiser played is what is heard.

Voices are rendered concurrently; FluidSynth and ffmpeg are separate processes,
so the work overlaps despite the GIL.

If no soundfont is configured this stage is skipped gracefully so the core
upload -> OMR -> MusicXML milestone still completes.
"""
from __future__ import annotations

import logging
import math
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from ..config import Settings
from ..models import VoicePart

logger = logging.getLogger(__name__)

# The sounds a singer can practise with, as General MIDI programs. ``None``
# keeps the sung patch the part's MIDI already carries.
SOUNDS: dict[str, int | None] = {"voice": None, "piano": 0}

# Stereo placement for the full mix, in [-1, 1] (left to right), following a
# conventional choir layout as heard from the audience.
_PAN_POSITION: dict[VoicePart, float] = {
    VoicePart.SOPRANO: -0.6,
    VoicePart.ALTO: -0.2,
    VoicePart.TENOR: 0.2,
    VoicePart.BASS: 0.6,
}

# Per-voice attenuation applied before summing. The mix is levelled afterwards,
# so this only has to leave room for four voices arriving together.
_MIX_VOICE_GAIN = 0.4

# How loud the other voices are behind the one being practised.
_BACKGROUND_GAIN = 0.2

# No track's peaks are allowed above this (dBFS, true peak). A track whose
# peaks would pass it at the target loudness is left a little quieter instead:
# piano notes start with a spike that a sung note does not have.
_PEAK_CEILING = -1.5

_MP3 = ["-codec:a", "libmp3lame", "-qscale:a", "2", "-ar", "44100"]
# The tracks the player plays are encoded at a constant bit rate. A player
# finds a moment in an MP3 by working out how far into the file it should be,
# which is exact only when every second takes the same number of bytes; at a
# varying rate a jump can land a fraction of a second out, and the marker on
# the score would then run ahead of or behind the sound.
_MP3_STEADY = ["-codec:a", "libmp3lame", "-b:a", "128k", "-ar", "44100"]

ProgressCb = Callable[[float], None]


@dataclass
class Rendered:
    """One sound's tracks, each map going voice -> mp3 path."""

    # A voice on its own; ``VoicePart.FULL`` is the whole choir.
    solo: dict[VoicePart, Path] = field(default_factory=dict)
    # A voice in front of the others.
    practice: dict[VoicePart, Path] = field(default_factory=dict)


def synthesis_available(settings: Settings) -> bool:
    return bool(
        settings.soundfont_path
        and Path(settings.soundfont_path).exists()
        and shutil.which(settings.fluidsynth_cmd)
        and shutil.which(settings.ffmpeg_cmd)
    )


def _soundfont_for(sound: str, settings: Settings) -> str:
    """The soundfont a sound is played from: its own where one is installed."""
    own = settings.piano_soundfont_path if sound == "piano" else ""
    return own if own and Path(own).exists() else settings.soundfont_path


def _constant_power_gains(position: float) -> tuple[float, float]:
    """Left/right gains for a pan position, keeping perceived level constant.

    Linear panning dips ~3dB in the middle of the field; the sine/cosine law
    used here keeps a centre-panned voice as loud as a hard-panned one.
    """
    clamped = max(-1.0, min(1.0, position))
    return math.sqrt((1.0 - clamped) / 2.0), math.sqrt((1.0 + clamped) / 2.0)


def _with_program(src: Path, dest: Path, program: int) -> Path:
    """Write a copy of a MIDI file that plays every track on ``program``."""
    from music21 import midi

    mf = midi.MidiFile()
    mf.open(str(src))
    mf.read()
    mf.close()

    change = midi.ChannelVoiceMessages.PROGRAM_CHANGE
    for track in mf.tracks:
        chosen = [e for e in track.events if e.type == change]
        for event in chosen:
            event.data = program
        notes = [e for e in track.events if e.type == midi.ChannelVoiceMessages.NOTE_ON]
        if notes and not chosen:
            # A track that names no instrument: name this one before its notes.
            delta = midi.DeltaTime(track)
            event = midi.MidiEvent(track, type=change, channel=notes[0].channel)
            event.data = program
            track.events[0:0] = [delta, event]

    mf.open(str(dest), "wb")
    mf.write()
    mf.close()
    return dest


def _midi_to_wav(
    midi_path: Path, wav_path: Path, settings: Settings, soundfont: str
) -> None:
    subprocess.run(
        [
            settings.fluidsynth_cmd,
            "-ni",
            "-F", str(wav_path),
            "-r", "44100",
            "-g", str(settings.fluidsynth_gain),
            # A little reverb gives the voices space; chorus is left off because
            # it smears pitch, which is the opposite of what a practice track needs.
            "-R", "1",
            "-C", "0",
            # Load only the instrument that plays, not the whole soundfont.
            "-o", "synth.dynamic-sample-loading=1",
            soundfont,
            str(midi_path),
        ],
        check=True,
        capture_output=True,
    )


def _levelling_gain(wav_path: Path, settings: Settings) -> float:
    """Decibels to turn a track up or down by to bring it to the shared loudness.

    The gain is one number for the whole track. It stops short of the target
    where the track's peaks would otherwise pass the ceiling.
    """
    if not settings.normalize_audio:
        return 0.0
    report = subprocess.run(
        [
            settings.ffmpeg_cmd, "-hide_banner", "-nostats", "-i", str(wav_path),
            "-filter:a", "ebur128=peak=true:framelog=verbose",
            "-f", "null", "-",
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stderr
    summary = report[report.rfind("Summary:"):]
    loudness = re.search(r"\bI:\s*(-?\d+(?:\.\d+)?) LUFS", summary)
    peak = re.search(r"\bPeak:\s*(-?\d+(?:\.\d+)?) dBFS", summary)
    # A track with no sound in it reports no usable figures: leave it alone.
    if not loudness or not peak or float(loudness.group(1)) <= -69.0:
        return 0.0
    return min(
        settings.loudness_target_lufs - float(loudness.group(1)),
        _PEAK_CEILING - float(peak.group(1)),
    )


def _wav_to_mp3(
    wav_path: Path,
    mp3_path: Path,
    settings: Settings,
    level_wav: Path | None = None,
    steady: bool = False,
) -> None:
    """Encode a rendered track at the shared loudness.

    With ``level_wav`` the levelled audio is also kept uncompressed, for the
    mixes to be built from. ``steady`` encodes at a constant bit rate.
    """
    gain = _levelling_gain(wav_path, settings)
    chain = f"aformat=channel_layouts=stereo,volume={gain:.2f}dB"
    codec = _MP3_STEADY if steady else _MP3
    cmd = [settings.ffmpeg_cmd, "-y", "-i", str(wav_path)]
    if level_wav is None:
        cmd += ["-filter:a", chain, *codec, str(mp3_path)]
    else:
        cmd += [
            "-filter_complex", f"[0:a]{chain},asplit=2[mp3][wav]",
            "-map", "[mp3]", *codec, str(mp3_path),
            "-map", "[wav]", "-codec:a", "pcm_s16le", "-ar", "44100", str(level_wav),
        ]
    subprocess.run(cmd, check=True, capture_output=True)


def _mix_full(
    level_wavs: dict[VoicePart, Path],
    mp3_path: Path,
    scratch_wav: Path,
    settings: Settings,
) -> bool:
    """Pan the voices across the stereo field and encode the mix."""
    voices = [v for v in _PAN_POSITION if v in level_wavs]
    if len(voices) < 2:
        return False

    cmd = [settings.ffmpeg_cmd, "-y"]
    for voice in voices:
        cmd += ["-i", str(level_wavs[voice])]

    chains = []
    for idx, voice in enumerate(voices):
        left, right = _constant_power_gains(_PAN_POSITION[voice])
        chains.append(
            f"[{idx}:a]aformat=channel_layouts=mono,"
            f"pan=stereo|c0={left * _MIX_VOICE_GAIN:.4f}*c0"
            f"|c1={right * _MIX_VOICE_GAIN:.4f}*c0[v{idx}]"
        )
    labels = "".join(f"[v{i}]" for i in range(len(voices)))
    # normalize=0: amix would otherwise divide by the input count and make the
    # mix quieter as more voices are found. The mix is levelled once it exists.
    chains.append(f"{labels}amix=inputs={len(voices)}:normalize=0[out]")

    # Kept as floating point until it is levelled, so nothing can clip on the way.
    cmd += [
        "-filter_complex", ";".join(chains), "-map", "[out]",
        "-codec:a", "pcm_f32le", "-ar", "44100", str(scratch_wav),
    ]
    try:
        subprocess.run(cmd, check=True, capture_output=True)
        _wav_to_mp3(scratch_wav, mp3_path, settings, steady=True)
    except subprocess.CalledProcessError as exc:
        logger.warning("full-mix render failed: %s", exc.stderr[-500:] if exc.stderr else exc)
        return False
    return True


def _mix_practice(
    focus: VoicePart,
    level_wavs: dict[VoicePart, Path],
    mp3_path: Path,
    settings: Settings,
) -> bool:
    """Encode ``focus`` in front of the other voices."""
    voices = list(level_wavs)
    cmd = [settings.ffmpeg_cmd, "-y"]
    for voice in voices:
        cmd += ["-i", str(level_wavs[voice])]

    chains = [
        f"[{idx}:a]volume={1.0 if voice == focus else _BACKGROUND_GAIN}[v{idx}]"
        for idx, voice in enumerate(voices)
    ]
    labels = "".join(f"[v{i}]" for i in range(len(voices)))
    # The voice in front is already at the shared loudness and the others add
    # little to it, so the sum is left as it is. The limiter only catches the
    # rare moment when all four voices peak together; the rest passes through
    # untouched.
    chains.append(
        f"{labels}amix=inputs={len(voices)}:normalize=0,"
        "alimiter=limit=0.89:level=false[out]"
    )

    cmd += [
        "-filter_complex", ";".join(chains), "-map", "[out]", *_MP3_STEADY, str(mp3_path)
    ]
    try:
        subprocess.run(cmd, check=True, capture_output=True)
    except subprocess.CalledProcessError as exc:
        logger.warning(
            "practice mix failed for %s: %s",
            focus.value,
            exc.stderr[-500:] if exc.stderr else exc,
        )
        return False
    return True


def synthesize(
    midi_paths: dict[VoicePart, Path],
    out_dir: Path,
    settings: Settings,
    progress_cb: ProgressCb | None = None,
    sound: str = "voice",
) -> Rendered:
    """Render the piece in one of ``SOUNDS``, writing its MP3s to ``out_dir``."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rendered = Rendered()
    if not synthesis_available(settings):
        return rendered
    program = SOUNDS[sound]
    soundfont = _soundfont_for(sound, settings)

    # The merged MIDI is rendered only as a fallback; normally the full mix is
    # built from the individual voices further down.
    single_voices = [v for v in midi_paths if v != VoicePart.FULL]
    level_wavs: dict[VoicePart, Path] = {}  # each voice at the shared loudness
    scratch: list[Path] = []

    def render(voice: VoicePart, for_mixing: bool = True) -> bool:
        midi_path = midi_paths[voice]
        raw_wav = out_dir / f"{voice.value}.wav"
        level_wav = out_dir / f"{voice.value}.level.wav"
        scratch.extend([raw_wav, level_wav])
        try:
            if program is not None:
                retuned = out_dir / f"{voice.value}.mid"
                scratch.append(retuned)
                midi_path = _with_program(midi_path, retuned, program)
            _midi_to_wav(midi_path, raw_wav, settings, soundfont)
            _wav_to_mp3(
                raw_wav,
                out_dir / f"{voice.value}.mp3",
                settings,
                level_wav=level_wav if for_mixing else None,
                # On its own the merged render is a track the player plays.
                steady=not for_mixing,
            )
        except (subprocess.CalledProcessError, OSError) as exc:
            logger.warning("%s render failed for %s: %s", sound, voice.value, exc)
            return False
        return True

    # A render and a practice mix per voice, then the full mix.
    steps = 2 * len(single_voices) + 1
    done = 0

    def advance() -> None:
        nonlocal done
        done += 1
        if progress_cb:
            progress_cb(min(1.0, done / steps))

    workers = max(1, min(settings.synth_workers, len(single_voices) or 1))
    try:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for voice, ok in zip(single_voices, pool.map(render, single_voices)):
                advance()
                if ok:
                    rendered.solo[voice] = out_dir / f"{voice.value}.mp3"
                    level_wavs[voice] = out_dir / f"{voice.value}.level.wav"

            def mix(voice: VoicePart) -> bool:
                return _mix_practice(
                    voice, level_wavs, out_dir / f"practice_{voice.value}.mp3", settings
                )

            # One voice has nobody to stand in front of.
            practised = list(level_wavs) if len(level_wavs) > 1 else []
            for voice, ok in zip(practised, pool.map(mix, practised)):
                advance()
                if ok:
                    rendered.practice[voice] = out_dir / f"practice_{voice.value}.mp3"

        full_mp3 = out_dir / f"{VoicePart.FULL.value}.mp3"
        mixed_wav = out_dir / "full.mix.wav"
        scratch.append(mixed_wav)
        if _mix_full(level_wavs, full_mp3, mixed_wav, settings):
            rendered.solo[VoicePart.FULL] = full_mp3
        elif VoicePart.FULL in midi_paths and render(VoicePart.FULL, for_mixing=False):
            # Fewer than two voices to mix (or the mix failed): fall back to
            # synthesising the merged MIDI directly.
            rendered.solo[VoicePart.FULL] = full_mp3
    finally:
        for path in scratch:
            path.unlink(missing_ok=True)

    if progress_cb:
        progress_cb(1.0)
    return rendered
