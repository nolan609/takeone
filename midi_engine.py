"""Enregistrement et lecture MIDI via les outils de séquenceur ALSA."""

from __future__ import annotations

import copy
import re
import signal
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

import mido

from soundfonts import (
    SALAMANDER_BASS_ROUTER_CONFIG,
    fluidsynth_environment,
    fluidsynth_executable,
    get_soundfont,
    resolve_soundfont,
)


class MidiEngineError(RuntimeError):
    """Erreur MIDI compréhensible par l’interface utilisateur."""


@dataclass(frozen=True)
class MidiDevice:
    address: str
    name: str


def is_virtual_midi_through(device: MidiDevice) -> bool:
    return "midi through" in device.name.casefold()


def preferred_input_device(devices: list[MidiDevice]) -> MidiDevice | None:
    """Privilégie un clavier réel plutôt que le port virtuel Midi Through."""
    if not devices:
        return None
    return next((device for device in devices if not is_virtual_midi_through(device)), devices[0])


def resolve_input_port(devices: list[MidiDevice], selected: str | None) -> MidiDevice:
    """Port à utiliser pour enregistrer à partir de la sélection de l'utilisateur.

    Le port virtuel Midi Through ne reçoit rien tant qu'aucun clavier n'y est
    routé : on lui préfère un vrai clavier lorsqu'il est disponible, et on
    explique le problème lorsqu'il est le seul port proposé.
    """
    if not devices:
        raise MidiEngineError(
            "Aucun clavier MIDI détecté. Connecte ton clavier en USB puis clique sur Actualiser."
        )
    selected_device = next((device for device in devices if device.address == selected), None)
    if selected_device is not None and not is_virtual_midi_through(selected_device):
        return selected_device
    preferred = preferred_input_device(devices)
    if preferred is not None and not is_virtual_midi_through(preferred):
        return preferred
    raise MidiEngineError(
        "« Midi Through » est un port virtuel : aucun clavier n'y est connecté. "
        "Sélectionne ton clavier dans « Clavier / entrée », puis clique sur Actualiser."
    )


def parse_midi_devices(output: str) -> list[MidiDevice]:
    """Lit la liste produite par arecordmidi/aplaymidi."""
    devices: list[MidiDevice] = []
    for line in output.splitlines():
        match = re.match(r"^\s*(\d+:\d+)\s+(.+?)\s*$", line)
        if not match:
            continue
        address, names = match.groups()
        # Le timer et les notifications ALSA ne sont pas des claviers utile.
        if address in {"0:0", "0:1"}:
            continue
        parts = [part.strip() for part in re.split(r"\s{2,}", names) if part.strip()]
        name = " — ".join(parts) if parts else names.strip()
        devices.append(MidiDevice(address, name))
    return devices


def note_name(number: int) -> str:
    names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    return f"{names[number % 12]}{number // 12 - 1}"


def contains_midi_events(midi: mido.MidiFile) -> bool:
    return any(
        not message.is_meta
        for track in midi.tracks
        for message in track
    )


