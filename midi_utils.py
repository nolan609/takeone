"""Conversion, import et quantification des notes MIDI."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import mido


class MidiUtilsError(ValueError):
    """Erreur de conversion ou de quantification MIDI."""


@dataclass(frozen=True)
class MidiNote:
    note: int
    start: float
    duration: float
    velocity: int = 64
    channel: int = 0

    def __post_init__(self) -> None:
        if not 0 <= self.note <= 127 or not 0 <= self.channel <= 15:
            raise MidiUtilsError("Note ou canal MIDI invalide.")
        if self.start < 0 or self.duration <= 0 or not 1 <= self.velocity <= 127:
            raise MidiUtilsError("Début, durée ou velocity MIDI invalide.")


def midi_file_to_notes(midi: mido.MidiFile) -> list[MidiNote]:
    """Convertit les événements note_on/note_off en notes avec temps en secondes."""
    notes: list[MidiNote] = []
    active: dict[tuple[int, int], list[tuple[float, int]]] = {}
    tempo = 500000
    absolute = 0.0
    for message in mido.merge_tracks(midi.tracks):
        absolute += mido.tick2second(message.time, midi.ticks_per_beat, tempo)
        if message.type == "set_tempo":
            tempo = message.tempo
            continue
        key = (message.channel, message.note) if hasattr(message, "channel") and hasattr(message, "note") else None
        if message.type == "note_on" and message.velocity > 0 and key is not None:
            active.setdefault(key, []).append((absolute, message.velocity))
        elif message.type in {"note_off", "note_on"} and key is not None:
            starts = active.get(key)
            if starts:
                start, velocity = starts.pop(0)
                if absolute > start:
                    notes.append(MidiNote(key[1], start, absolute - start, velocity, key[0]))
    for (channel, note), starts in active.items():
        for start, velocity in starts:
            if absolute > start:
                notes.append(MidiNote(note, start, absolute - start, velocity, channel))
    return sorted(notes, key=lambda note: (note.start, note.note))


def _tempo_events(midi: mido.MidiFile) -> list[tuple[int, int]]:
    """Retourne les changements de tempo avec leurs positions en ticks."""
    events: list[tuple[int, int]] = []
    tick = 0
    for message in mido.merge_tracks(midi.tracks):
        tick += message.time
        if message.type == "set_tempo":
            events.append((tick, message.tempo))
    return events


def _tempo_segments(midi: mido.MidiFile) -> list[tuple[int, float, int]]:
    """Construit les segments ``(tick, secondes, tempo)`` d’un fichier MIDI."""
    ticks_per_beat = midi.ticks_per_beat
    events = sorted(_tempo_events(midi), key=lambda event: event[0])
    if not events or events[0][0] > 0:
        events.insert(0, (0, 500000))

    # En cas de plusieurs tempo au même tick, le dernier est celui qui s’applique.
    collapsed: list[tuple[int, int]] = []
    for tick, tempo in events:
        if collapsed and collapsed[-1][0] == tick:
            collapsed[-1] = (tick, tempo)
        else:
            collapsed.append((tick, tempo))
    if collapsed[0][0] != 0:
        collapsed.insert(0, (0, 500000))

    segments: list[tuple[int, float, int]] = []
    segment_tick = 0
    segment_seconds = 0.0
    segment_tempo = 500000
    for tick, tempo in collapsed:
        if tick > segment_tick:
            segment_seconds += mido.tick2second(
                tick - segment_tick, ticks_per_beat, segment_tempo
            )
            segment_tick = tick
        segment_tempo = tempo
        segments.append((segment_tick, segment_seconds, segment_tempo))
    return segments or [(0, 0.0, 500000)]


def _seconds_to_tick(seconds: float, segments: list[tuple[int, float, int]], ticks_per_beat: int) -> int:
    """Convertit des secondes en ticks en respectant la table de tempo."""
    if seconds <= 0:
        return 0
    selected = segments[0]
    for segment in segments:
        if segment[1] <= seconds + 1e-12:
            selected = segment
        else:
            break
    start_tick, start_seconds, tempo = selected
    seconds_per_tick = tempo / 1_000_000 / ticks_per_beat
    return max(0, round(start_tick + (seconds - start_seconds) / seconds_per_tick))


def notes_to_midi(
    notes: list[MidiNote],
    ticks_per_beat: int = 480,
    tempo: int = 500000,
    template: mido.MidiFile | None = None,
) -> mido.MidiFile:
    """Crée un fichier MIDI type 1 à partir d’une liste de notes.

    Si ``template`` est fourni, sa résolution et sa table de tempo sont
    conservées afin qu’une modification des notes ne change pas le tempo.
    """
    if template is None and (ticks_per_beat <= 0 or tempo <= 0):
        raise MidiUtilsError("La résolution ou le tempo MIDI doit être positif.")

    if template is not None:
        ticks_per_beat = template.ticks_per_beat
        segments = _tempo_segments(template)
        tempo_events = _tempo_events(template) or [(0, 500000)]

        def to_tick(seconds: float) -> int:
            return _seconds_to_tick(seconds, segments, ticks_per_beat)

    else:
        tempo_events = [(0, tempo)]

        def to_tick(seconds: float) -> int:
            return max(0, round(mido.second2tick(seconds, ticks_per_beat, tempo)))

    midi = mido.MidiFile(ticks_per_beat=ticks_per_beat)
    track = mido.MidiTrack()
    midi.tracks.append(track)
    events = []
    for tick, tempo_value in tempo_events:
        events.append(
            (tick, -1, mido.MetaMessage("set_tempo", tempo=tempo_value, time=0))
        )
    for note in notes:
        start_tick = to_tick(note.start)
        end_tick = max(start_tick + 1, to_tick(note.start + note.duration))
        events.append((start_tick, 1, mido.Message("note_on", note=note.note, velocity=note.velocity, channel=note.channel)))
        events.append((end_tick, 0, mido.Message("note_off", note=note.note, velocity=0, channel=note.channel)))
    events.sort(key=lambda event: (event[0], event[1]))
    previous_tick = 0
    for tick, _, message in events:
        message.time = max(0, tick - previous_tick)
        track.append(message)
        previous_tick = tick
    track.append(mido.MetaMessage("end_of_track", time=0))
    return midi


def quantize_notes(notes: list[MidiNote], grid: float = 0.25) -> list[MidiNote]:
    """Aligne les débuts et les fins de notes sur une grille en secondes."""
    if grid <= 0:
        raise MidiUtilsError("La grille de quantification doit être positive.")
    quantized: list[MidiNote] = []
    for note in notes:
        start = round(note.start / grid) * grid
        end = max(start + grid, round((note.start + note.duration) / grid) * grid)
        quantized.append(MidiNote(note.note, start, end - start, note.velocity, note.channel))
    return sorted(quantized, key=lambda note: (note.start, note.note))


def import_midi(path: str | Path) -> list[MidiNote]:
    try:
        return midi_file_to_notes(mido.MidiFile(path))
    except Exception as exc:
        raise MidiUtilsError(f"Impossible de lire le fichier MIDI : {path}") from exc
