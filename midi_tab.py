"""Onglet MIDI de Mon Studio."""

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from midi_engine import (
    MidiEngine,
    MidiEngineError,
    is_virtual_midi_through,
    preferred_input_device,
    resolve_input_port,
)
from midi_library import MidiLibrary, MidiLibraryError
from preferences import Preferences
from soundfonts import available_soundfonts


def format_time(seconds: float) -> str:
    minutes = int(seconds // 60)
    remaining = seconds - minutes * 60
    return f"{minutes:02d}:{remaining:04.1f}"


class MidiTab(QWidget):
    recording_saved = Signal()

    def __init__(
        self,
        preferences: Preferences | None = None,
        library: MidiLibrary | None = None,
    ) -> None:
        super().__init__()
        self.engine = MidiEngine()
        self.preferences = preferences
        self.library = library or MidiLibrary()
        self._playing = False
        self._monitoring = False
        self._build_ui()
        if preferences is not None:
            self.set_soundfont(preferences.get("soundfont"))

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._update_timer)
        self.timer.start(50)
        self._refresh_devices()
        self._refresh_controls()
        self._update_note_label()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        title = QLabel("Instrument électronique / MIDI")
        title.setObjectName("pageTitle")
        subtitle = QLabel(
            "Relie ton clavier en USB ou via une interface MIDI, puis actualise la liste."
        )
        subtitle.setWordWrap(True)
        subtitle.setObjectName("subtitleLabel")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        device_group = QGroupBox("Périphériques MIDI")
        form = QFormLayout(device_group)

        self.input_combo = QComboBox()
        self.refresh_button = QPushButton("Actualiser")
        self.refresh_button.clicked.connect(self._refresh_devices)
        input_row = QHBoxLayout()
        input_row.addWidget(self.input_combo, 1)
        input_row.addWidget(self.refresh_button)
        form.addRow("Clavier / entrée", input_row)

        self.output_combo = QComboBox()
        form.addRow("Sortie MIDI / lecture", self.output_combo)

        self.soundfont_combo = QComboBox()
        self.soundfont_combo.addItem("Sortie MIDI ALSA (classique)", None)
        for option in available_soundfonts():
            self.soundfont_combo.addItem(option.label, option.key)
        self.soundfont_combo.setToolTip(
            "Choisis le son utilisé pour la lecture et l’écoute pendant l’enregistrement MIDI."
        )
        self.soundfont_combo.currentIndexChanged.connect(self._soundfont_changed)
        soundfont_row = QHBoxLayout()
        soundfont_row.addWidget(self.soundfont_combo, 1)
        self.monitor_button = QPushButton("▶ Écoute du clavier")
        self.monitor_button.setObjectName("monitorButton")
        self.monitor_button.setToolTip(
            "Joue sur ton clavier ou un autre instrument avec le son choisi, sans enregistrer."
        )
        self.monitor_button.clicked.connect(self._toggle_monitor)
        soundfont_row.addWidget(self.monitor_button)
        form.addRow("Son de l’instrument", soundfont_row)
        layout.addWidget(device_group)

        buttons_container = QWidget()
        buttons_container.setObjectName("transportCard")
        buttons_container.setContentsMargins(16, 16, 16, 16)
        buttons_container.setMaximumWidth(640)
        buttons_row = QHBoxLayout(buttons_container)
        buttons_row.setSpacing(16)
        self.record_button = QPushButton("● Enregistrer MIDI")
        self.record_button.setObjectName("midiRecordButton")
        self.record_button.setFixedWidth(280)
        self.record_button.clicked.connect(self._toggle_recording)
        self.play_button = QPushButton("▶ Lecture MIDI")
        self.play_button.setObjectName("playButton")
        self.play_button.setFixedWidth(280)
        self.play_button.clicked.connect(self._toggle_playback)
        buttons_row.addWidget(self.record_button, 1, Qt.AlignmentFlag.AlignCenter)
        buttons_row.addWidget(self.play_button, 1, Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(buttons_container, 0, Qt.AlignmentFlag.AlignCenter)

        self.time_label = QLabel("00:00.0")
        self.time_label.setObjectName("timeLabel")
        self.time_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.time_label)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 1000)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        layout.addWidget(self.progress_bar)

        self.note_label = QLabel("Les notes jouées apparaîtront ici.")
        self.note_label.setObjectName("noteLabel")
        self.note_label.setWordWrap(True)
        layout.addWidget(self.note_label)

        self.keep_button = QPushButton("Garder dans Mes MIDIs")
        self.keep_button.setFixedWidth(320)
        self.keep_button.clicked.connect(self._keep_recording)
        layout.addWidget(self.keep_button, 0, Qt.AlignmentFlag.AlignCenter)

        self.export_button = QPushButton("Exporter en MIDI…")
        self.export_button.setFixedWidth(320)
        self.export_button.clicked.connect(self._export_midi)
        layout.addWidget(self.export_button, 0, Qt.AlignmentFlag.AlignCenter)

        self.status_label = QLabel("Sélectionne un clavier MIDI pour commencer.")
        self.status_label.setObjectName("statusLabel")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        layout.addStretch(1)

    @staticmethod
    def _fill_devices(combo: QComboBox, devices, empty_text: str) -> None:
        combo.clear()
        for device in devices:
            combo.addItem(device.name, device.address)
        if not devices:
            combo.addItem(empty_text, None)

    def _refresh_devices(self) -> list:
        selected_input = self.input_combo.currentData()
        selected_output = self.output_combo.currentData()
        try:
            inputs = self.engine.input_devices()
            outputs = self.engine.output_devices()
        except MidiEngineError as exc:
            self._fill_devices(self.input_combo, [], "MIDI indisponible")
            self._fill_devices(self.output_combo, [], "MIDI indisponible")
            self.status_label.setText(str(exc))
            self._refresh_controls()
            return []

        self._fill_devices(self.input_combo, inputs, "Aucun clavier MIDI détecté")
        self._fill_devices(self.output_combo, outputs, "Aucune sortie MIDI détectée")
        # Signale le port virtuel Midi Through dans la liste des entrées.
        for index in range(self.input_combo.count()):
            device = next(
                (d for d in inputs if d.address == self.input_combo.itemData(index)),
                None,
            )
            if device is not None and is_virtual_midi_through(device):
                self.input_combo.setItemText(
                    index, f"{self.input_combo.itemText(index)} (virtuel)"
                )
        for combo, selected in (
            (self.input_combo, selected_input),
            (self.output_combo, selected_output),
        ):
            if selected is not None:
                index = combo.findData(selected)
                if index >= 0:
                    combo.setCurrentIndex(index)
        selected_device = next(
            (device for device in inputs if device.address == selected_input),
            None,
        )
        if inputs and (selected_device is None or is_virtual_midi_through(selected_device)):
            preferred = preferred_input_device(inputs)
            if preferred is not None:
                index = self.input_combo.findData(preferred.address)
                if index >= 0:
                    self.input_combo.setCurrentIndex(index)
        if inputs:
            self.status_label.setText(
                f"Clavier sélectionné : {self.input_combo.currentText()}. "
                "Clique sur Enregistrer MIDI puis joue."
            )
        else:
            self.status_label.setText(
                "Aucun clavier MIDI détecté. Connecte le câble USB/MIDI puis actualise."
            )
        self._refresh_controls()
        return inputs

    def set_soundfont(self, key: str | None) -> None:
        index = self.soundfont_combo.findData(key)
        if index < 0:
            return
        self.soundfont_combo.blockSignals(True)
        self.soundfont_combo.setCurrentIndex(index)
        self.soundfont_combo.blockSignals(False)
        self._refresh_controls()

    def _soundfont_changed(self, _index: int) -> None:
        if self.preferences is not None:
            try:
                self.preferences.set("soundfont", self._selected_soundfont())
            except OSError as exc:
                self.status_label.setText(f"Impossible de sauvegarder le soundfont : {exc}")
        self._refresh_controls()

    def _selected_soundfont(self) -> str | None:
        return self.soundfont_combo.currentData()

    def _toggle_recording(self) -> None:
        try:
            if self.engine.is_recording:
                self.engine.stop_recording()
                self.progress_bar.setRange(0, 1000)
                self.progress_bar.setValue(0)
                self.time_label.setText(format_time(self.engine.duration))
                self._update_note_label()
                self.status_label.setText(
                    f"Enregistrement MIDI terminé ({format_time(self.engine.duration)})."
                )
            else:
                # Ré-détecte les périphériques au départ : un clavier branché après
                # l’ouverture de l’onglet est préféré au port virtuel Midi Through,
                # qui ne reçoit rien tant qu’aucun clavier n’y est routé.
                inputs = self._refresh_devices()
                device = resolve_input_port(inputs, self.input_combo.currentData())
                self.engine.start_recording(device.address, self._selected_soundfont())
                self.note_label.setText("Enregistrement… joue du clavier.")
                self.status_label.setText("Enregistrement MIDI en cours…")
        except MidiEngineError as exc:
            self._show_error(exc)
        finally:
            if self._playing and not self.engine.is_playing:
                self._playing = False
                self.progress_bar.setValue(0)
                self.time_label.setText(format_time(self.engine.duration))
            self._monitoring = self.engine.is_monitoring
            self._refresh_controls()

    def _stop_monitor(self) -> None:
        if self._monitoring:
            self.engine.stop_monitor()
            self._monitoring = False

    def _toggle_monitor(self) -> None:
        try:
            if self._monitoring:
                self._stop_monitor()
                self.status_label.setText("Écoute du clavier arrêtée.")
            else:
                soundfont = self._selected_soundfont()
                if soundfont is None:
                    raise MidiEngineError("Choisis un soundfont pour écouter le clavier.")
                self.engine.start_monitor(soundfont)
                self._monitoring = True
                self.status_label.setText(
                    f"Écoute du clavier avec {self.soundfont_combo.currentText()}… "
                    "Joue sans enregistrer."
                )
        except MidiEngineError as exc:
            self._show_error(exc)
        finally:
            self._refresh_controls()

    def _toggle_playback(self) -> None:
        try:
            self._stop_monitor()
            if self._playing:
                self.engine.stop_playback()
                self._playing = False
                self.progress_bar.setValue(0)
                self.time_label.setText(format_time(self.engine.duration))
                self.status_label.setText("Lecture MIDI arrêtée.")
            else:
                port = self.output_combo.currentData()
                soundfont = self._selected_soundfont()
                if soundfont is None and not port:
                    raise MidiEngineError("Sélectionne une sortie MIDI ou un soundfont.")
                self.engine.start_playback(port, soundfont)
                self._playing = True
                if soundfont is not None:
                    self.status_label.setText(
                        f"Lecture MIDI avec {self.soundfont_combo.currentText()}…"
                    )
                else:
                    self.status_label.setText("Lecture MIDI en cours…")
        except MidiEngineError as exc:
            self._show_error(exc)
        finally:
            self._monitoring = self.engine.is_monitoring
            self._refresh_controls()

    def _keep_recording(self) -> None:
        try:
            if self.engine.midi_file is None:
                raise MidiEngineError("Enregistre d’abord des notes MIDI avant de les garder.")
            entry = self.library.add_midi(self.engine.midi_file)
        except (MidiEngineError, MidiLibraryError, OSError, ValueError) as exc:
            self._show_error(exc)
        else:
            self.recording_saved.emit()
            self.status_label.setText(f"« {entry.name} » gardé dans Mes MIDIs.")

    def _export_midi(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Exporter les notes MIDI",
            "enregistrement.mid",
            "Fichiers MIDI (*.mid *.midi)",
        )
        if not path:
            return
        if not path.lower().endswith((".mid", ".midi")):
            path += ".mid"
        try:
            self.engine.export_midi(path)
        except (MidiEngineError, OSError, ValueError) as exc:
            self._show_error(exc)
        else:
            self.status_label.setText(f"Fichier MIDI exporté : {path}")

    def _update_timer(self) -> None:
        if self._monitoring and not self.engine.is_monitoring:
            self._monitoring = False
            self.status_label.setText("Écoute du clavier arrêtée.")
            self._refresh_controls()
        if self.engine.is_recording:
            self.progress_bar.setRange(0, 0)
            self.time_label.setText(format_time(self.engine.recording_elapsed))
            return

        if self.progress_bar.maximum() == 0:
            self.progress_bar.setRange(0, 1000)
            self.progress_bar.setValue(0)

        if self._playing:
            if not self.engine.is_playing:
                self.engine.stop_playback()
                self._playing = False
                self.progress_bar.setValue(0)
                self.time_label.setText(format_time(self.engine.duration))
                self.status_label.setText("Lecture MIDI terminée.")
                self._refresh_controls()
            else:
                progress = (
                    int(1000 * self.engine.playback_elapsed / self.engine.duration)
                    if self.engine.duration > 0
                    else 0
                )
                self.progress_bar.setValue(progress)
                self.time_label.setText(format_time(self.engine.playback_elapsed))

    def _refresh_controls(self) -> None:
        recording = self.engine.is_recording
        monitoring = self._monitoring
        busy = recording or self._playing
        self.record_button.setText(
            "■ Arrêter" if recording else "● Enregistrer MIDI"
        )
        self.play_button.setText("■ Arrêter" if self._playing else "▶ Lecture MIDI")
        self.play_button.setEnabled(
            not monitoring
            and (self._playing or (self.engine.has_recording and not recording))
        )
        self.monitor_button.setText(
            "■ Arrêter l’écoute" if monitoring else "▶ Écoute du clavier"
        )
        self.monitor_button.setEnabled(not recording and not self._playing)
        self.keep_button.setEnabled(self.engine.has_recording and not busy)
        self.export_button.setEnabled(self.engine.has_recording and not busy)
        soundfont = self._selected_soundfont()
        self.input_combo.setEnabled(not busy)
        self.output_combo.setEnabled(not busy and soundfont is None)
        self.output_combo.setToolTip(
            "Utilisée avec la sortie MIDI ALSA classique. Avec un soundfont, la sortie audio par défaut est utilisée."
        )
        self.soundfont_combo.setEnabled(not busy and not monitoring)
        self.refresh_button.setEnabled(not busy)

    def _update_note_label(self) -> None:
        notes = self.engine.note_names
        if notes:
            self.note_label.setText("Notes détectées : " + ", ".join(notes))
        elif self.engine.has_recording:
            self.note_label.setText("Prise MIDI enregistrée.")
        else:
            self.note_label.setText("Les notes jouées apparaîtront ici.")

    def _show_error(self, error: Exception) -> None:
        self.status_label.setText(str(error))
        QMessageBox.critical(self, "Erreur MIDI", str(error))

    def reset(self) -> None:
        self._stop_monitor()
        if self._playing:
            self.engine.stop_playback()
            self._playing = False
        self.engine.clear_midi()
        self.progress_bar.setRange(0, 1000)
        self.progress_bar.setValue(0)
        self.time_label.setText("00:00.0")
        self._update_note_label()
        self._refresh_controls()
        self.status_label.setText("Sélectionne un clavier MIDI pour commencer.")

    def shutdown(self) -> None:
        self.timer.stop()
        self._monitoring = False
        self.engine.close()
