import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import mido
import numpy as np

from audio_effects import default_eq_cutoffs, simple_eq
from audio_engine import AudioEngine, AudioEngineError
from library import AudioLibrary
from midi_engine import MidiEngine
from midi_utils import MidiNote, notes_to_midi
from wav_utils import write_wav


class LibraryAuditTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.library = AudioLibrary(self.root / "library")

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_uppercase_wav_is_listed(self) -> None:
        write_wav(self.library.directory / "Prise.WAV", np.full(20, 0.2), 1000)
        self.assertEqual([entry.name for entry in self.library.entries()], ["Prise"])

    def test_importing_same_project_twice_does_not_duplicate(self) -> None:
        source_directory = self.root / "project_files"
        source_directory.mkdir()
        source = source_directory / "Prise 001.wav"
        write_wav(source, np.full(20, 0.2), 1000)

        first = self.library.import_file(source, favorite=True)
        second = self.library.import_file(source, favorite=True)

        self.assertEqual(first.path, second.path)
        self.assertEqual(len(self.library.entries()), 1)
        self.assertTrue(second.favorite)

    def test_import_collision_never_overwrites_existing_take(self) -> None:
        existing = self.library.directory / "Prise 001.wav"
        write_wav(existing, np.full(20, 0.1), 1000)
        source = self.root / "Prise 001.wav"
        write_wav(source, np.full(20, 0.8), 1000)

        imported = self.library.import_file(source)

        self.assertNotEqual(imported.path, existing)
        self.assertTrue(existing.exists())
        self.assertTrue(imported.path.exists())


class MidiTempoAuditTests(unittest.TestCase):
    def test_edit_preserves_imported_tempo(self) -> None:
        engine = MidiEngine()
        original = notes_to_midi([MidiNote(60, 0.0, 0.5)], tempo=1_000_000)
        engine.set_midi_file(original)
        notes = engine.notes()
        notes[0] = MidiNote(60, notes[0].start, notes[0].duration, velocity=90)

        engine.set_notes(notes)

        tempos = [
            message.tempo
            for track in engine.midi_file.tracks
            for message in track
            if message.type == "set_tempo"
        ]
        self.assertEqual(tempos, [1_000_000])
        self.assertEqual(engine.notes()[0].velocity, 90)

    def test_edit_preserves_tempo_map_and_tick_positions(self) -> None:
        original = mido.MidiFile(ticks_per_beat=480)
        track = mido.MidiTrack()
        track.append(mido.MetaMessage("set_tempo", tempo=1_000_000, time=0))
        track.append(mido.Message("note_on", note=60, velocity=64, time=480))
        track.append(mido.Message("note_off", note=60, velocity=0, time=480))
        track.append(mido.MetaMessage("set_tempo", tempo=500_000, time=0))
        track.append(mido.Message("note_on", note=62, velocity=64, time=480))
        track.append(mido.Message("note_off", note=62, velocity=0, time=480))
        track.append(mido.MetaMessage("end_of_track", time=0))
        original.tracks.append(track)
        engine = MidiEngine()
        engine.set_midi_file(original)

        engine.set_notes(engine.notes())

        tempos = []
        tick = 0
        for message in mido.merge_tracks(engine.midi_file.tracks):
            tick += message.time
            if message.type == "set_tempo":
                tempos.append((tick, message.tempo))
        self.assertEqual(tempos, [(0, 1_000_000), (960, 500_000)])
        restored = engine.notes()
        self.assertAlmostEqual(restored[0].start, 1.0, places=3)
        self.assertAlmostEqual(restored[1].start, 2.5, places=3)


class FailingOutputStream:
    instances = []

    def __init__(self, **kwargs) -> None:
        self.closed = False
        self.__class__.instances.append(self)

    def start(self) -> None:
        raise RuntimeError("simulated failure")

    def close(self) -> None:
        self.closed = True


class AudioRobustnessTests(unittest.TestCase):
    def test_failed_playback_closes_open_stream(self) -> None:
        FailingOutputStream.instances.clear()
        engine = AudioEngine()
        engine.set_audio_samples(np.ones(10, dtype=np.float32), 48000)
        with patch("audio_engine.sd.OutputStream", FailingOutputStream):
            with self.assertRaises(AudioEngineError):
                engine.start_playback()
        self.assertTrue(FailingOutputStream.instances[0].closed)
        self.assertIsNone(engine._playback_stream)

    def test_eq_cutoffs_are_valid_at_low_sample_rates(self) -> None:
        for rate in (1, 100, 2000, 4000, 48000):
            low, high = default_eq_cutoffs(rate)
            self.assertTrue(0 < low < high < rate / 2)
            result = simple_eq(
                np.array([0.1, 0.2], dtype=np.float32),
                rate,
                low_cutoff=low,
                high_cutoff=high,
            )
            self.assertTrue(np.all(np.isfinite(result)))


if __name__ == "__main__":
    unittest.main()
