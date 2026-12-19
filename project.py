"""Sauvegarde et chargement de projets TakeOne."""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import mido
import numpy as np

from library import AudioLibrary
from media_io import write_audio


PROJECT_VERSION = 1


class ProjectError(RuntimeError):
    """Erreur de sauvegarde ou de chargement d’un projet."""


@dataclass(frozen=True)
class ProjectAudio:
    name: str
    path: Path
    favorite: bool = False
    folder: str = ""


@dataclass(frozen=True)
class LoadedProject:
    path: Path
    audio: list[ProjectAudio]
    midi_path: Path | None
    current_audio_path: Path | None
    preferences: dict[str, Any]


class ProjectManager:
    def save_project(
        self,
        path: str | Path,
        library: AudioLibrary,
        midi: mido.MidiFile | None = None,
        preferences: dict[str, Any] | None = None,
        current_audio: tuple[np.ndarray, int] | None = None,
    ) -> Path:
        project_path = Path(path)
        if project_path.suffix.lower() not in {".monstudio", ".takeone"}:
            project_path = project_path.with_suffix(".takeone")
        project_path.parent.mkdir(parents=True, exist_ok=True)
        files_directory = project_path.parent / f"{project_path.stem}_files"
        audio_directory = files_directory / "audio"
        audio_directory.mkdir(parents=True, exist_ok=True)

        audio_entries: list[dict[str, Any]] = []
        try:
            for entry in library.entries():
                # Conserver le dossier relatif pour éviter les collisions de noms
                # et restaurer l’organisation des dossiers au chargement.
                target = audio_directory / Path(entry.relative_path)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(entry.path, target)
                audio_entries.append(
                    {
                        "name": entry.name,
                        "file": str(target.relative_to(project_path.parent)),
                        "favorite": entry.favorite,
                        "folder": entry.folder,
                    }
                )

            midi_name = None
            if midi is not None:
                midi_target = files_directory / "enregistrement.mid"
                midi.save(midi_target)
                midi_name = str(midi_target.relative_to(project_path.parent))

            current_name = None
            if current_audio is not None:
                samples, sample_rate = current_audio
                current_target = files_directory / "prise_courante.wav"
                write_audio(current_target, samples, sample_rate)
                current_name = str(current_target.relative_to(project_path.parent))

            manifest = {
                "version": PROJECT_VERSION,
                "audio": audio_entries,
                "midi": midi_name,
                "current_audio": current_name,
                "preferences": preferences or {},
            }
            temporary = project_path.with_name(project_path.name + ".tmp")
            temporary.write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            temporary.replace(project_path)
        except Exception as exc:
            raise ProjectError(f"Impossible de sauvegarder le projet : {exc}") from exc
        return project_path

    def load_project(self, path: str | Path) -> LoadedProject:
        project_path = Path(path)
        try:
            manifest = json.loads(project_path.read_text(encoding="utf-8"))
            if manifest.get("version") != PROJECT_VERSION:
                raise ProjectError("Version de projet non prise en charge.")
            base = project_path.parent

            def resolve(relative: str | None) -> Path | None:
                if relative is None:
                    return None
                resolved = (base / relative).resolve()
                resolved.relative_to(base.resolve())
                if not resolved.is_file():
                    raise ProjectError(f"Fichier de projet introuvable : {resolved}")
                return resolved

            audio = [
                ProjectAudio(
                    name=str(item["name"]),
                    path=resolve(item["file"]),
                    favorite=bool(item.get("favorite", False)),
                    folder=str(item.get("folder", "")),
                )
                for item in manifest.get("audio", [])
            ]
            preferences = manifest.get("preferences", {})
            if not isinstance(preferences, dict):
                preferences = {}
            return LoadedProject(
                path=project_path,
                audio=audio,
                midi_path=resolve(manifest.get("midi")),
                current_audio_path=resolve(manifest.get("current_audio")),
                preferences=preferences,
            )
        except ProjectError:
            raise
        except Exception as exc:
            raise ProjectError(f"Impossible de charger le projet : {exc}") from exc
