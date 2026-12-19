import tempfile
import unittest
from pathlib import Path

import numpy as np

from library import AudioLibrary, LibraryError
from wav_utils import write_wav


class LibraryFeatureTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.library = AudioLibrary(Path(self.temporary.name))
        write_wav(self.library.directory / "Alpha.wav", np.full(100, 0.1, dtype=np.float32), 1000)
        write_wav(self.library.directory / "Beta.wav", np.full(100, 0.1, dtype=np.float32), 1000)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_search_sort_favorite_and_rename(self) -> None:
        alpha = next(entry for entry in self.library.entries() if entry.name == "Alpha")
        self.library.set_favorite(alpha, True)
        self.assertEqual(len(self.library.entries(query="alp")), 1)
        self.assertTrue(self.library.entries(sort="favorite")[0].favorite)
        renamed = self.library.rename(alpha, "Gamma")
        self.assertEqual(renamed.name, "Gamma")
        self.assertTrue(renamed.favorite)
        self.assertFalse((self.library.directory / "Alpha.wav").exists())

    def test_duplicate_rename_is_rejected(self) -> None:
        alpha = next(entry for entry in self.library.entries() if entry.name == "Alpha")
        with self.assertRaises(LibraryError):
            self.library.rename(alpha, "Beta")

    def test_delete_removes_favorite(self) -> None:
        alpha = next(entry for entry in self.library.entries() if entry.name == "Alpha")
        self.library.set_favorite(alpha, True)
        self.library.delete(alpha)
        reloaded = AudioLibrary(self.library.directory)
        self.assertFalse(any(entry.favorite for entry in reloaded.entries()))


if __name__ == "__main__":
    unittest.main()
