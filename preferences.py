"""Préférences persistantes de Mon Studio."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


DEFAULT_PREFERENCES: dict[str, Any] = {
    "brightness": 100,
    "output_device": None,
    "latency": None,
    "bpm": 120,
    "soundfont": None,
}


class Preferences:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path is not None else Path(__file__).with_name(".preferences.json")
        self.values = dict(DEFAULT_PREFERENCES)
        self._load()

    def _load(self) -> None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                for key in DEFAULT_PREFERENCES:
                    if key in data:
                        self.values[key] = data[key]
        except (OSError, ValueError, TypeError):
            pass
        self._validate()

    def _validate(self) -> None:
        brightness = self.values["brightness"]
        if not isinstance(brightness, int) or not 0 <= brightness <= 100:
            self.values["brightness"] = DEFAULT_PREFERENCES["brightness"]
        bpm = self.values["bpm"]
        if not isinstance(bpm, (int, float)) or not 40 <= bpm <= 240:
            self.values["bpm"] = DEFAULT_PREFERENCES["bpm"]
        latency = self.values["latency"]
        if latency is not None and (not isinstance(latency, (int, float)) or latency <= 0):
            self.values["latency"] = None
        output = self.values["output_device"]
        if output is not None and not isinstance(output, int):
            self.values["output_device"] = None
        soundfont = self.values["soundfont"]
        if soundfont is not None and not isinstance(soundfont, str):
            self.values["soundfont"] = None

    def get(self, key: str, default: Any = None) -> Any:
        return self.values.get(key, default)

    def set(self, key: str, value: Any) -> None:
        if key not in DEFAULT_PREFERENCES:
            raise ValueError(f"Préférence inconnue : {key}")
        self.values[key] = value
        self._validate()
        self.save()

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_text(
            json.dumps(self.values, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temporary.replace(self.path)
