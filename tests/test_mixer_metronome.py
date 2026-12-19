import unittest

import numpy as np

from metronome import click_pattern
from multitrack import Track, TrackMixer


class MixerTests(unittest.TestCase):
    def test_mix_volume_offset_and_solo(self) -> None:
        mixer = TrackMixer()
        first = Track("A", np.full(100, 0.2, dtype=np.float32), 100, offset=0.1, volume=0.5)
        second = Track("B", np.full(100, 0.4, dtype=np.float32), 100, offset=0.0)
        mixer.add_track(first)
        mixer.add_track(second)
        mix = mixer.mixdown(100)
        self.assertEqual(mix.size, 110)
        self.assertAlmostEqual(float(mix[10]), 0.5, places=5)
        second.solo = True
        solo_mix = mixer.mixdown(100)
        self.assertAlmostEqual(float(solo_mix[10]), 0.4, places=5)

    def test_empty_mix(self) -> None:
        self.assertEqual(TrackMixer().mixdown().size, 0)


class MetronomeTests(unittest.TestCase):
    def test_click_pattern_has_accent_and_beats(self) -> None:
        pattern = click_pattern(8000, bpm=120, beats_per_bar=4)
        self.assertEqual(pattern.size, 16000)
        self.assertGreater(float(np.max(np.abs(pattern[:100]))), 0.5)
        self.assertTrue(np.any(pattern[4000:4100] != 0))

    def test_invalid_tempo_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            click_pattern(8000, bpm=0)


if __name__ == "__main__":
    unittest.main()
