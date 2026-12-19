"""Bibliothèque persistante des prises audio gardées."""

from __future__ import annotations

import filecmp
import json
import shutil
import wave
from dataclasses import dataclass
from pathlib import Path

from audio_engine import AudioEngine


class LibraryError(RuntimeError):
    """Erreur de bibliothèque compréhensible par l’interface."""


@dataclass(frozen=True)
class LibraryEntry:
    path: Path
    name: str
    duration: float
    modified: float
    favorite: bool = False
    folder: str = ""  # Dossier relatif à la bibliothèque, "" = racine.

    @property
    def relative_path(self) -> str:
        """Chemin de la prise relatif à la bibliothèque, au format POSIX."""
        return f"{self.folder}/{self.path.name}" if self.folder else self.path.name


class AudioLibrary:
    def __init__(self, directory: str | Path = "library") -> None:
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self._favorites_path = self.directory / ".favorites.json"
        self._favorites = self._load_favorites()

    # Les favoris sont stockage par chemin relatif POSIX. À la racine, ce chemin
    # est le nom du fichier : les favoris existants restent donc valides.
    def _load_favorites(self) -> set[str]:
        try:
            data = json.loads(self._favorites_path.read_text(encoding="utf-8"))
            return {str(item) for item in data} if isinstance(data, list) else set()
        except (OSError, ValueError, TypeError):
            return set()

    def _save_favorites(self) -> None:
        self._favorites_path.write_text(
            json.dumps(sorted(self._favorites), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _key(self, path: Path) -> str:
        return path.relative_to(self.directory).as_posix()

    def _is_in_library(self, path: Path) -> bool:
        try:
            path.resolve().relative_to(self.directory.resolve())
            return True
        except ValueError:
            return False

    @staticmethod
    def _validate_folder_name(name: str) -> str:
        name = name.strip()
        if not name or name in {".", ".."} or any(character in name for character in "/\\"):
            raise LibraryError("Choisis un nom de dossier valide.")
        return name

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
            raise LibraryError(f"Un fichier ou dossier porte déjà ce nom : {name}.")
        try:
            target.mkdir()
        except OSError as exc:
            raise LibraryError("Impossible de créer ce dossier.") from exc
        return name

    def delete_folder(self, name: str) -> None:
        name = self._validate_folder_name(name)
        target = self.directory / name
        if not target.is_dir():
            raise LibraryError("Ce dossier n’existe pas.")
        if any(target.iterdir()):
            raise LibraryError(
                "Le dossier n’est pas vide. Déplace ou supprime ses prises d’abord."
            )
        try:
            target.rmdir()
        except OSError as exc:
            raise LibraryError("Impossible de supprimer ce dossier.") from exc

    def entries(
        self, query: str = "", sort: str = "modified", folder: str | None = None
    ) -> list[LibraryEntry]:
        """Liste les WAV valides avec recherche, tri et filtre de dossier.

        ``folder=None`` liste toute la bibliothèque, ``""`` la racine et une
        chaîne le contenu d’un dossier.
        """
        entries: list[LibraryEntry] = []
        normalized_query = query.strip().casefold()
        for path in self.directory.rglob("*"):
            if path.suffix.lower() != ".wav" or not path.is_file():
                continue
            entry = self._entry_from_path(path)
            if folder is not None and entry.folder != folder:
                continue
            if normalized_query and normalized_query not in entry.name.casefold():
                continue
            entries.append(entry)
        if sort == "name":
            return sorted(entries, key=lambda entry: (entry.folder.casefold(), entry.name.casefold()))
        if sort == "favorite":
            return sorted(entries, key=lambda entry: (entry.favorite, entry.modified), reverse=True)
        return sorted(entries, key=lambda entry: entry.modified, reverse=True)

    def _existing_wav_names(self) -> set[str]:
        return {
            path.name.casefold()
            for path in self.directory.rglob("*")
            if path.is_file() and path.suffix.lower() == ".wav"
        }

    def add_recording(self, engine: AudioEngine) -> LibraryEntry:
        """Écrit la prise courante à la racine et retourne son entrée."""
        if not engine.has_recording:
            raise LibraryError("Enregistre d’abord un son avant de le garder.")

        existing_names = self._existing_wav_names()
        number = 1
        while f"prise {number:03d}.wav" in existing_names:
            number += 1
        path = self.directory / f"Prise {number:03d}.wav"

        try:
            engine.export_wav(path)
            return self._entry_from_path(path)
        except Exception:
            if path.exists():
                path.unlink()
            raise

    def import_file(self, source: str | Path, favorite: bool = False) -> LibraryEntry:
        """Importe un WAV à la racine sans dupliquer un contenu identique."""
        source_path = Path(source)
        if not source_path.is_file():
            raise LibraryError(f"Fichier introuvable : {source_path}")
        try:
            # Valide le fichier avant de créer une copie dans la bibliothèque.
            self._entry_from_path(source_path)
        except (LibraryError, OSError, wave.Error, EOFError) as exc:
            raise LibraryError(f"Fichier WAV invalide : {source_path}") from exc

        def matching_entry(target: Path) -> LibraryEntry | None:
            if not target.exists():
                return None
            if target.resolve() != source_path.resolve():
                try:
                    if not filecmp.cmp(source_path, target, shallow=False):
                        return None
                except OSError as exc:
                    raise LibraryError("Impossible de comparer les fichiers audio.") from exc
            entry = self._entry_from_path(target)
            if entry.favorite != favorite:
                self.set_favorite(entry, favorite)
            return entry

        def copy_to(target: Path) -> LibraryEntry:
            try:
                shutil.copy2(source_path, target)
            except OSError as exc:
                raise LibraryError("Impossible d’importer cette prise audio.") from exc
            entry = self._entry_from_path(target)
            if favorite:
                self.set_favorite(entry, True)
            return entry

        target = self.directory / source_path.name
        entry = matching_entry(target)
        if entry is not None:
            return entry
        if not target.exists():
            return copy_to(target)

        # Un nom différent mais un contenu identique ne doit pas créer un doublon.
        counter = 1
        while True:
            suffix = "_projet" if counter == 1 else f"_projet{counter}"
            candidate = self.directory / f"{source_path.stem}{suffix}{source_path.suffix}"
            entry = matching_entry(candidate)
            if entry is not None:
                return entry
            if not candidate.exists():
                return copy_to(candidate)
            counter += 1

    def rename(self, entry: LibraryEntry, new_name: str) -> LibraryEntry:
        """Renomme une prise dans son dossier actuel."""
        new_name = new_name.strip()
        if new_name.lower().endswith(".wav"):
            new_name = new_name[:-4]
        if not new_name or any(character in new_name for character in "/\\"):
            raise LibraryError("Choisis un nom de prise valide.")
        target = entry.path.with_name(f"{new_name}.wav")
        if target.exists() and target != entry.path:
            raise LibraryError("Une prise porte déjà ce nom.")
        old_key = self._key(entry.path)
        try:
            entry.path.rename(target)
        except OSError as exc:
            raise LibraryError("Impossible de renommer cette prise.") from exc
        if old_key in self._favorites:
            self._favorites.discard(old_key)
            self._favorites.add(self._key(target))
            self._save_favorites()
        return self._entry_from_path(target)

    def move_to_folder(self, entry: LibraryEntry, folder: str) -> LibraryEntry:
        """Déplace une prise vers la racine (``folder=""``) ou un dossier."""
        if not self._is_in_library(entry.path):
            raise LibraryError("Ce fichier n’appartient pas à la bibliothèque.")
        folder = folder.strip()
        if folder:
            folder = self._validate_folder_name(folder)
            target_directory = self.directory / folder
            if not target_directory.is_dir():
                raise LibraryError(f"Le dossier « {folder} » n’existe pas.")
        else:
            target_directory = self.directory
        target = target_directory / entry.path.name
        if target == entry.path:
            return entry
        if target.exists():
            raise LibraryError("Une prise porte déjà ce nom à cet emplacement.")
        old_key = self._key(entry.path)
        try:
            entry.path.rename(target)
        except OSError as exc:
            raise LibraryError("Impossible de déplacer cette prise.") from exc
        if old_key in self._favorites:
            self._favorites.discard(old_key)
            self._favorites.add(self._key(target))
            self._save_favorites()
        return self._entry_from_path(target)

    def set_favorite(self, entry: LibraryEntry, favorite: bool) -> None:
        key = self._key(entry.path)
        if favorite:
            self._favorites.add(key)
        else:
            self._favorites.discard(key)
        self._save_favorites()

    def delete(self, entry: LibraryEntry) -> None:
        if not self._is_in_library(entry.path):
            raise LibraryError("Ce fichier n’appartient pas à la bibliothèque.")
        key = self._key(entry.path)
        try:
            entry.path.unlink()
        except FileNotFoundError:
            pass
        if key in self._favorites:
            self._favorites.discard(key)
            self._save_favorites()

    def _entry_from_path(self, path: Path) -> LibraryEntry:
        with wave.open(str(path), "rb") as wav_file:
            sample_rate = wav_file.getframerate()
            if sample_rate <= 0:
                raise LibraryError("Fréquence d’échantillonnage invalide.")
            duration = wav_file.getnframes() / sample_rate
        try:
            relative = path.relative_to(self.directory)
            folder = relative.parent.as_posix()
            if folder == ".":
                folder = ""
            key = relative.as_posix()
        except ValueError:
            # Fichier hors bibliothèque (validation à l’import) : pas de favori.
            folder = ""
            key = None
        return LibraryEntry(
            path=path,
            name=path.stem,
            duration=duration,
            modified=path.stat().st_mtime,
            favorite=key is not None and key in self._favorites,
            folder=folder,
        )