class MidiEngine:
    def __init__(self) -> None:
        self._record_process: subprocess.Popen | None = None
        self._playback_process: subprocess.Popen | None = None
        self._monitor_process: subprocess.Popen | None = None
        self._monitor_soundfont: str | None = None
        self._record_dir: tempfile.TemporaryDirectory | None = None
        self._playback_dir: tempfile.TemporaryDirectory | None = None
        self._record_path: Path | None = None
        self._midi: mido.MidiFile | None = None
        self._recording = False
        self._record_started = 0.0
        self._playback_started = 0.0

    @staticmethod
    def _list_devices(command: list[str]) -> list[MidiDevice]:
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
        except FileNotFoundError as exc:
            raise MidiEngineError(
                "Les outils MIDI ALSA sont absents. Installe le paquet alsa-utils."
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise MidiEngineError("La détection des périphériques MIDI a expiré.") from exc
        if result.returncode != 0:
            detail = result.stderr.strip() or result.stdout.strip()
            raise MidiEngineError(detail or "Impossible de détecter les périphériques MIDI.")
        return parse_midi_devices(result.stdout)

    @classmethod
    def input_devices(cls) -> list[MidiDevice]:
        return cls._list_devices(["arecordmidi", "-l"])

    @classmethod
    def output_devices(cls) -> list[MidiDevice]:
        return cls._list_devices(["aplaymidi", "-l"])

    @property
    def is_recording(self) -> bool:
        return self._recording

    @property
    def has_recording(self) -> bool:
        return self._midi is not None

    @property
    def midi_file(self) -> mido.MidiFile | None:
        return self._midi

    def set_midi_file(self, midi: mido.MidiFile) -> None:
        self.stop_playback()
        self._midi = midi if contains_midi_events(midi) else None

    def set_notes(self, notes) -> None:
        """Remplace les notes en conservant le tempo du fichier courant."""
        from midi_utils import notes_to_midi

        self.set_midi_file(notes_to_midi(notes, template=self._midi))

    def clear_midi(self) -> None:
        self.stop_playback()
        self._midi = None

    def import_midi_file(self, path: str | Path) -> None:
        try:
            midi = mido.MidiFile(path)
        except Exception as exc:
            raise MidiEngineError("Impossible de lire ce fichier MIDI.") from exc
        self.set_midi_file(midi)

    def quantize(self, grid: float = 0.25) -> int:
        if self._midi is None:
            raise MidiEngineError("Enregistre ou importe d’abord des notes MIDI.")
        from midi_utils import midi_file_to_notes, notes_to_midi, quantize_notes

        notes = midi_file_to_notes(self._midi)
        quantized = quantize_notes(notes, grid)
        self.set_midi_file(notes_to_midi(quantized, template=self._midi))
        return len(quantized)

    def notes(self):
        if self._midi is None:
            return []
        from midi_utils import midi_file_to_notes

        return midi_file_to_notes(self._midi)

    @property
    def duration(self) -> float:
        return self._midi.length if self._midi is not None else 0.0

    @property
    def recording_elapsed(self) -> float:
        if not self._recording:
            return 0.0
        return time.monotonic() - self._record_started

    @property
    def is_playing(self) -> bool:
        return self._playback_process is not None and self._playback_process.poll() is None

    @property
    def is_monitoring(self) -> bool:
        return self._monitor_process is not None and self._monitor_process.poll() is None

    @property
    def playback_elapsed(self) -> float:
        if self._playback_process is None:
            return 0.0
        return min(time.monotonic() - self._playback_started, self.duration)

    @property
    def note_names(self) -> list[str]:
        if self._midi is None:
            return []
        notes = sorted(
            {
                message.note
                for track in self._midi.tracks
                for message in track
                if message.type == "note_on" and message.velocity > 0
            }
        )
        return [note_name(note) for note in notes]

    def _soundfont_command(self, soundfont: str, monitor: bool = False) -> list[str]:
        path = resolve_soundfont(soundfont)
        if path is None:
            raise MidiEngineError("Ce soundfont est introuvable. Vérifie les fichiers du dossier soundfonts.")
        executable = fluidsynth_executable()
        if executable is None:
            raise MidiEngineError(
                "FluidSynth est requis pour jouer un soundfont. Il est inclus dans le dossier local .deps de TakeOne."
            )
        command = [executable, "-a", "pulseaudio", "-m", "alsa_seq", "-g", "0.5"]
        if soundfont == "salamander-c5":
            # Compensation adoucie des graves (vélocité max ×1.2), sans modifier
            # le MIDI stocké, pour garder une dynamique naturelle au clavier.
            command.extend(["-f", str(SALAMANDER_BASS_ROUTER_CONFIG)])
        if monitor:
            command.extend(["-o", "midi.autoconnect=1", "-p", "TakeOne"])
        else:
            command.extend(["-i", "-n"])
        command.append(str(path))
        return command

    def _start_soundfont_monitor(self, soundfont: str) -> None:
        command = self._soundfont_command(soundfont, monitor=True)
        try:
            process = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                env=fluidsynth_environment(),
            )
        except Exception as exc:
            raise MidiEngineError("Impossible de démarrer la surveillance avec ce soundfont.") from exc
        self._monitor_process = process
        self._monitor_soundfont = soundfont
        time.sleep(0.2)
        if process.poll() is not None:
            detail = self._read_stderr(process)
            self._release_monitor_resources()
            raise MidiEngineError(
                detail or "FluidSynth n’a pas pu ouvrir la surveillance MIDI."
            )
        option = get_soundfont(soundfont)
        if option is not None and process.stdin is not None:
            try:
                for channel in range(16):
                    process.stdin.write(f"prog {channel} {option.program}\n")
                process.stdin.flush()
            except (OSError, ValueError) as exc:
                self._stop_process(process)
                self._release_monitor_resources()
                raise MidiEngineError("Impossible de sélectionner le preset du soundfont.") from exc

    def start_monitor(self, soundfont: str) -> None:
        """Ecoute le clavier en direct sans enregistrer de notes."""
        if self._recording or self.is_playing:
            raise MidiEngineError("Arrête la lecture ou l’enregistrement avant de changer l’écoute.")
        if self.is_monitoring:
            if self._monitor_soundfont == soundfont:
                return
            self.stop_monitor()
        self._start_soundfont_monitor(soundfont)

    def stop_monitor(self) -> None:
        self._stop_soundfont_monitor()

    def _stop_soundfont_monitor(self) -> None:
        process = self._monitor_process
        try:
            if process is not None:
                self._stop_process(process)
        finally:
            self._release_monitor_resources()

    def start_recording(self, port: str, soundfont: str | None = None) -> None:
        if self._recording:
            raise MidiEngineError("Un enregistrement MIDI est déjà en cours.")
        self.stop_playback()
        if soundfont is None or not self.is_monitoring or self._monitor_soundfont != soundfont:
            self.stop_monitor()

        directory = tempfile.TemporaryDirectory(prefix="mon-studio-midi-")
        path = Path(directory.name) / "recording.mid"
        try:
            process = subprocess.Popen(
                ["arecordmidi", "-p", port, str(path)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
            )
        except FileNotFoundError as exc:
            directory.cleanup()
            raise MidiEngineError(
                "L’outil arecordmidi est absent. Installe le paquet alsa-utils."
            ) from exc
        except Exception as exc:
            directory.cleanup()
            raise MidiEngineError("Impossible de démarrer l’enregistrement MIDI.") from exc

        self._record_process = process
        self._record_dir = directory
        self._record_path = path
        self._recording = True
        self._record_started = time.monotonic()

        # Donne au séquenceur le temps d’ouvrir et de souscrire au port.
        time.sleep(0.15)
        if process.poll() is not None:
            detail = self._read_stderr(process)
            self._release_record_resources()
            raise MidiEngineError(
                detail or "Impossible d’ouvrir ce port MIDI. Vérifie le câble et le clavier."
            )

        if soundfont is not None and not self.is_monitoring:
            try:
                self._start_soundfont_monitor(soundfont)
            except Exception:
                self._stop_process(process)
                self._release_record_resources()
                raise

    def stop_recording(self) -> None:
        if not self._recording or self._record_process is None or self._record_path is None:
            raise MidiEngineError("Aucun enregistrement MIDI n’est en cours.")

        process = self._record_process
        path = self._record_path
        try:
            # SIGINT permet à arecordmidi de finaliser correctement le fichier.
            self._stop_process(process, graceful=True)
            if not path.exists():
                detail = self._read_stderr(process)
                raise MidiEngineError(detail or "Le fichier MIDI n’a pas pu être créé.")
            try:
                midi = mido.MidiFile(path)
            except Exception as exc:
                raise MidiEngineError("Le fichier MIDI enregistré est illisible.") from exc
            if not contains_midi_events(midi):
                raise MidiEngineError(
                    "Aucune note MIDI n’a été capturée. Joue du clavier pendant l’enregistrement."
                )
            self._midi = midi
        finally:
            try:
                self._stop_soundfont_monitor()
            finally:
                self._release_record_resources()

    def _midi_with_soundfont_program(
        self, midi: mido.MidiFile, soundfont: str
    ) -> mido.MidiFile:
        option = get_soundfont(soundfont)
        if option is None:
            raise MidiEngineError("Ce soundfont est inconnu.")
        prepared = copy.deepcopy(midi)
        if not prepared.tracks:
            prepared.tracks.append(mido.MidiTrack())
        # Les soundfonts Saint James utilisent le preset GM de leur instrument.
        for channel in range(16):
            prepared.tracks[0].insert(
                0,
                mido.Message(
                    "program_change",
                    channel=channel,
                    program=option.program,
                    time=0,
                ),
            )
        return prepared

    def _save_playback_midi(self, path: Path, soundfont: str | None) -> None:
        if soundfont is None:
            self._midi.save(path)
            return
        self._midi_with_soundfont_program(self._midi, soundfont).save(path)

    def start_playback(self, port: str | None = None, soundfont: str | None = None) -> None:
        if self._recording:
            raise MidiEngineError("Arrête l’enregistrement MIDI avant la lecture.")
        if self._midi is None:
            raise MidiEngineError("Enregistre d’abord des notes MIDI.")
        if self._midi.length <= 0:
            raise MidiEngineError("La prise MIDI est trop courte pour être lue.")
        if soundfont is None and not port:
            raise MidiEngineError("Sélectionne une sortie MIDI ou un soundfont.")
        self.stop_monitor()
        self.stop_playback()

        directory = tempfile.TemporaryDirectory(prefix="mon-studio-midi-play-")
        path = Path(directory.name) / "playback.mid"
        try:
            self._save_playback_midi(path, soundfont)
        except Exception as exc:
            directory.cleanup()
            raise MidiEngineError("Impossible de préparer la lecture MIDI.") from exc
        try:
            popen_options = {
                "stdout": subprocess.DEVNULL,
                "stderr": subprocess.PIPE,
                "text": True,
            }
            if soundfont is not None:
                command = self._soundfont_command(soundfont)
                command.append(str(path))
                popen_options["env"] = fluidsynth_environment()
            else:
                command = ["aplaymidi", "-p", port, str(path)]
            process = subprocess.Popen(command, **popen_options)
        except MidiEngineError:
            directory.cleanup()
            raise
        except FileNotFoundError as exc:
            directory.cleanup()
            if soundfont is not None:
                raise MidiEngineError("FluidSynth est introuvable pour lire ce soundfont.") from exc
            raise MidiEngineError(
                "L’outil aplaymidi est absent. Installe le paquet alsa-utils."
            ) from exc
        except Exception as exc:
            directory.cleanup()
            raise MidiEngineError("Impossible de préparer la lecture MIDI.") from exc

        self._playback_process = process
        self._playback_dir = directory
        self._playback_started = time.monotonic()
        time.sleep(0.1)
        if process.poll() is not None:
            detail = self._read_stderr(process)
            self._release_playback_resources()
            raise MidiEngineError(
                detail or "Impossible d’ouvrir la sortie MIDI. Vérifie la connexion du clavier."
            )

    def stop_playback(self) -> None:
        process = self._playback_process
        try:
            if process is not None:
                self._stop_process(process)
        finally:
            self._release_playback_resources()

    def export_midi(self, path: str | Path) -> None:
        if self._midi is None:
            raise MidiEngineError("Enregistre d’abord des notes MIDI avant de les exporter.")
        try:
            self._midi.save(path)
        except Exception as exc:
            raise MidiEngineError("Impossible d’exporter le fichier MIDI.") from exc

    def close(self) -> None:
        try:
            if self._record_process is not None:
                try:
                    self._stop_process(self._record_process)
                finally:
                    self._release_record_resources()
        finally:
            try:
                self._stop_soundfont_monitor()
            finally:
                self.stop_playback()

    @staticmethod
    def _stop_process(process: subprocess.Popen, graceful: bool = False) -> None:
        if process.poll() is None:
            try:
                if graceful:
                    process.send_signal(signal.SIGINT)
                else:
                    process.terminate()
            except ProcessLookupError:
                pass
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=2)

    @staticmethod
    def _read_stderr(process: subprocess.Popen) -> str:
        if process.stderr is None:
            return ""
        try:
            return (process.stderr.read() or "").strip()
        except (OSError, ValueError):
            return ""

    def _release_record_resources(self) -> None:
        self._record_process = None
        self._record_path = None
        self._recording = False
        if self._record_dir is not None:
            self._record_dir.cleanup()
            self._record_dir = None

    def _release_playback_resources(self) -> None:
        self._playback_process = None
        if self._playback_dir is not None:
            self._playback_dir.cleanup()
            self._playback_dir = None

    def _release_monitor_resources(self) -> None:
        process = self._monitor_process
        self._monitor_process = None
        self._monitor_soundfont = None
        if process is not None:
            stdin = getattr(process, "stdin", None)
            if stdin is not None:
                try:
                    stdin.close()
                except (OSError, ValueError):
                    pass
