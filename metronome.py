"""Métronome audio simple et précis, sans dépendance externe."""

from __future__ import annotations

import numpy as np
import sounddevice as sd


class MetronomeError(RuntimeError):
    """Erreur compréhensible par l’interface."""


def click_pattern(
    sample_rate: int,
    bpm: float = 120.0,
    beats_per_bar: int = 4,
    duration: float = 0.045,
) -> np.ndarray:
    """Crée un motif de clics sur une mesure, avec un accent sur le premier temps."""
    if sample_rate <= 0 or bpm <= 0 or beats_per_bar <= 0 or duration <= 0:
        raise ValueError("Les paramètres du métronome doivent être positifs.")
    beat_frames = int(round(sample_rate * 60.0 / bpm))
    bar_frames = beat_frames * beats_per_bar
    pattern = np.zeros(bar_frames, dtype=np.float32)
    click_frames = max(1, int(round(sample_rate * duration)))
    time = np.arange(click_frames, dtype=np.float32) / sample_rate
    envelope = np.exp(-time * 55.0).astype(np.float32)
    for beat in range(beats_per_bar):
        frequency = 1760.0 if beat == 0 else 1320.0
        click = np.sin(2 * np.pi * frequency * time).astype(np.float32) * envelope
        click *= 0.9 if beat == 0 else 0.55
        start = beat * beat_frames
        pattern[start : start + click_frames] += click[: max(0, bar_frames - start)]
    return pattern


class MetronomeEngine:
    def __init__(self) -> None:
        self._stream: sd.OutputStream | None = None
        self._pattern = np.empty(0, dtype=np.float32)
        self._position = 0
        self.bpm = 120.0
        self.beats_per_bar = 4
        self.sample_rate = 48000
        self.volume = 0.35

    @property
    def is_playing(self) -> bool:
        return self._stream is not None

    def start(
        self,
        bpm: float | None = None,
        output_device: int | None = None,
        latency: float | None = None,
    ) -> None:
        if self.is_playing:
            self.stop()
        if bpm is not None:
            if bpm <= 0:
                raise MetronomeError("Le tempo doit être positif.")
            self.bpm = float(bpm)
        try:
            self._pattern = click_pattern(self.sample_rate, self.bpm, self.beats_per_bar)
            self._position = 0
            options = {
                "device": output_device,
                "samplerate": self.sample_rate,
                "channels": 1,
                "dtype": "float32",
                "callback": self._callback,
            }
            if latency is not None:
                options["latency"] = latency
            self._stream = sd.OutputStream(**options)
            self._stream.start()
        except Exception as exc:
            self._stream = None
            raise MetronomeError("Impossible de démarrer le métronome.") from exc

    def _callback(self, outdata: np.ndarray, frames: int, time_info, status) -> None:
        if self._pattern.size == 0:
            outdata.fill(0)
            return
        indices = (self._position + np.arange(frames)) % self._pattern.size
        outdata[:, 0] = self._pattern[indices] * self.volume
        self._position = (self._position + frames) % self._pattern.size

    def stop(self) -> None:
        stream = self._stream
        self._stream = None
        if stream is not None:
            try:
                stream.stop()
            finally:
                stream.close()
        self._position = 0

    def close(self) -> None:
        self.stop()
