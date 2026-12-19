import tempfile
import unittest
from pathlib import Path

import numpy as np

from library import AudioLibrary
from preferences import Preferences
from project import ProjectError, ProjectManager
from wav_utils import write_wav


class ProjectTests(unittest.TestCase):
    def test_save_and_load_project(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            library = AudioLibrary(root / "library")
            write_wav(root / "library" / "Prise 001.wav", np.full(4800, 0.2, dtype=np.float32), 48000)
            manager = ProjectManager()
            path = manager.save_project(
                root / "session",
                library,
                preferences={"brightness": 50},
                current_audio=(np.full(4800, 0.1, dtype=np.float32), 48000),
            )
            self.assertEqual(path.suffix, ".takeone")
            loaded = manager.load_project(path)
            self.assertEqual(len(loaded.audio), 1)
            self.assertTrue(loaded.audio[0].path.is_file())
            self.assertTrue(loaded.current_audio_path.is_file())
            self.assertEqual(loaded.preferences["brightness"], 50)

    def test_legacy_project_extension_is_preserved(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            library = AudioLibrary(root / "library")
            path = ProjectManager().save_project(root / "legacy.monstudio", library)
            self.assertEqual(path.suffix, ".monstudio")
            self.assertTrue(path.exists())

    def test_missing_project_file_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.monstudio"
            path.write_text('{"version": 1, "audio": [{"name": "x", "file": "missing.wav"}]}')
            with self.assertRaises(ProjectError):
                ProjectManager().load_project(path)


class PreferencesTests(unittest.TestCase):
    def test_preferences_reload_and_validation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "preferences.json"
            preferences = Preferences(path)
            preferences.set("brightness", 25)
            preferences.set("bpm", 140)
            reloaded = Preferences(path)
            self.assertEqual(reloaded.get("brightness"), 25)
            self.assertEqual(reloaded.get("bpm"), 140)
            reloaded.set("brightness", 500)
            self.assertEqual(reloaded.get("brightness"), 100)


if __name__ == "__main__":
    unittest.main()
