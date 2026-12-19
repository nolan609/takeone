"""Tests unitaires pour audio_effects et media_io."""

import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

from audio_effects import compressor, noise_gate, reverb, simple_eq
from media_io import MediaIOError, read_audio, write_audio

SAMPLE_RATE = 8000


def sine(frequency: float, duration: float = 0.5, amplitude: float = 0.5) -> np.ndarray:
    time = np.arange(int(SAMPLE_RATE * duration)) / SAMPLE_RATE
    return (amplitude * np.sin(2 * np.pi * frequency * time)).astype(np.float32)


class SimpleEqTests(unittest.TestCase):
    def test_unity_gain_preserves_signal(self) -> None:
        signal = sine(440)
        result = simple_eq(signal, SAMPLE_RATE)
        np.testing.assert_allclose(result, signal, atol=1e-6)

    def test_output_is_float32_mono(self) -> None:
        result = simple_eq(sine(440), SAMPLE_RATE, low_gain_db=6.0)
        self.assertEqual(result.dtype, np.float32)
        self.assertEqual(result.ndim, 1)

    def test_low_boost_increases_low_frequency_energy(self) -> None:
        low = sine(100)
        boosted = simple_eq(low, SAMPLE_RATE, low_gain_db=12.0)
        self.assertGreater(np.max(np.abs(boosted)), np.max(np.abs(low)) * 3.0)

    def test_rejects_invalid_input(self) -> None:
        with self.assertRaises(ValueError):
            simple_eq(np.empty(0), SAMPLE_RATE)
        with self.assertRaises(ValueError):
            simple_eq(np.ones((4, 2)), SAMPLE_RATE)
        with self.assertRaises(ValueError):
            simple_eq(np.array([0.0, np.nan]), SAMPLE_RATE)
        with self.assertRaises(ValueError):
            simple_eq(sine(440), 0)
        with self.assertRaises(ValueError):
            simple_eq(sine(440), SAMPLE_RATE, low_cutoff=3000, high_cutoff=1000)


class CompressorTests(unittest.TestCase):
    def test_reduces_loud_signal(self) -> None:
        loud = sine(440, amplitude=0.9)
        compressed = compressor(loud, SAMPLE_RATE, threshold=0.3, ratio=8.0)
        self.assertLess(np.max(np.abs(compressed)), np.max(np.abs(loud)))

    def test_quiet_signal_unchanged(self) -> None:
        quiet = sine(440, amplitude=0.05)
        compressed = compressor(quiet, SAMPLE_RATE, threshold=0.5)
        np.testing.assert_allclose(compressed, quiet, atol=1e-6)

    def test_rejects_invalid_parameters(self) -> None:
        with self.assertRaises(ValueError):
            compressor(sine(440), SAMPLE_RATE, threshold=0.0)
        with self.assertRaises(ValueError):
            compressor(sine(440), SAMPLE_RATE, ratio=0.5)
        with self.assertRaises(ValueError):
            compressor(sine(440), SAMPLE_RATE, attack=0.0)


class ReverbTests(unittest.TestCase):
    def test_adds_tail_after_signal(self) -> None:
        impulse = np.zeros(2000, dtype=np.float32)
        impulse[0] = 1.0
        wet = reverb(impulse, SAMPLE_RATE, decay=0.6, mix=0.8)
        self.assertTrue(np.any(wet[500:] != 0.0))

    def test_zero_mix_is_dry(self) -> None:
        signal = sine(440)
        wet = reverb(signal, SAMPLE_RATE, mix=0.0)
        np.testing.assert_allclose(wet, signal, atol=1e-6)

    def test_rejects_invalid_parameters(self) -> None:
        with self.assertRaises(ValueError):
            reverb(sine(440), SAMPLE_RATE, decay=1.0)
        with self.assertRaises(ValueError):
            reverb(sine(440), SAMPLE_RATE, mix=1.5)
        with self.assertRaises(ValueError):
            reverb(sine(440), SAMPLE_RATE, delays_ms=())


