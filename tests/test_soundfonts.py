import io
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import mido

from midi_engine import MidiEngine
from midi_utils import MidiNote, notes_to_midi
from preferences import Preferences
from soundfonts import (
    SOUNDFONT_OPTIONS,
    available_soundfonts,
    get_soundfont,
)


class FakeProcess:
    instances = []

    def __init__(self, command, **kwargs) -> None:
        self.command = command
        self.kwargs = kwargs
        self.returncode = None
        self.stderr = io.StringIO()
        self.stdin = io.StringIO() if kwargs.get("stdin") == subprocess.PIPE else None
        self.__class__.instances.append(self)

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        self.returncode = 0
        return 0

    def terminate(self):
        self.returncode = -15

    def kill(self):
        self.returncode = -9

    def send_signal(self, signal_number):
        self.returncode = 0


class FakeRecordProcess(FakeProcess):
    def send_signal(self, signal_number):
        midi = notes_to_midi([MidiNote(60, 0.0, 0.5)])
        midi.save(self.command[-1])
        self.returncode = 0


class SoundfontTests(unittest.TestCase):
    def setUp(self) -> None:
        FakeProcess.instances.clear()
        # Les tests ne doivent pas dépendre des soundfonts ni de FluidSynth
        # réellement installés sur la machine : on simule leur résolution.
        patchers = [
            patch("midi_engine.resolve_soundfont", side_effect=self._fake_resolve_soundfont),
            patch("midi_engine.fluidsynth_executable", return_value="/fake/fluidsynth"),
            patch("midi_engine.fluidsynth_environment", return_value={"LD_LIBRARY_PATH": "/fake/lib"}),
        ]
        for patcher in patchers:
            patcher.start()
            self.addCleanup(patcher.stop)

    @staticmethod
    def _fake_resolve_soundfont(key: str) -> Path | None:
        option = get_soundfont(key)
        if option is None:
            return None
        return Path("/fake soundfonts") / option.filename

    def test_soundfont_catalog_contains_seven_sounds(self) -> None:
        self.assertEqual(len(SOUNDFONT_OPTIONS), 7)
        self.assertIn("salamander-c5", {option.key for option in SOUNDFONT_OPTIONS})
        for option in SOUNDFONT_OPTIONS:
            self.assertEqual(option.path.suffix, ".sf2")

    def test_available_soundfonts_are_existing_files(self) -> None:
        for option in available_soundfonts():
            self.assertTrue(option.path.is_file(), option.path)

    def test_playback_uses_fluidsynth_with_selected_sound(self) -> None:
        engine = MidiEngine()
        engine.set_midi_file(notes_to_midi([MidiNote(60, 0.0, 0.5)]))
        with (
            patch("midi_engine.subprocess.Popen", FakeProcess),
            patch("midi_engine.time.sleep", lambda _: None),
        ):
            engine.start_playback(soundfont="sjo-strings")
            process = FakeProcess.instances[-1]
            self.assertTrue(process.command[0].endswith("fluidsynth"))
            self.assertIn("-i", process.command)
            self.assertIn("-n", process.command)
            self.assertTrue(any("SJO_Strings.sf2" in part for part in process.command))
            self.assertIn("LD_LIBRARY_PATH", process.kwargs["env"])
            playback_midi = mido.MidiFile(process.command[-1])
            programs = [
                message.program
                for track in playback_midi.tracks
                for message in track
                if message.type == "program_change"
            ]
            self.assertIn(48, programs)
            engine.stop_playback()
        engine.close()

    def test_recording_starts_and_stops_soundfont_monitor(self) -> None:
        def popen(command, **kwargs):
            if command[0] == "arecordmidi":
                return FakeRecordProcess(command, **kwargs)
            return FakeProcess(command, **kwargs)

        engine = MidiEngine()
        with (
            patch("midi_engine.subprocess.Popen", side_effect=popen),
            patch("midi_engine.time.sleep", lambda _: None),
        ):
            engine.start_recording("14:0", soundfont="sjo-harp")
            self.assertEqual(len(FakeProcess.instances), 2)
            monitor = FakeProcess.instances[-1]
            self.assertIn("midi.autoconnect=1", monitor.command)
            self.assertIsNotNone(monitor.stdin)
            self.assertIn("prog 0 46", monitor.stdin.getvalue())
            self.assertIn("prog 15 46", monitor.stdin.getvalue())
            engine.stop_recording()
            self.assertIsNone(engine._monitor_process)
            self.assertIsNotNone(monitor.returncode)
        engine.close()

    def test_monitor_plays_keyboard_without_creating_a_recording(self) -> None:
        engine = MidiEngine()
        with (
            patch("midi_engine.subprocess.Popen", FakeProcess),
            patch("midi_engine.time.sleep", lambda _: None),
        ):
            engine.start_monitor("sjo-flute")
            self.assertFalse(engine.has_recording)
            self.assertTrue(engine.is_monitoring)
            process = FakeProcess.instances[-1]
            self.assertIn("midi.autoconnect=1", process.command)
            self.assertIn("prog 0 73", process.stdin.getvalue())
            engine.stop_monitor()
            self.assertFalse(engine.is_monitoring)
        engine.close()

    def test_salamander_playback_uses_soft_bass_compensation(self) -> None:
        engine = MidiEngine()
        engine.set_midi_file(notes_to_midi([MidiNote(36, 0.0, 0.5)]))
        with (
            patch("midi_engine.subprocess.Popen", FakeProcess),
            patch("midi_engine.time.sleep", lambda _: None),
        ):
            engine.start_playback(soundfont="salamander-c5")
            process = FakeProcess.instances[-1]
            self.assertIn("-f", process.command)
            config = process.command[process.command.index("-f") + 1]
            self.assertTrue(config.endswith("salamander-bass-router.cfg"))
            engine.stop_playback()
        engine.close()

    def test_salamander_monitor_uses_soft_bass_compensation(self) -> None:
        engine = MidiEngine()
        with (
            patch("midi_engine.subprocess.Popen", FakeProcess),
            patch("midi_engine.time.sleep", lambda _: None),
        ):
            engine.start_monitor("salamander-c5")
            process = FakeProcess.instances[-1]
            self.assertIn("-f", process.command)
            config = process.command[process.command.index("-f") + 1]
            self.assertTrue(config.endswith("salamander-bass-router.cfg"))
            self.assertFalse(engine.has_recording)
            engine.stop_monitor()
        engine.close()

    def test_salamander_bass_compensation_is_capped_at_1_2(self) -> None:
        from soundfonts import SALAMANDER_BASS_ROUTER_CONFIG

        factors = []
        for line in SALAMANDER_BASS_ROUTER_CONFIG.read_text().splitlines():
            parts = line.split()
            if len(parts) == 5 and parts[0] == "router_par2":
                factors.append(float(parts[3]))
        self.assertTrue(factors)
        self.assertLessEqual(max(factors), 1.2)

    def test_soundfont_preference_is_saved(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "preferences.json"
            preferences = Preferences(path)
            preferences.set("soundfont", "sjo-flute")
            self.assertEqual(Preferences(path).get("soundfont"), "sjo-flute")


if __name__ == "__main__":
    unittest.main()
