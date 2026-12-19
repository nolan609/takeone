import tempfile
import unittest
from pathlib import Path

import numpy as np

from audio_engine import AudioEngine
from library import AudioLibrary, LibraryError
from wav_utils import write_wav


class FakeSource:
    has_recording = True
    is_recording = False

    def export_wav(self, path) -> None:
        write_wav(path, np.full(4800, 0.25, dtype=np.float32), 48000)


class EmptySource:
    has_recording = False
    is_recording = False


class LibraryTests(unittest.TestCase):
    def test_keep_list_reload_and_delete(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            library = AudioLibrary(directory)
            first = library.add_recording(FakeSource())
            second = library.add_recording(FakeSource())

            self.assertEqual(first.name, "Prise 001")
            self.assertEqual(second.name, "Prise 002")
            self.assertEqual(len(library.entries()), 2)
            self.assertAlmostEqual(first.duration, 0.1, places=3)

            # Une nouvelle instance relit les fichiers déjà enregistrés.
            reloaded = AudioLibrary(directory)
            self.assertEqual(len(reloaded.entries()), 2)

            reloaded.delete(first)
            self.assertEqual(len(reloaded.entries()), 1)
            self.assertFalse(first.path.exists())

    def test_empty_recording_cannot_be_kept(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            library = AudioLibrary(directory)
            with self.assertRaises(LibraryError):
                library.add_recording(EmptySource())
            self.assertEqual(library.entries(), [])

    def test_load_wav_for_library_playback(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "prise.wav"
            write_wav(path, np.full(4800, 0.5, dtype=np.float32), 48000)
            engine = AudioEngine()
            engine.load_wav(path)
            self.assertTrue(engine.has_recording)
            self.assertAlmostEqual(engine.duration, 0.1, places=3)
            engine.close()


    def test_folders_move_filter_and_favorites(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            library = AudioLibrary(directory)
            entry = library.add_recording(FakeSource())
            library.set_favorite(entry, True)

            library.create_folder("Rock")
            library.create_folder("Jazz")
            self.assertEqual(library.folders(), ["Jazz", "Rock"])

            moved = library.move_to_folder(entry, "Rock")
            self.assertEqual(moved.folder, "Rock")
            self.assertTrue(moved.favorite)
            self.assertEqual(moved.relative_path, "Rock/Prise 001.wav")
            self.assertTrue(moved.path.exists())

            # Le favori suit le fichier dans son nouveau dossier.
            reloaded = AudioLibrary(directory)
            rock_entries = reloaded.entries(folder="Rock")
            self.assertEqual(len(rock_entries), 1)
            self.assertTrue(rock_entries[0].favorite)
            self.assertEqual(reloaded.entries(folder=""), [])
            self.assertEqual(len(reloaded.entries()), 1)

            # Renommer ne sort pas du dossier.
            renamed = reloaded.rename(rock_entries[0], "Solo guitar")
            self.assertEqual(renamed.folder, "Rock")
            self.assertEqual(renamed.name, "Solo guitar")
            self.assertTrue(renamed.favorite)

            back = reloaded.move_to_folder(renamed, "")
            self.assertEqual(back.folder, "")
            self.assertEqual(len(reloaded.entries(folder="Rock")), 0)
            self.assertEqual(len(reloaded.entries(folder="")), 1)

            reloaded.delete_folder("Rock")
            reloaded.delete_folder("Jazz")
            self.assertEqual(reloaded.folders(), [])

    def test_folder_validation_and_non_empty_delete(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            library = AudioLibrary(directory)
            entry = library.add_recording(FakeSource())
            library.create_folder("Rock")
            library.move_to_folder(entry, "Rock")

            with self.assertRaises(LibraryError):
                library.create_folder("Rock")
            with self.assertRaises(LibraryError):
                library.create_folder("mauvais/nom")
            with self.assertRaises(LibraryError):
                library.delete_folder("Rock")
            with self.assertRaises(LibraryError):
                library.move_to_folder(entry, "Inconnu")

            # Un nom déjà utilisé dans un dossier bloque le déplacement.
            other = library.add_recording(FakeSource())
            (library.directory / "Rock" / other.path.name).write_bytes(b"occupied")
            with self.assertRaises(LibraryError):
                library.move_to_folder(other, "Rock")

    def test_recording_names_stay_unique_across_folders(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            library = AudioLibrary(directory)
            first = library.add_recording(FakeSource())
            library.create_folder("Rock")
            library.move_to_folder(first, "Rock")
            second = library.add_recording(FakeSource())
            self.assertEqual(second.name, "Prise 002")
            self.assertEqual(second.folder, "")


if __name__ == "__main__":
    unittest.main()
