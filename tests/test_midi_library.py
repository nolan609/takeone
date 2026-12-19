import tempfile
import unittest
from pathlib import Path

import mido

from midi_library import MidiLibrary, MidiLibraryError
from midi_utils import MidiNote, notes_to_midi


class MidiLibraryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.library = MidiLibrary(Path(self.temporary.name) / "midi_library")

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_save_search_reload_and_delete(self) -> None:
        first = self.library.add_midi(notes_to_midi([MidiNote(60, 0.0, 0.5)]))
        second = self.library.add_midi(notes_to_midi([MidiNote(64, 0.0, 0.5)]))
        self.assertEqual(first.name, "Prise MIDI 001")
        self.assertEqual(second.name, "Prise MIDI 002")

        reloaded = MidiLibrary(self.library.directory)
        self.assertEqual(len(reloaded.entries()), 2)
        self.assertEqual(len(reloaded.entries(query="002")), 1)
        self.assertEqual(reloaded.entries(query="002")[0].path, second.path)
        self.assertEqual(len(reloaded.entries(sort="name")), 2)

        reloaded.delete(second)
        self.assertFalse(second.path.exists())
        self.assertEqual(len(reloaded.entries()), 1)

    def test_empty_midi_is_rejected(self) -> None:
        empty = mido.MidiFile()
        empty.tracks.append(mido.MidiTrack())
        with self.assertRaises(MidiLibraryError):
            self.library.add_midi(empty)

    def test_uppercase_midi_extension_is_listed(self) -> None:
        path = self.library.directory / "Prise.MID"
        notes_to_midi([MidiNote(60, 0.0, 0.5)]).save(path)
        self.assertEqual([entry.name for entry in self.library.entries()], ["Prise"])


    def test_folders_move_filter_and_delete(self) -> None:
        entry = self.library.add_midi(notes_to_midi([MidiNote(60, 0.0, 0.5)]))
        self.library.create_folder("Ballades")
        self.library.create_folder("Riffs")
        self.assertEqual(self.library.folders(), ["Ballades", "Riffs"])

        moved = self.library.move_to_folder(entry, "Ballades")
        self.assertEqual(moved.folder, "Ballades")
        self.assertEqual(moved.relative_path, "Ballades/Prise MIDI 001.mid")
        self.assertEqual(self.library.entries(folder="Riffs"), [])
        self.assertEqual(len(self.library.entries(folder="Ballades")), 1)
        self.assertEqual(self.library.entries(folder=""), [])
        self.assertEqual(len(self.library.entries()), 1)

        reloaded = MidiLibrary(self.library.directory)
        self.assertEqual(len(reloaded.entries(folder="Ballades")), 1)

        back = reloaded.move_to_folder(moved, "")
        self.assertEqual(back.folder, "")
        reloaded.delete_folder("Ballades")
        reloaded.delete_folder("Riffs")
        self.assertEqual(reloaded.folders(), [])

    def test_folder_validation_and_unique_names(self) -> None:
        first = self.library.add_midi(notes_to_midi([MidiNote(60, 0.0, 0.5)]))
        self.library.create_folder("Riffs")
        self.library.move_to_folder(first, "Riffs")

        with self.assertRaises(MidiLibraryError):
            self.library.create_folder("Riffs")
        with self.assertRaises(MidiLibraryError):
            self.library.create_folder("mauvais/nom")
        with self.assertRaises(MidiLibraryError):
            self.library.delete_folder("Riffs")
        with self.assertRaises(MidiLibraryError):
            self.library.move_to_folder(first, "Inconnu")

        # La numérotation ignore les noms déjà pris dans les dossiers.
        second = self.library.add_midi(notes_to_midi([MidiNote(64, 0.0, 0.5)]))
        self.assertEqual(second.name, "Prise MIDI 002")
        self.assertEqual(second.folder, "")


if __name__ == "__main__":
    unittest.main()
