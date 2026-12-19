import tempfile
import unittest
from pathlib import Path

import mido

from midi_utils import (
    MidiNote,
    import_midi,
    midi_file_to_notes,
    notes_to_midi,
    quantize_notes,
)


class MidiUtilsTests(unittest.TestCase):
    def test_notes_round_trip(self) -> None:
        notes = [MidiNote(60, 0.0, 0.5, 90), MidiNote(64, 0.5, 0.25, 80)]
        midi = notes_to_midi(notes)
        restored = midi_file_to_notes(midi)
        self.assertEqual(len(restored), 2)
        self.assertEqual(restored[0].note, 60)
        self.assertAlmostEqual(restored[0].duration, 0.5, places=2)
        self.assertEqual(restored[1].note, 64)

    def test_quantize_notes(self) -> None:
        notes = [MidiNote(60, 0.13, 0.21)]
        quantized = quantize_notes(notes, grid=0.25)
        self.assertEqual(quantized[0].start, 0.25)
        self.assertEqual(quantized[0].duration, 0.25)

    def test_import_midi(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.mid"
            notes_to_midi([MidiNote(67, 0.0, 0.2)]).save(path)
            imported = import_midi(path)
            self.assertEqual(imported[0].note, 67)

    def test_invalid_note_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            MidiNote(200, 0.0, 1.0)


if __name__ == "__main__":
    unittest.main()
