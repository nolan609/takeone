"""Utilitaires pour écrire des fichiers WAV 16 bits."""

from pathlib import Path
import wave

import numpy as np


def write_wav(path: str | Path, samples: np.ndarray, sample_rate: int) -> None:
    """Écrit un tableau audio mono flottant dans un fichier WAV 16 bits."""
    if samples.ndim != 1:
        raise ValueError("Les échantillons doivent être un tableau mono.")
    if sample_rate <= 0:
        raise ValueError("La fréquence d’échantillonnage doit être positive.")

    pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(pcm.tobytes())
