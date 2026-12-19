"""Moteur d’enregistrement et de lecture audio mono."""

from __future__ import annotations

import threading
import time
import wave
from pathlib import Path

import numpy as np
import sounddevice as sd

from wav_utils import write_wav


class AudioEngineError(RuntimeError):
    """Erreur audio compréhensible par l’interface utilisateur."""


class AudioEngine:
    def __init__(self) -> None:
        self._record_stream: sd.InputStream | None = None
        self._playback_stream: sd.OutputStream | None = None
        self._record_chunks: list[np.ndarray] = []
        self._record_lock = threading.Lock()
        self._playback_lock = threading.Lock()
        self._recording = False
        self._record_started = 0.0
        self._record_sample_rate = 48000
        self._audio = np.empty(0, dtype=np.float32)
        self._audio_sample_rate = 48000
        self._playback_position = 0
        self._playback_volume = 0.8
        self._peak_level = 0.0
        self._clipping = False

    @staticmethod
    def input_devices() -> list[tuple[int, str]]:
        """Retourne les entrées audio sous la forme (index, nom)."""
        try:
            devices = sd.query_devices()
        except Exception as exc:
            raise AudioEngineError(
                "Impossible d’accéder au système audio. Vérifie que PipeWire ou PulseAudio est actif."
            ) from exc

        return [
            (index, device["name"])
            for index, device in enumerate(devices)
            if device["max_input_channels"] > 0
        ]

    @staticmethod
    def output_devices() -> list[tuple[int, str]]:
        """Retourne les sorties audio disponibles."""
        try:
            devices = sd.query_devices()
        except Exception as exc:
            raise AudioEngineError("Impossible d’accéder aux sorties audio.") from exc
        return [
            (index, device["name"])
            for index, device in enumerate(devices)
            if device["max_output_channels"] > 0
        ]

    @classmethod
    def pc_microphone_device(
        cls, devices: list[tuple[int, str]] | None = None
    ) -> int | None:
        """Trouve le microphone intégré du PC, sans câble externe."""
        if devices is None:
            devices = cls.input_devices()

        # Privilégie le nom PipeWire « Audio interne », puis les noms matériel courants.
        preferred_markers = (
            "audio interne",
            "built-in",
            "internal microphone",
            "integrated microphone",
            "microphone interne",
        )
        hardware_markers = ("hda intel", "alc", "realtek", "integrated")
        for markers in (preferred_markers, hardware_markers):
            for index, name in devices:
                normalized = name.casefold()
                if any(marker in normalized for marker in markers):
                    return index
        return None

    @property
    def is_recording(self) -> bool:
        return self._recording

    @property
    def has_recording(self) -> bool:
        return self._audio.size > 0

    @property
    def duration(self) -> float:
        return self._audio.size / self._audio_sample_rate

    @property
    def audio_samples(self) -> np.ndarray:
        return self._audio.copy()

    @property
    def sample_rate(self) -> int:
        return self._audio_sample_rate

    @property
    def peak_level(self) -> float:
        """Dernier niveau de pic mesuré, entre 0 et 1."""
        return self._peak_level

    @property
    def clipping(self) -> bool:
        return self._clipping

    def set_audio_samples(self, samples: np.ndarray, sample_rate: int) -> None:
        if self._recording:
            raise AudioEngineError("Arrête l’enregistrement avant de modifier le son.")
        array = np.asarray(samples, dtype=np.float32)
        if array.ndim != 1:
            raise AudioEngineError("Les échantillons doivent être un tableau mono.")
        if sample_rate <= 0:
            raise AudioEngineError("La fréquence d’échantillonnage doit être positive.")
        self.stop_playback()
        self._audio = np.ascontiguousarray(array, dtype=np.float32)
        self._audio_sample_rate = int(sample_rate)
        self._playback_position = 0
        self._peak_level = 0.0
        self._clipping = False

    @property
    def recording_elapsed(self) -> float:
        if not self._recording:
            return 0.0
        return time.monotonic() - self._record_started

    @property
    def is_playing(self) -> bool:
        return (
            self._playback_stream is not None
            and self._playback_position < self._audio.size
        )

    @property
    def playback_elapsed(self) -> float:
        return self._playback_position / self._audio_sample_rate

    def set_playback_volume(self, volume: float) -> None:
        self._playback_volume = float(np.clip(volume, 0.0, 1.0))

    def start_recording(
        self,
        device_index: int,
        sample_rate: int = 48000,
        latency: float | None = None,
    ) -> None:
        if self._recording:
            raise AudioEngineError("Un enregistrement est déjà en cours.")
        self.stop_playback()

        with self._record_lock:
            self._record_chunks = []
        self._record_sample_rate = sample_rate
        self._record_started = time.monotonic()
        self._peak_level = 0.0
        self._clipping = False

        try:
            stream_options = {
                "device": device_index,
                "samplerate": sample_rate,
                "channels": 1,
                "dtype": "float32",
                "callback": self._record_callback,
            }
            if latency is not None:
                stream_options["latency"] = latency
            stream = sd.InputStream(**stream_options)
            self._record_stream = stream
            self._recording = True
            stream.start()
        except Exception as exc:
            self._recording = False
            if self._record_stream is not None:
                self._record_stream.close()
                self._record_stream = None
            raise AudioEngineError(
                "Impossible d’ouvrir l’entrée audio. Vérifie le périphérique, "
                "sa fréquence d’échantillonnage et les autorisations du microphone."
            ) from exc

    def stop_recording(self) -> None:
        if not self._recording or self._record_stream is None:
            raise AudioEngineError("Aucun enregistrement n’est en cours.")

        stream = self._record_stream
        self._recording = False
        try:
            stream.stop()
        finally:
            stream.close()
            self._record_stream = None

        with self._record_lock:
            chunks = list(self._record_chunks)

        if not chunks:
            raise AudioEngineError("Aucun son n’a été capturé. Réessaie en parler ou jouer.")

        self._audio = np.concatenate(chunks).astype(np.float32, copy=False)
        self._audio_sample_rate = self._record_sample_rate
        self._playback_position = 0

    def _record_callback(self, indata: np.ndarray, frames: int, time_info, status) -> None:
        if status:
            # Un dépassement de tampon peut réduire la qualité, sans arrêter le flux.
            pass
        if indata.size:
            peak = float(np.max(np.abs(indata)))
            self._peak_level = max(self._peak_level, peak)
            self._clipping = self._clipping or peak >= 0.999
        with self._record_lock:
            self._record_chunks.append(indata[:, 0].copy())

    def start_playback(
        self,
        output_device: int | None = None,
        latency: float | None = None,
    ) -> None:
        if self._recording:
            raise AudioEngineError("Arrête l’enregistrement avant la lecture.")
        if not self.has_recording:
            raise AudioEngineError("Enregistre d’abord un son.")
        self.stop_playback()
        self._peak_level = 0.0
        self._clipping = False

        audio = self._audio.copy()
        sample_rate = self._audio_sample_rate
        with self._playback_lock:
            self._playback_position = 0

        def playback_callback(outdata: np.ndarray, frames: int, time_info, status) -> None:
            if status:
                pass
            with self._playback_lock:
                start = self._playback_position
                chunk = audio[start : start + frames]
                self._playback_position = min(start + frames, audio.size)

            if chunk.size < frames:
                chunk = np.pad(chunk, (0, frames - chunk.size))
            outdata[:, 0] = chunk * self._playback_volume
            if outdata.size:
                peak = float(np.max(np.abs(outdata)))
                self._peak_level = max(self._peak_level, peak)
                self._clipping = self._clipping or peak >= 0.999

        stream = None
        try:
            stream_options = {
                "device": output_device,
                "samplerate": sample_rate,
                "channels": 1,
                "dtype": "float32",
                "callback": playback_callback,
            }
            if latency is not None:
                stream_options["latency"] = latency
            stream = sd.OutputStream(**stream_options)
            self._playback_stream = stream
            stream.start()
        except Exception as exc:
            if stream is not None:
                try:
                    stream.close()
                except Exception:
                    pass
            self._playback_stream = None
            raise AudioEngineError(
                "Impossible de lire le son. Vérifie le périphérique de sortie audio."
            ) from exc

    def stop_playback(self) -> None:
        stream = self._playback_stream
        self._playback_stream = None
        try:
            if stream is not None:
                try:
                    stream.stop()
                finally:
                    stream.close()
        finally:
            with self._playback_lock:
                self._playback_position = 0

    def load_wav(self, path: str | Path) -> None:
        """Charge un fichier WAV dans le moteur pour une lecture dans la bibliothèque."""
        if self._recording:
            raise AudioEngineError("Arrête l’enregistrement avant de charger un fichier.")

        try:
            with wave.open(str(path), "rb") as wav_file:
                channels = wav_file.getnchannels()
                sample_width = wav_file.getsampwidth()
                sample_rate = wav_file.getframerate()
                raw = wav_file.readframes(wav_file.getnframes())

            if sample_width == 1:
                samples = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
            elif sample_width == 2:
                samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
            elif sample_width == 4:
                samples = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
            else:
                raise AudioEngineError("Ce format WAV n’est pas pris en charge.")

            if channels > 1:
                samples = samples.reshape(-1, channels).mean(axis=1)
            samples = np.ascontiguousarray(samples, dtype=np.float32)
        except AudioEngineError:
            raise
        except (OSError, wave.Error, EOFError, ValueError) as exc:
            raise AudioEngineError("Impossible de lire ce fichier WAV.") from exc

        self.stop_playback()
        self._audio = samples
        self._audio_sample_rate = sample_rate
        self._playback_position = 0

    def load_audio(self, path: str | Path) -> None:
        """Charge un fichier audio pris en charge par Mon Studio."""
        if self._recording:
            raise AudioEngineError("Arrête l’enregistrement avant de charger un fichier.")
        try:
            from media_io import read_audio

            samples, sample_rate = read_audio(path)
        except Exception as exc:
            raise AudioEngineError("Impossible de lire ce fichier audio.") from exc
        self.stop_playback()
        self._audio = np.ascontiguousarray(samples, dtype=np.float32)
        self._audio_sample_rate = int(sample_rate)
        self._playback_position = 0
        self._peak_level = 0.0
        self._clipping = False

    def export_audio(self, path: str | Path) -> None:
        """Exporte la prise en WAV, MP3, FLAC ou OGG selon l’extension."""
        if not self.has_recording:
            raise AudioEngineError("Enregistre d’abord un son avant de l’exporter.")
        try:
            from media_io import write_audio

            write_audio(path, self._audio, self._audio_sample_rate)
        except Exception as exc:
            raise AudioEngineError("Impossible d’exporter ce fichier audio.") from exc

    def clear_audio(self) -> None:
        if self._recording:
            raise AudioEngineError("Arrête l’enregistrement avant d’effacer le son.")
        self.stop_playback()
        self._audio = np.empty(0, dtype=np.float32)
        self._playback_position = 0
        self._peak_level = 0.0
        self._clipping = False

    def export_wav(self, path: str | Path) -> None:
        if not self.has_recording:
            raise AudioEngineError("Enregistre d’abord un son avant de l’exporter.")
        write_wav(path, self._audio, self._audio_sample_rate)

    def close(self) -> None:
        """Libère les flux audio sans conserver un enregistrement inachevé."""
        try:
            if self._record_stream is not None:
                stream = self._record_stream
                self._recording = False
                self._record_stream = None
                try:
                    stream.stop()
                finally:
                    stream.close()
        finally:
            self.stop_playback()
