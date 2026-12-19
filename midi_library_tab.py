"""Onglet de recherche et de réécoute des enregistrements MIDI."""

from __future__ import annotations

from datetime import datetime
from typing import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QInputDialog,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
    QLabel,
)

from midi_engine import MidiEngine, MidiEngineError
from midi_library import MidiLibrary, MidiLibraryEntry, MidiLibraryError


def format_time(seconds: float) -> str:
    minutes = int(seconds // 60)
    remaining = seconds - minutes * 60
    return f"{minutes:02d}:{remaining:04.1f}"


class MidiLibraryTab(QWidget):
    def __init__(
        self,
        library: MidiLibrary,
        playback_options: Callable[[], tuple[str | None, str | None]] | None = None,
        before_playback: Callable[[], None] | None = None,
    ) -> None:
        super().__init__()
        self.library = library
        self.playback_options = playback_options or (lambda: (None, None))
        self.before_playback = before_playback
        self.playback_engine = MidiEngine()
        self._playing = False
        self._build_ui()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._update_timer)
        self.timer.start(50)
        self.refresh()
        self._refresh_controls()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)

        title = QLabel("Mes enregistrements MIDI")
        title.setObjectName("pageTitle")
        subtitle = QLabel("Retrouve, recherche et réécoute tes prises MIDI.")
        subtitle.setObjectName("subtitleLabel")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        filters_row = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Rechercher un enregistrement MIDI…")
        self.search_edit.textChanged.connect(self.refresh)
        filters_row.addWidget(self.search_edit, 1)
        self.folder_combo = QComboBox()
        self.folder_combo.currentIndexChanged.connect(self.refresh)
        filters_row.addWidget(self.folder_combo)
        self.sort_combo = QComboBox()
        self.sort_combo.addItem("Plus récentes", "modified")
        self.sort_combo.addItem("Nom", "name")
        self.sort_combo.currentIndexChanged.connect(self.refresh)
        filters_row.addWidget(self.sort_combo)
        layout.addLayout(filters_row)

        self.list_widget = QListWidget()
        self.list_widget.itemSelectionChanged.connect(self._refresh_controls)
        layout.addWidget(self.list_widget, 1)

        buttons_row = QHBoxLayout()
        self.play_button = QPushButton("▶ Réécouter")
        self.play_button.setObjectName("playButton")
        self.play_button.clicked.connect(self._toggle_playback)
        delete_button = QPushButton("Supprimer")
        delete_button.clicked.connect(self._delete_selected)
        refresh_button = QPushButton("Actualiser")
        refresh_button.clicked.connect(self.refresh)
        self.delete_button = delete_button
        self.refresh_button = refresh_button
        buttons_row.addWidget(self.play_button)
        buttons_row.addWidget(delete_button)
        buttons_row.addWidget(refresh_button)
        buttons_row.addStretch(1)
        layout.addLayout(buttons_row)

        folder_row = QHBoxLayout()
        self.create_folder_button = QPushButton("+ Dossier")
        self.create_folder_button.clicked.connect(self._create_folder)
        self.move_button = QPushButton("Déplacer vers…")
        self.move_button.clicked.connect(self._move_selected)
        self.delete_folder_button = QPushButton("Supprimer le dossier")
        self.delete_folder_button.clicked.connect(self._delete_folder)
        folder_row.addWidget(self.create_folder_button)
        folder_row.addWidget(self.move_button)
        folder_row.addWidget(self.delete_folder_button)
        folder_row.addStretch(1)
        layout.addLayout(folder_row)

        self.status_label = QLabel("Aucun enregistrement MIDI gardé.")
        self.status_label.setObjectName("statusLabel")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

    def _selected_path(self) -> str | None:
        item = self.list_widget.currentItem()
        if item is None:
            return None
        return item.data(Qt.ItemDataRole.UserRole)

    def _selected_entry(self) -> MidiLibraryEntry | None:
        path = self._selected_path()
        if path is None:
            return None
        return next(
            (entry for entry in self.library.entries() if str(entry.path) == path),
            None,
        )

    def _refresh_folder_combo(self) -> None:
        current = self.folder_combo.currentData()
        self.folder_combo.blockSignals(True)
        self.folder_combo.clear()
        self.folder_combo.addItem("Tous les dossiers", None)
        self.folder_combo.addItem("Racine", "")
        for name in self.library.folders():
            self.folder_combo.addItem(name, name)
        index = self.folder_combo.findData(current)
        self.folder_combo.setCurrentIndex(index if index >= 0 else 0)
        self.folder_combo.blockSignals(False)

    def refresh(self) -> None:
        self._refresh_folder_combo()
        selected_path = self._selected_path()
        self.list_widget.clear()
        entries = self.library.entries(
            query=self.search_edit.text(),
            sort=self.sort_combo.currentData(),
            folder=self.folder_combo.currentData(),
        )
        for entry in entries:
            date = datetime.fromtimestamp(entry.modified).strftime("%d/%m/%Y %H:%M")
            location = f"  •  {entry.folder}/" if entry.folder else ""
            item = QListWidgetItem(
                f"{entry.name}{location}  •  {format_time(entry.duration)}  •  {date}"
            )
            item.setData(Qt.ItemDataRole.UserRole, str(entry.path))
            self.list_widget.addItem(item)
            if selected_path == str(entry.path):
                self.list_widget.setCurrentItem(item)

        if not entries:
            if self.folder_combo.currentData():
                self.status_label.setText("Aucun enregistrement MIDI dans ce dossier.")
            else:
                self.status_label.setText("Aucun enregistrement MIDI gardé.")
        else:
            if self.list_widget.currentItem() is None:
                self.list_widget.setCurrentRow(0)
            self.status_label.setText(f"{len(entries)} enregistrement(s) MIDI gardé(s).")
        self._refresh_controls()

    def _toggle_playback(self) -> None:
        try:
            if self._playing:
                self.playback_engine.stop_playback()
                self._playing = False
                self.status_label.setText("Réécoute arrêtée.")
            else:
                entry = self._selected_entry()
                if entry is None:
                    raise MidiLibraryError("Sélectionne d’abord un enregistrement MIDI.")
                if self.before_playback is not None:
                    self.before_playback()
                port, soundfont = self.playback_options()
                self.playback_engine.import_midi_file(entry.path)
                self.playback_engine.start_playback(port, soundfont)
                self._playing = True
                self.status_label.setText(f"Réécoute de {entry.name}…")
        except (MidiEngineError, MidiLibraryError, OSError, ValueError) as exc:
            self._show_error(exc)
        finally:
            self._refresh_controls()

    def _delete_selected(self) -> None:
        entry = self._selected_entry()
        if entry is None:
            self._show_error(MidiLibraryError("Sélectionne d’abord un enregistrement MIDI."))
            return
        answer = QMessageBox.question(
            self,
            "Supprimer cet enregistrement MIDI",
            f"Supprimer définitivement « {entry.name} » ?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            if self._playing:
                self.playback_engine.stop_playback()
                self._playing = False
            self.library.delete(entry)
        except (MidiLibraryError, OSError) as exc:
            self._show_error(exc)
        else:
            self.refresh()
            self.status_label.setText(f"« {entry.name} » a été supprimé.")

    def _create_folder(self) -> None:
        name, accepted = QInputDialog.getText(
            self,
            "Nouveau dossier",
            "Nom du dossier :",
        )
        if not accepted:
            return
        try:
            created = self.library.create_folder(name)
        except (MidiLibraryError, OSError) as exc:
            self._show_error(exc)
        else:
            self._refresh_folder_combo()
            index = self.folder_combo.findData(created)
            if index >= 0:
                self.folder_combo.setCurrentIndex(index)
            self.refresh()
            self.status_label.setText(f"Dossier « {created} » créé.")

    def _move_selected(self) -> None:
        entry = self._selected_entry()
        if entry is None:
            self._show_error(MidiLibraryError("Sélectionne d’abord un enregistrement MIDI."))
            return
        destinations = ["Racine"] + self.library.folders()
        current = entry.folder if entry.folder else "Racine"
        name, accepted = QInputDialog.getItem(
            self,
            "Déplacer l’enregistrement",
            "Dossier de destination :",
            destinations,
            current=destinations.index(current) if current in destinations else 0,
            editable=False,
        )
        if not accepted:
            return
        target_folder = "" if name == "Racine" else name
        try:
            self.library.move_to_folder(entry, target_folder)
        except (MidiLibraryError, OSError) as exc:
            self._show_error(exc)
        else:
            self.refresh()
            self.status_label.setText(f"« {entry.name} » déplacé.")

    def _delete_folder(self) -> None:
        folder = self.folder_combo.currentData()
        if not folder:
            self._show_error(
                MidiLibraryError("Choisis un dossier dans le filtre avant de le supprimer.")
            )
            return
        answer = QMessageBox.question(
            self,
            "Supprimer le dossier",
            f"Supprimer le dossier « {folder} » ? Il doit être vide.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.library.delete_folder(folder)
        except (MidiLibraryError, OSError) as exc:
            self._show_error(exc)
        else:
            self.refresh()
            self.status_label.setText(f"Dossier « {folder} » supprimé.")

    def _update_timer(self) -> None:
        if not self._playing:
            return
        if not self.playback_engine.is_playing:
            self.playback_engine.stop_playback()
            self._playing = False
            self.status_label.setText("Réécoute terminée.")
            self._refresh_controls()

    def _refresh_controls(self) -> None:
        has_selection = self.list_widget.currentItem() is not None
        self.play_button.setText("■ Arrêter" if self._playing else "▶ Réécouter")
        self.play_button.setEnabled(self._playing or has_selection)
        self.delete_button.setEnabled(has_selection and not self._playing)
        self.list_widget.setEnabled(not self._playing)
        self.search_edit.setEnabled(not self._playing)
        self.sort_combo.setEnabled(not self._playing)
        self.refresh_button.setEnabled(not self._playing)
        self.folder_combo.setEnabled(not self._playing)
        self.create_folder_button.setEnabled(not self._playing)
        self.move_button.setEnabled(has_selection and not self._playing)
        self.delete_folder_button.setEnabled(not self._playing)

    def _show_error(self, error: Exception) -> None:
        self.status_label.setText(str(error))
        QMessageBox.critical(self, "Erreur MIDI", str(error))

    def shutdown(self) -> None:
        self.timer.stop()
        self.playback_engine.close()
