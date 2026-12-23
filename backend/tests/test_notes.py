"""The notes handed to the player that plays them in the browser."""
from __future__ import annotations

import unittest

from app.models import VoicePart
from app.pipeline.parts import Voices, voice_notes


def _voices(*elements) -> Voices:
    from music21 import stream

    part = stream.Part()
    for element in elements:
        part.append(element)
    return Voices(score=stream.Score(), parts=[part], assigned={0: VoicePart.ALTO})


class VoiceNotes(unittest.TestCase):
    def test_a_tied_note_is_one_note(self):
        from music21 import note, tie

        first, second, after = note.Note("C4", quarterLength=2), note.Note("C4", quarterLength=1), note.Note("D4")
        first.tie, second.tie = tie.Tie("start"), tie.Tie("stop")
        notes = voice_notes(_voices(first, second, note.Rest(quarterLength=1), after))
        self.assertEqual(notes, {"alto": [[0.0, 3.0, 60], [4.0, 1.0, 62]]})

    def test_a_repeated_note_without_a_tie_is_struck_again(self):
        from music21 import note

        notes = voice_notes(_voices(note.Note("E4"), note.Note("E4")))
        self.assertEqual(notes["alto"], [[0.0, 1.0, 64], [1.0, 1.0, 64]])

    def test_a_chord_gives_each_of_its_notes(self):
        from music21 import chord

        notes = voice_notes(_voices(chord.Chord(["C4", "E4"], quarterLength=2)))
        self.assertEqual(sorted(notes["alto"]), [[0.0, 2.0, 60], [0.0, 2.0, 64]])


if __name__ == "__main__":
    unittest.main()