class NoiseGateTests(unittest.TestCase):
    def test_silences_quiet_signal(self) -> None:
        quiet = sine(440, amplitude=0.001) * 0 + 0.0005
        gated = noise_gate(quiet, SAMPLE_RATE, threshold=0.01)
        self.assertLess(np.max(np.abs(gated)), 0.001)

    def test_lets_loud_signal_through(self) -> None:
        loud = sine(440, amplitude=0.5)
        gated = noise_gate(loud, SAMPLE_RATE, threshold=0.01)
        # Après le temps d’attaque, le gain doit être proche de 1.
        self.assertGreater(np.max(np.abs(gated[-1000:])), 0.4)

    def test_rejects_invalid_parameters(self) -> None:
        with self.assertRaises(ValueError):
            noise_gate(sine(440), SAMPLE_RATE, threshold=0.0)
        with self.assertRaises(ValueError):
            noise_gate(sine(440), SAMPLE_RATE, release=-1.0)


class MediaIoTests(unittest.TestCase):
    def test_wav_round_trip(self) -> None:
        signal = sine(440, amplitude=0.8)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.wav"
            write_audio(path, signal, SAMPLE_RATE)
            samples, rate = read_audio(path)
        self.assertEqual(rate, SAMPLE_RATE)
        self.assertEqual(samples.dtype, np.float32)
        self.assertEqual(samples.ndim, 1)
        np.testing.assert_allclose(samples, signal, atol=1e-3)

    def test_read_rejects_missing_file(self) -> None:
        with self.assertRaises(MediaIOError):
            read_audio("/chemin/inexistant.wav")

    def test_read_rejects_unsupported_format(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.xyz"
            path.write_bytes(b"data")
            with self.assertRaises(MediaIOError):
                read_audio(path)

    def test_read_rejects_corrupted_wav(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.wav"
            path.write_bytes(b"not a wav file at all")
            with self.assertRaises(MediaIOError):
                read_audio(path)

    def test_write_rejects_invalid_samples(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.wav"
            with self.assertRaises(ValueError):
                write_audio(path, np.ones((4, 2)), SAMPLE_RATE)
            with self.assertRaises(ValueError):
                write_audio(path, np.empty(0), SAMPLE_RATE)
            with self.assertRaises(ValueError):
                write_audio(path, sine(440), 0)
            with self.assertRaises(MediaIOError):
                write_audio(Path(directory) / "test.xyz", sine(440), SAMPLE_RATE)

    def test_read_stereo_wav_downmixed_to_mono(self) -> None:
        left = sine(440, amplitude=0.5)
        right = sine(440, amplitude=0.5)
        stereo = np.stack([left, right], axis=1)
        pcm = (stereo * 32767).astype("<i2")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "stereo.wav"
            with wave.open(str(path), "wb") as wav_file:
                wav_file.setnchannels(2)
                wav_file.setsampwidth(2)
                wav_file.setframerate(SAMPLE_RATE)
                wav_file.writeframes(pcm.tobytes())
            samples, rate = read_audio(path)
        self.assertEqual(samples.ndim, 1)
        self.assertEqual(rate, SAMPLE_RATE)
        np.testing.assert_allclose(samples, left, atol=1e-3)

    def test_compressed_round_trip_if_ffmpeg_available(self) -> None:
        import shutil

        if shutil.which("ffmpeg") is None:
            self.skipTest("ffmpeg non installé")
        signal = sine(440, amplitude=0.5)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.ogg"
            write_audio(path, signal, SAMPLE_RATE)
            samples, rate = read_audio(path)
        self.assertEqual(rate, SAMPLE_RATE)
        # Codec avec perte : corrélation élevée mais pas égalité exacte.
        correlation = np.corrcoef(samples[: len(signal)], signal)[0, 1]
        self.assertGreater(correlation, 0.95)


if __name__ == "__main__":
    unittest.main()
