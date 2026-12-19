"""Bibliothèque persistante des enregistrements MIDI de TakeOne."""

from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path

import mido


class MidiLibraryError(RuntimeError):
    """Erreur de bibliothèque MIDI compréhensible par l’interface."""


@dataclass(frozen=True)
class MidiLibraryEntry:
    path: Path
    name: str
    duration: float
    modified: float
    folder: str = ""  # Dossier relatif à la bibliothèque, "" = racine.

    @property
    def relative_path(self) -> str:
        """Chemin de la prise relatif à la bibliothèque, au format POSIX."""
        return f"{self.folder}/{self.path.name}" if self.folder else self.path.name


class MidiLibrary:
    def __init__(self, directory: str | Path = "midi_library") -> None:
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _validate_folder_name(name: str) -> str:
        name = name.strip()
        if not name or name in {".", ".."} or any(character in name for character in "/\\"):
            raise MidiLibraryError("Choisis un nom de dossier valide.")
        return name

    def _is_in_library(self, path: Path) -> bool:
        try:
            path.resolve().relative_to(self.directory.resolve())
            return True
        except ValueError:
            return False

    def folders(self) -> list[str]:
        """Noms des dossiers à la racine de la bibliothèque, triés."""
        return sorted(
            (
                path.name
                for path in self.directory.iterdir()
                if path.is_dir() and not path.name.startswith(".")
            ),
            key=str.casefold,
        )

    def create_folder(self, name: str) -> str:
        name = self._validate_folder_name(name)
        target = self.directory / name
        if target.exists():
            raise MidiLibraryError(f"Un fichier ou dossier porte déjà ce nom : {name}.")
        try:
            target.mkdir()
        except OSError as exc:
            raise MidiLibraryError("Impossible de créer ce dossier.") from exc
        return name

    def delete_folder(self, name: str) -> None:
        name = self._validate_folder_name(name)
        target = self.directory / name
        if not target.is_dir():
            raise MidiLibraryError("Ce dossier n’existe pas.")
        if any(target.iterdir()):
            raise MidiLibraryError(
                "Le dossier n’est pas vide. Déplace ou supprime ses prises d’abord."
            )
        try:
            target.rmdir()
        except OSError as exc:
            raise MidiLibraryError("Impossible de supprimer ce dossier.") from exc

    def entries(
        self, query: str = "", sort: str = "modified", folder: str | None = None
    ) -> list[MidiLibraryEntry]:
        """Liste les fichiers MIDI valides avec recherche, tri et filtre.

        ``folder=None`` liste toute la bibliothèque, ``""`` la racine et une
        chaîne le contenu d’un dossier.
        """
        entries: list[MidiLibraryEntry] = []
        normalized_query = query.strip().casefold()
        for path in self.directory.rglob("*"):
            if path.suffix.lower() not in {".mid", ".midi"} or not path.is_file():
                continue
            try:
                entry = self._entry_from_path(path)
            except Exception:
                # Un fichier corrompu ou en cours d'écriture ne bloque pas la liste.
                continue
            if folder is not None and entry.folder != folder:
                continue
            if normalized_query and normalized_query not in entry.name.casefold():
                continue
            entries.append(entry)
        if sort == "name":
            return sorted(entries, key=lambda entry: (entry.folder.casefold(), entry.name.casefold()))
        return sorted(entries, key=lambda entry: entry.modified, reverse=True)

    def add_midi(self, midi: mido.MidiFile) -> MidiLibraryEntry:
        """Copie une prise MIDI à la racine avec un nom unique dans la bibliothèque."""
        if midi is None or not any(
            not message.is_meta for track in midi.tracks for message in track
        ):
            raise MidiLibraryError("Enregistre des notes MIDI avant de les garder.")

        existing_names = {
            path.name.casefold()
            for path in self.directory.rglob("*")
            if path.is_file() and path.suffix.lower() in {".mid", ".midi"}
        }
        number = 1
        while f"prise midi {number:03d}.mid" in existing_names:
            number += 1
        target = self.directory / f"Prise MIDI {number:03d}.mid"

        temporary: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                dir=self.directory,
                prefix=".midi-",
                suffix=".tmp",
                delete=False,
            ) as handle:
                temporary = Path(handle.name)
            midi.save(temporary)
            temporary.replace(target)
        except Exception as exc:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
            raise MidiLibraryError("Impossible de garder cet enregistrement MIDI.") from exc
        return self._entry_from_path(target)

    def move_to_folder(self, entry: MidiLibraryEntry, folder: str) -> MidiLibraryEntry:
        """Déplace une prise vers la racine (``folder=""``) ou un dossier."""
        if not self._is_in_library(entry.path):
            raise MidiLibraryError("Ce fichier n’appartient pas à la bibliothèque MIDI.")
        folder = folder.strip()
        if folder:
            folder = self._validate_folder_name(folder)
            target_directory = self.directory / folder
            if not target_directory.is_dir():
                raise MidiLibraryError(f"Le dossier « {folder} » n’existe pas.")
        else:
            target_directory = self.directory
        target = target_directory / entry.path.name
        if target == entry.path:
            return entry
        if target.exists():
            raise MidiLibraryError("Une prise porte déjà ce nom à cet emplacement.")
        try:
            entry.path.rename(target)
        except OSError as exc:
            raise MidiLibraryError("Impossible de déplacer cette prise.") from exc
        return self._entry_from_path(target)

    def delete(self, entry: MidiLibraryEntry) -> None:
        if not self._is_in_library(entry.path):
            raise MidiLibraryError("Ce fichier n’appartient pas à la bibliothèque MIDI.")
        try:
            entry.path.unlink()
        except FileNotFoundError:
            pass

    def _entry_from_path(self, path: Path) -> MidiLibraryEntry:
        try:
            midi = mido.MidiFile(path)
        except Exception as exc:
            raise MidiLibraryError(f"Fichier MIDI illisible : {path}") from exc
        try:
            relative = path.relative_to(self.directory)
            folder = relative.parent.as_posix()
            if folder == ".":
                folder = ""
        except ValueError:
            folder = ""
        return MidiLibraryEntry(
            path=path,
            name=path.stem,
            duration=midi.length,
            modified=path.stat().st_mtime,
            folder=folder,
        )
