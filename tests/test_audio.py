import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import numpy as np

from audio_engine import AudioEngine, AudioEngineError
from wav_utils import write_wav


class FakeInputStream:
    """Simulation d’une entrée qui fournit 0,1 seconde de signal."""

    def __init__(self, callback, samplerate, **kwargs) -> None:
        self.callback = callback
        self.samplerate = samplerate
        self.stopped = False
        self.closed = False

    def start(self) -> None:
        frames = self.samplerate // 10
        samples = np.linspace(-0.5, 0.5, frames, dtype=np.float32).reshape(-1, 1)
        self.callback(samples, frames, None, None)

    def stop(self) -> None:
        self.stopped = True

    def close(self) -> None:
        self.closed = True


class EmptyInputStream(FakeInputStream):
    def start(self) -> None:
        pass


class AudioEngineTests(unittest.TestCase):
    def test_pc_microphone_detection(self) -> None:
        devices = [
            (0, "HDA Intel PCH: ALC257 Analog (hw:1,0)"),
            (6, "Audio interne Stéréo analogique"),
            (7, "FluidSynth"),
        ]
        self.assertEqual(AudioEngine.pc_microphone_device(devices), 6)
        self.assertIsNone(AudioEngine.pc_microphone_device([(7, "FluidSynth")]))

    def test_record_then_export_wav(self) -> None:
        engine = AudioEngine()
        with patch("audio_engine.sd.InputStream", FakeInputStream):
            engine.start_recording(device_index=0, sample_rate=48000)
            self.assertTrue(engine.is_recording)
            engine.stop_recording()

        self.assertFalse(engine.is_recording)
        self.assertTrue(engine.has_recording)
        self.assertAlmostEqual(engine.duration, 0.1, places=3)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.wav"
            engine.export_wav(path)

            with wave.open(str(path), "rb") as wav_file:
                self.assertEqual(wav_file.getnchannels(), 1)
                self.assertEqual(wav_file.getsampwidth(), 2)
                self.assertEqual(wav_file.getframerate(), 48000)
                self.assertEqual(wav_file.getnframes(), 4800)
                pcm = np.frombuffer(wav_file.readframes(4800), dtype="<i2")
                self.assertGreater(np.max(np.abs(pcm)), 0)

        engine.close()

    def test_empty_recording_is_rejected(self) -> None:
        engine = AudioEngine()
        with patch("audio_engine.sd.InputStream", EmptyInputStream):
            engine.start_recording(device_index=0)
            with self.assertRaises(AudioEngineError):
                engine.stop_recording()
        self.assertFalse(engine.has_recording)
        engine.close()


class WavUtilsTests(unittest.TestCase):
    def test_samples_are_clipped_to_16_bits(self) -> None:
        samples = np.array([-2.0, -1.0, 0.0, 1.0, 2.0], dtype=np.float32)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "clip.wav"
            write_wav(path, samples, sample_rate=44100)
            with wave.open(str(path), "rb") as wav_file:
                pcm = np.frombuffer(wav_file.readframes(5), dtype="<i2")

        np.testing.assert_array_equal(pcm, [-32767, -32767, 0, 32767, 32767])

    def test_invalid_sample_rate_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            write_wav("invalide.wav", np.zeros(10, dtype=np.float32), 0)


if __name__ == "__main__":
    unittest.main()
