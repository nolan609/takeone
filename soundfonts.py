"""Catalogue des soundfonts et outils FluidSynth locaux de TakeOne."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
SOUNDFONT_DIR = PROJECT_DIR / "soundfonts"
FLUIDSYNTH_DIR = PROJECT_DIR / ".deps" / "fluidsynth"
SALAMANDER_BASS_ROUTER_CONFIG = SOUNDFONT_DIR / "salamander-bass-router.cfg"


@dataclass(frozen=True)
class SoundfontOption:
    key: str
    label: str
    filename: str
    program: int = 0

    @property
    def path(self) -> Path:
        path = SOUNDFONT_DIR / self.filename
        if self.key == "salamander-c5" and not path.is_file():
            # Ne pas copier le fichier Salamander de 1,2 Go dans le projet.
            home_path = Path.home() / "Musique" / "piano" / self.filename
            if home_path.is_file():
                return home_path
        return path


SOUNDFONT_OPTIONS = (
    SoundfontOption("salamander-c5", "SalamanderC5.sf2 — Piano", "SalamanderC5.sf2"),
    SoundfontOption("sjo-strings", "Cordes — Saint James Orchestra", "SJO_Strings.sf2", program=48),
    SoundfontOption("sjo-french-horn", "Cor d’harmonie — Saint James Orchestra", "SJO_French_Horn.sf2", program=60),
    SoundfontOption("sjo-choir", "Chœur — Saint James Orchestra", "SJO_Choir_Aahs.sf2", program=52),
    SoundfontOption("sjo-flute", "Flûte — Saint James Orchestra", "SJO_Flute.sf2", program=73),
    SoundfontOption("sjo-harp", "Harpe — Saint James Orchestra", "SJO_Harp.sf2", program=46),
    SoundfontOption("sjo-marimba", "Marimba — Saint James Orchestra", "SJO_Marimbas.sf2", program=12),
)


def available_soundfonts() -> list[SoundfontOption]:
    """Retourne les soundfonts présents sur cette machine."""
    return [option for option in SOUNDFONT_OPTIONS if option.path.is_file()]


def get_soundfont(key: str) -> SoundfontOption | None:
    return next((option for option in SOUNDFONT_OPTIONS if option.key == key), None)


def resolve_soundfont(key: str) -> Path | None:
    option = get_soundfont(key)
    if option is None or not option.path.is_file():
        return None
    return option.path


def fluidsynth_executable() -> str | None:
    """Trouve FluidSynth localement, puis dans le PATH système."""
    local = FLUIDSYNTH_DIR / "usr" / "bin" / "fluidsynth"
    if local.is_file():
        return str(local)
    return shutil.which("fluidsynth")


def fluidsynth_environment() -> dict[str, str]:
    """Expose les bibliothèques FluidSynth sans modifier le système."""
    environment = os.environ.copy()
    library_directory = FLUIDSYNTH_DIR / "usr" / "lib64"
    if library_directory.is_dir():
        existing = environment.get("LD_LIBRARY_PATH")
        environment["LD_LIBRARY_PATH"] = str(library_directory) + (
            f":{existing}" if existing else ""
        )
    return environment
