"""Éditeur MIDI visuel : piano-roll, tableau, import et quantification."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from midi_engine import MidiEngine, MidiEngineError
from midi_utils import MidiNote


class MidiPianoRollWidget(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("midiRoll")
        self.setMinimumHeight(220)
        self._notes: list[MidiNote] = []

    def set_notes(self, notes: list[MidiNote]) -> None:
        self._notes = list(notes)
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#0D1120"))
        if not self._notes:
            painter.setPen(QColor("#A7B0C0"))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Aucune note MIDI")
            return
        duration = max(note.start + note.duration for note in self._notes)
        low = max(0, min(note.note for note in self._notes) - 2)
        high = min(127, max(note.note for note in self._notes) + 2)
        width = max(1, self.width())
        height = max(1, self.height())
        for note in self._notes:
            x = int(note.start / max(duration, 0.001) * width)
            note_width = max(3, int(note.duration / max(duration, 0.001) * width))
            y = int((high - note.note) / max(1, high - low) * (height - 20)) + 10
            painter.setPen(QPen(QColor("#8B7CF6"), 1))
            painter.setBrush(QColor("#6C5CE7"))
            painter.drawRoundedRect(x, y, note_width, 10, 3, 3)


class MidiEditorTab(QWidget):
    def __init__(self, engine: MidiEngine) -> None:
        super().__init__()
        self.engine = engine
        self._updating_table = False
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)
        title = QLabel("Éditeur MIDI")
        title.setObjectName("pageTitle")
        subtitle = QLabel("Modifie les notes dans le tableau ou utilise la quantification.")
        subtitle.setObjectName("subtitleLabel")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        toolbar = QHBoxLayout()
        import_button = QPushButton("Importer MIDI…")
        import_button.clicked.connect(self.import_midi)
        toolbar.addWidget(import_button)
        self.grid_combo = QComboBox()
        self.grid_combo.addItem("Grille 0,125 s", 0.125)
        self.grid_combo.addItem("Grille 0,25 s", 0.25)
        self.grid_combo.addItem("Grille 0,5 s", 0.5)
        self.grid_combo.addItem("Grille 1 s", 1.0)
        toolbar.addWidget(self.grid_combo)
        quantize_button = QPushButton("Quantifier")
        quantize_button.clicked.connect(self.quantize)
        toolbar.addWidget(quantize_button)
        add_button = QPushButton("Ajouter une note")
        add_button.clicked.connect(self.add_note)
        toolbar.addWidget(add_button)
        toolbar.addStretch(1)
        layout.addLayout(toolbar)

        self.roll = MidiPianoRollWidget()
        layout.addWidget(self.roll, 1)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Note", "Début (s)", "Durée (s)", "Velocity", "Canal"])
        self.table.itemChanged.connect(self._table_changed)
        layout.addWidget(self.table)
        self.status_label = QLabel("Aucune note chargée.")
        self.status_label.setObjectName("statusLabel")
        layout.addWidget(self.status_label)

    def refresh(self) -> None:
        notes = self.engine.notes()
        self.roll.set_notes(notes)
        self._updating_table = True
        try:
            self.table.setRowCount(len(notes))
            for row, note in enumerate(notes):
                values = (note.note, f"{note.start:.3f}", f"{note.duration:.3f}", note.velocity, note.channel)
                for column, value in enumerate(values):
                    self.table.setItem(row, column, QTableWidgetItem(str(value)))
        finally:
            self._updating_table = False
        self.status_label.setText(f"{len(notes)} note(s) MIDI.")

    def _table_changed(self, item) -> None:
        if self._updating_table:
            return
        notes: list[MidiNote] = []
        try:
            for row in range(self.table.rowCount()):
                values = [self.table.item(row, column).text() for column in range(5)]
                notes.append(
                    MidiNote(
                        note=int(values[0]),
                        start=float(values[1].replace(",", ".")),
                        duration=float(values[2].replace(",", ".")),
                        velocity=int(values[3]),
                        channel=int(values[4]),
                    )
                )
            self.engine.set_notes(notes)
        except Exception as exc:
            self.status_label.setText(f"Modification invalide : {exc}")
            return
        self.roll.set_notes(notes)
        self.status_label.setText("Notes MIDI mises à jour.")

    def import_midi(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Importer un fichier MIDI", "", "Fichiers MIDI (*.mid *.midi)")
        if not path:
            return
        try:
            self.engine.import_midi_file(path)
        except MidiEngineError as exc:
            self._show_error(exc)
        else:
            self.refresh()

    def quantize(self) -> None:
        try:
            count = self.engine.quantize(float(self.grid_combo.currentData()))
        except (MidiEngineError, ValueError) as exc:
            self._show_error(exc)
        else:
            self.refresh()
            self.status_label.setText(f"{count} note(s) quantifiée(s).")

    def add_note(self) -> None:
        notes = self.engine.notes()
        start = max((note.start + note.duration for note in notes), default=0.0)
        notes.append(MidiNote(60, start, 0.5, 64))
        try:
            self.engine.set_notes(notes)
        except Exception as exc:
            self._show_error(exc)
        else:
            self.refresh()

    def _show_error(self, error: Exception) -> None:
        self.status_label.setText(str(error))
        QMessageBox.critical(self, "Erreur MIDI", str(error))
