"""Lecture et écriture de fichiers audio (WAV natif, MP3/FLAC/OGG via ffmpeg)."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np

WAV_EXTENSIONS = {".wav"}
COMPRESSED_EXTENSIONS = {".mp3", ".flac", ".ogg", ".oga", ".opus", ".m4a", ".aac", ".wma"}


def _ffmpeg_env() -> dict[str, str]:
    """Évite que les bibliothèques de l’application perturbent ffmpeg."""
    environment = os.environ.copy()
    environment.pop("LD_LIBRARY_PATH", None)
    environment.pop("LD_PRELOAD", None)
    return environment


class MediaIOError(RuntimeError):
    """Erreur de lecture ou d’écriture de fichier audio."""


def _check_samples(samples: np.ndarray, sample_rate: int) -> np.ndarray:
    array = np.asarray(samples, dtype=np.float32)
    if array.ndim != 1:
        raise ValueError("Les échantillons doivent être un tableau mono (1 dimension).")
    if array.size == 0:
        raise ValueError("Le tableau d’échantillons ne doit pas être vide.")
    if not isinstance(sample_rate, (int, np.integer)) or sample_rate <= 0:
        raise ValueError("La fréquence d’échantillonnage doit être un entier positif.")
    return array


def _read_wav(path: Path) -> tuple[np.ndarray, int]:
    try:
        with wave.open(str(path), "rb") as wav_file:
            channels = wav_file.getnchannels()
            sample_width = wav_file.getsampwidth()
            sample_rate = wav_file.getframerate()
            raw = wav_file.readframes(wav_file.getnframes())
    except (wave.Error, EOFError) as exc:
        raise MediaIOError(f"Fichier WAV invalide ou corrompu : {path}") from exc

    dtypes = {1: np.uint8, 2: "<i2", 4: "<i4"}
    if sample_width not in dtypes:
        raise MediaIOError(f"Largeur d’échantillon WAV non supportée ({sample_width} octets) : {path}")

    data = np.frombuffer(raw, dtype=dtypes[sample_width]).astype(np.float64)
    if sample_width == 1:  # PCM 8 bits : non signé, centré sur 128
        data = (data - 128.0) / 128.0
    else:
        data /= float(2 ** (8 * sample_width - 1))

    if channels > 1:
        data = data.reshape(-1, channels).mean(axis=1)
    return data.astype(np.float32), int(sample_rate)


def _read_with_ffmpeg(path: Path) -> tuple[np.ndarray, int]:
    if shutil.which("ffmpeg") is None:
        raise MediaIOError("ffmpeg est requis pour lire les formats MP3/FLAC/OGG mais est introuvable.")
    with tempfile.TemporaryDirectory() as directory:
        tmp_wav = Path(directory) / "converted.wav"
        result = subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(path), str(tmp_wav)],
            capture_output=True,
            text=True,
            env=_ffmpeg_env(),
        )
        if result.returncode != 0 or not tmp_wav.exists():
            raise MediaIOError(f"ffmpeg n’a pas pu décoder {path} : {result.stderr.strip()}")
        return _read_wav(tmp_wav)


def read_audio(path: str | Path) -> tuple[np.ndarray, int]:
    """Lit un fichier audio et retourne (échantillons mono float32, sample_rate).

    Les WAV sont lus nativement avec le module wave ; les formats MP3, FLAC,
    OGG, etc. sont convertis via ffmpeg. Les fichiers multi-canaux sont
    downmixés en mono en faisant la moyenne des canaux.
    """
    audio_path = Path(path)
    if not audio_path.exists():
        raise MediaIOError(f"Fichier introuvable : {audio_path}")
    if not audio_path.is_file():
        raise MediaIOError(f"Le chemin n’est pas un fichier : {audio_path}")

    extension = audio_path.suffix.lower()
    if extension in WAV_EXTENSIONS:
        return _read_wav(audio_path)
    if extension in COMPRESSED_EXTENSIONS:
        return _read_with_ffmpeg(audio_path)
    raise MediaIOError(f"Format non supporté ({extension or 'sans extension'}) : {audio_path}")


def _write_wav(path: Path, samples: np.ndarray, sample_rate: int) -> None:
    pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(pcm.tobytes())


def _write_with_ffmpeg(path: Path, samples: np.ndarray, sample_rate: int) -> None:
    if shutil.which("ffmpeg") is None:
        raise MediaIOError("ffmpeg est requis pour écrire les formats MP3/FLAC/OGG mais est introuvable.")
    raw = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2").tobytes()
    result = subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "s16le", "-ac", "1", "-ar", str(sample_rate), "-i", "pipe:0",
            str(path),
        ],
        input=raw,
        capture_output=True,
        env=_ffmpeg_env(),
    )
    if result.returncode != 0:
        raise MediaIOError(
            f"ffmpeg n’a pas pu encoder {path} : {result.stderr.decode(errors='replace').strip()}"
        )


def write_audio(path: str | Path, samples: np.ndarray, sample_rate: int) -> None:
    """Écrit un signal mono dans un fichier audio.

    Les fichiers .wav sont écrits en PCM 16 bits avec le module wave ;
    les autres extensions supportées (MP3, FLAC, OGG, ...) passent par ffmpeg.
    Les échantillons sont écrêtés dans l’intervalle [-1, 1].
    """
    array = _check_samples(samples, sample_rate)
    audio_path = Path(path)
    if audio_path.exists() and not audio_path.is_file():
        raise MediaIOError(f"Le chemin n’est pas un fichier : {audio_path}")

    extension = audio_path.suffix.lower()
    if extension in WAV_EXTENSIONS:
        _write_wav(audio_path, array, int(sample_rate))
    elif extension in COMPRESSED_EXTENSIONS:
        _write_with_ffmpeg(audio_path, array, int(sample_rate))
    else:
        raise MediaIOError(f"Format non supporté ({extension or 'sans extension'}) : {audio_path}")
