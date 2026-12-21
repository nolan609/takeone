import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import mido

from midi_engine import (
    MidiDevice,
    MidiEngine,
    MidiEngineError,
    note_name,
    parse_midi_devices,
    preferred_input_device,
    resolve_input_port,
)


DEVICE_LIST = """ Port    Client name                      Port name
  0:0    System                           Timer
  0:1    System                           Announce
 14:0    Midi Through                     Midi Through Port-0
128:0    FLUID Synth (6127)               Synth input port (6127:0)
"""


class FakeRecordProcess:
    """Simulation d’arecordmidi qui écrit une note à l’arrêt."""

    def __init__(self, command, **kwargs) -> None:
        self.path = Path(command[-1])
        self.returncode = None
        self.stderr = io.StringIO()

    def poll(self):
        return self.returncode

    def send_signal(self, signal_number) -> None:
        midi = mido.MidiFile(ticks_per_beat=480)
        track = mido.MidiTrack()
        track.append(mido.Message("note_on", note=60, velocity=64, time=480))
        track.append(mido.Message("note_off", note=60, velocity=0, time=480))
        track.append(mido.MetaMessage("end_of_track", time=0))
        midi.tracks.append(track)
        midi.save(self.path)
        self.returncode = 0

    def wait(self, timeout=None):
        return self.returncode

    def terminate(self) -> None:
        self.returncode = -15

    def kill(self) -> None:
        self.returncode = -9


class MidiTests(unittest.TestCase):
    def test_parse_devices_and_ignore_system_ports(self) -> None:
        devices = parse_midi_devices(DEVICE_LIST)
        self.assertEqual([device.address for device in devices], ["14:0", "128:0"])
        self.assertEqual(devices[0].name, "Midi Through — Midi Through Port-0")
        self.assertIn("FLUID Synth", devices[1].name)

    def test_prefers_real_keyboard_over_midi_through(self) -> None:
        through = MidiDevice("14:0", "Midi Through — Midi Through Port-0")
        piano = MidiDevice("20:0", "Digital Piano — Digital Piano MIDI 1")
        self.assertEqual(preferred_input_device([through, piano]), piano)
        self.assertEqual(preferred_input_device([through]), through)
        self.assertIsNone(preferred_input_device([]))

    def test_resolve_input_port_prefers_real_keyboard(self) -> None:
        through = MidiDevice("14:0", "Midi Through — Midi Through Port-0")
        piano = MidiDevice("20:0", "Digital Piano — Digital Piano MIDI 1")
        # Port virtuel sélectionné alors qu'un vrai clavier est disponible.
        self.assertEqual(resolve_input_port([through, piano], "14:0"), piano)
        # Sélection réelle conservée.
        self.assertEqual(resolve_input_port([through, piano], "20:0"), piano)
        # Aucune sélection : le vrai clavier est choisi.
        self.assertEqual(resolve_input_port([through, piano], None), piano)

    def test_resolve_input_port_rejects_virtual_only(self) -> None:
        through = MidiDevice("14:0", "Midi Through — Midi Through Port-0")
        with self.assertRaises(MidiEngineError):
            resolve_input_port([through], "14:0")
        with self.assertRaises(MidiEngineError):
            resolve_input_port([], None)

    def test_note_names(self) -> None:
        self.assertEqual(note_name(60), "C4")
        self.assertEqual(note_name(61), "C#4")
        self.assertEqual(note_name(69), "A4")

    def test_record_then_export_midi(self) -> None:
        engine = MidiEngine()
        with (
            patch("midi_engine.subprocess.Popen", FakeRecordProcess),
            patch("midi_engine.time.sleep", lambda _: None),
        ):
            engine.start_recording("14:0")
            self.assertTrue(engine.is_recording)
            engine.stop_recording()

        self.assertFalse(engine.is_recording)
        self.assertTrue(engine.has_recording)
        self.assertEqual(engine.note_names, ["C4"])

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "notes.mid"
            engine.export_midi(path)
            exported = mido.MidiFile(path)
            messages = [message for track in exported.tracks for message in track]
            self.assertTrue(any(message.type == "note_on" for message in messages))
            self.assertTrue(any(message.type == "note_off" for message in messages))

        engine.close()


if __name__ == "__main__":
    unittest.main()
