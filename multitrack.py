"""Mixage de pistes audio mono, avec offsets, volume, mute et solo."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


class TrackError(RuntimeError):
    """Erreur de piste ou de mixage."""


@dataclass
class Track:
    name: str
    samples: np.ndarray
    sample_rate: int
    offset: float = 0.0
    volume: float = 1.0
    muted: bool = False
    solo: bool = False

    def __post_init__(self) -> None:
        self.samples = np.ascontiguousarray(self.samples, dtype=np.float32)
        if self.samples.ndim != 1 or self.sample_rate <= 0 or self.offset < 0:
            raise TrackError("Piste audio invalide.")
        self.volume = float(np.clip(self.volume, 0.0, 2.0))

    @property
    def duration(self) -> float:
        return self.samples.size / self.sample_rate

    @property
    def end(self) -> float:
        return self.offset + self.duration


class TrackMixer:
    def __init__(self) -> None:
        self.tracks: list[Track] = []

    def add_track(self, track: Track) -> Track:
        self.tracks.append(track)
        return track

    def remove_track(self, track: Track) -> None:
        self.tracks.remove(track)

    def clear(self) -> None:
        self.tracks.clear()

    @property
    def duration(self) -> float:
        return max((track.end for track in self.tracks), default=0.0)

    @staticmethod
    def _resample(samples: np.ndarray, source_rate: int, target_rate: int) -> np.ndarray:
        if source_rate == target_rate or samples.size == 0:
            return samples
        target_size = max(1, int(round(samples.size * target_rate / source_rate)))
        source_positions = np.arange(samples.size, dtype=np.float64) / source_rate
        target_positions = np.arange(target_size, dtype=np.float64) / target_rate
        return np.interp(target_positions, source_positions, samples).astype(np.float32)

    def mixdown(self, sample_rate: int = 48000) -> np.ndarray:
        if sample_rate <= 0:
            raise TrackError("La fréquence d’échantillonnage doit être positive.")
        if not self.tracks:
            return np.empty(0, dtype=np.float32)
        any_solo = any(track.solo for track in self.tracks)
        output = np.zeros(int(round(self.duration * sample_rate)), dtype=np.float32)
        for track in self.tracks:
            if track.muted or (any_solo and not track.solo) or track.samples.size == 0:
                continue
            samples = self._resample(track.samples, track.sample_rate, sample_rate)
            start = int(round(track.offset * sample_rate))
            end = min(output.size, start + samples.size)
            if end > start:
                output[start:end] += samples[: end - start] * track.volume
        return np.clip(output, -1.0, 1.0).astype(np.float32)
