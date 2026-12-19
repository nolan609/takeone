"""Interface graphique de TakeOne."""

from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from audio_engine import AudioEngine, AudioEngineError
from editor_tab import EditorTab
from feedback import SUPPORT_EMAIL, open_report_problem
from library import LibraryError
from library_tab import LibraryTab
from midi_library import MidiLibrary
from midi_library_tab import MidiLibraryTab
from midi_editor_tab import MidiEditorTab
from midi_tab import MidiTab
from metronome import MetronomeEngine, MetronomeError
from preferences import Preferences
from project import ProjectError, ProjectManager
from track_tab import TrackTab
from theme import apply_brightness


def format_time(seconds: float) -> str:
    minutes = int(seconds // 60)
    remaining = seconds - minutes * 60
    return f"{minutes:02d}:{remaining:04.1f}"


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        self.engine = AudioEngine()
        self.metronome = MetronomeEngine()
        self.project_manager = ProjectManager()
        self.preferences = Preferences()
        self.current_project_path: Path | None = None
        self._shortcuts: list[QShortcut] = []
        self._playing = False
        self._dark_mode = False

        self.setWindowTitle("TakeOne — Audio & MIDI")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.resize(1280, 800)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._update_timer)
        self.timer.start(50)
        self._build_ui()
        self._refresh_devices()
        self._refresh_controls()
        self._build_project_menu()
        self._build_shortcuts()
        self._apply_preferences()

    def _build_ui(self) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        title = QLabel("TakeOne")
        title.setObjectName("appTitle")
        subtitle = QLabel("Enregistre l’audio ou les notes de ton instrument électronique.")
        subtitle.setObjectName("subtitleLabel")
        title_row = QHBoxLayout()
        title_row.addWidget(title)
        title_row.addStretch(1)
        self.report_button = QPushButton("Signaler un problème")
        self.report_button.clicked.connect(self._report_problem)
        title_row.addWidget(self.report_button)
        layout.addLayout(title_row)
        layout.addWidget(subtitle)

        input_group = QGroupBox("Entrée audio")
        input_form = QFormLayout(input_group)

        self.device_combo = QComboBox()
        self.refresh_devices_button = QPushButton("Actualiser")
        self.refresh_devices_button.clicked.connect(self._refresh_devices)
        device_row = QHBoxLayout()
        device_row.addWidget(self.device_combo, 1)
        device_row.addWidget(self.refresh_devices_button)
        input_form.addRow("Périphérique", device_row)

        self.sample_rate_combo = QComboBox()
        self.sample_rate_combo.addItems(["44100", "48000", "96000"])
        self.sample_rate_combo.setCurrentText("48000")
        input_form.addRow("Fréquence (Hz)", self.sample_rate_combo)

        self.output_combo = QComboBox()
        input_form.addRow("Sortie audio", self.output_combo)
        self.latency_combo = QComboBox()
        self.latency_combo.addItem("Automatique", None)
        for milliseconds in (10, 20, 40, 80):
            self.latency_combo.addItem(f"{milliseconds} ms", milliseconds / 1000.0)
        input_form.addRow("Latence", self.latency_combo)
        layout.addWidget(input_group)

        buttons_container = QWidget()
        buttons_container.setObjectName("transportCard")
        buttons_container.setContentsMargins(16, 16, 16, 16)
        buttons_container.setMaximumWidth(760)
        buttons_row = QHBoxLayout(buttons_container)
        buttons_row.setSpacing(16)
        self.record_button = QPushButton("● Enregistrer")
        self.record_button.setObjectName("audioRecordButton")
        self.record_button.setFixedWidth(300)
        self.record_button.clicked.connect(self._toggle_recording)
        self.play_button = QPushButton("▶ Lecture")
        self.play_button.setObjectName("playButton")
        self.play_button.setFixedWidth(300)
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
        self.level_bar = QProgressBar()
        self.level_bar.setRange(0, 100)
        self.level_bar.setValue(0)
        self.level_bar.setTextVisible(False)
        self.level_bar.setToolTip("Niveau audio")
        layout.addWidget(self.level_bar)
        self.clipping_label = QLabel("")
        self.clipping_label.setObjectName("mutedLabel")
        layout.addWidget(self.clipping_label)

        volume_group = QGroupBox("Réglage de la lecture")
        volume_layout = QHBoxLayout(volume_group)
        self.volume_slider = QSlider(Qt.Orientation.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setValue(80)
        self.volume_slider.valueChanged.connect(self._change_volume)
        self.volume_label = QLabel("80 %")
        self.volume_label.setObjectName("valueLabel")
        self.volume_label.setMinimumWidth(45)
        volume_layout.addWidget(QLabel("Volume"))
        volume_layout.addWidget(self.volume_slider, 1)
        volume_layout.addWidget(self.volume_label)
        layout.addWidget(volume_group)

        metronome_group = QGroupBox("Métronome")
        metronome_layout = QHBoxLayout(metronome_group)
        self.bpm_spin = QSpinBox()
        self.bpm_spin.setRange(40, 240)
        self.bpm_spin.setValue(120)
        self.bpm_spin.setSuffix(" BPM")
        metronome_layout.addWidget(self.bpm_spin)
        self.metronome_button = QPushButton("▶ Démarrer")
        self.metronome_button.clicked.connect(self._toggle_metronome)
        metronome_layout.addWidget(self.metronome_button)
        metronome_layout.addStretch(1)
        layout.addWidget(metronome_group)

        self.export_button = QPushButton("Exporter audio…")
        self.export_button.setFixedWidth(360)
        self.export_button.clicked.connect(self._export_wav)
        layout.addWidget(self.export_button, 0, Qt.AlignmentFlag.AlignCenter)

        self.keep_button = QPushButton("Garder dans Mes audios")
        self.keep_button.setFixedWidth(360)
        layout.addWidget(self.keep_button, 0, Qt.AlignmentFlag.AlignCenter)

        self.status_label = QLabel("Sélectionne une entrée audio pour commencer.")
        self.status_label.setObjectName("statusLabel")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        layout.addStretch(1)

        # Chaque onglet a son propre moteur pour éviter de remplacer la prise en cours.
        self.midi_library = MidiLibrary()
        self.midi_tab = MidiTab(self.preferences, self.midi_library)
        self.midi_library_tab = MidiLibraryTab(
            self.midi_library,
            playback_options=self._midi_playback_options,
            before_playback=self.midi_tab._stop_monitor,
        )
        self.midi_tab.recording_saved.connect(self.midi_library_tab.refresh)
        self.midi_editor_tab = MidiEditorTab(self.midi_tab.engine)
        self.track_tab = TrackTab(self.engine)
        self.library_tab = LibraryTab(self.engine)
        self.editor_tab = EditorTab()
        self.keep_button.clicked.connect(self._keep_current_recording)
        self.tabs = QTabWidget(self)
        self.tabs.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding,
        )
        audio_scroll = QScrollArea()
        audio_scroll.setObjectName("audioScroll")
        audio_scroll.setWidgetResizable(True)
        audio_scroll.setWidget(central)
        self.tabs.addTab(audio_scroll, "Audio")
        self.tabs.addTab(self.library_tab, "Mes audios")
        self.tabs.addTab(self.midi_library_tab, "Mes MIDIs")
        self.tabs.addTab(self.editor_tab, "Éditeur audio")
        self.tabs.addTab(self.track_tab, "Pistes")
        self.tabs.addTab(self.midi_tab, "MIDI")
        self.tabs.addTab(self.midi_editor_tab, "Éditeur MIDI")
        self.tabs.currentChanged.connect(self._on_tab_changed)

        self.mode_toggle = QPushButton("Passer en mode sombre")
        self.mode_toggle.setObjectName("modeToggle")
        self.mode_toggle.setFixedWidth(190)
        self.mode_toggle.setToolTip("Changer le thème de TakeOne")
        self.mode_toggle.clicked.connect(self._toggle_mode)
        brightness_corner = QWidget()
        brightness_layout = QHBoxLayout(brightness_corner)
        brightness_layout.setContentsMargins(0, 0, 8, 0)
        brightness_layout.addWidget(self.mode_toggle)
        brightness_layout.addStretch(1)
        for text, slot, object_name in (
            ("−", self.showMinimized, "windowControlButton"),
            ("□", self._toggle_maximize, "windowControlButton"),
            ("×", self.close, "windowCloseButton"),
        ):
            button = QPushButton(text)
            button.setObjectName(object_name)
            button.setFixedSize(28, 28)
            button.clicked.connect(slot)
            brightness_layout.addWidget(button)
        self.tabs.setCornerWidget(brightness_corner)
        self.setCentralWidget(self.tabs)

    def _report_problem(self) -> None:
        """Ouvre le canal de contact et guide l'utilisateur si besoin."""
        result = open_report_problem()
        if result == "copied":
            self.status_label.setText(
                f"Aucun canal de contact disponible : adresse copiée ({SUPPORT_EMAIL})."
            )
        elif result == "failed":
            self._show_error(
                LibraryError(f"Impossible d’ouvrir le contact. Écris directement à {SUPPORT_EMAIL}.")
            )

    def _build_project_menu(self) -> None:
        menu = self.menuBar().addMenu("Fichier")
        actions = (
            ("Nouveau projet", "Ctrl+N", self._new_project),
            ("Ouvrir un projet…", "Ctrl+O", self._open_project),
            ("Enregistrer le projet…", "Ctrl+S", self._save_project),
        )
        for text, shortcut, slot in actions:
            action = QAction(text, self)
            action.setShortcut(QKeySequence(shortcut))
            action.triggered.connect(slot)
            menu.addAction(action)

    def _build_shortcuts(self) -> None:
        for key, slot in (
            ("Ctrl+Z", self.editor_tab.undo),
            ("Ctrl+Shift+Z", self.editor_tab.redo),
            ("Ctrl+Y", self.editor_tab.redo),
        ):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(slot)
            self._shortcuts.append(shortcut)

    def _update_mode_button(self) -> None:
        self.mode_toggle.setText(
            "Passer en mode clair" if self._dark_mode else "Passer en mode sombre"
        )

    def _toggle_mode(self) -> None:
        self._dark_mode = not self._dark_mode
        value = 0 if self._dark_mode else 100
        apply_brightness(value)
        self.preferences.set("brightness", value)
        self._update_mode_button()

    def _toggle_maximize(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.windowHandle() is not None:
            self.windowHandle().startSystemMove()
        super().mousePressEvent(event)

    def _apply_preferences(self) -> None:
        values = self.preferences.values
        self._dark_mode = values["brightness"] < 50
        self._update_mode_button()
        apply_brightness(0 if self._dark_mode else 100)
        self.bpm_spin.setValue(int(values["bpm"]))
        output_index = self.output_combo.findData(values["output_device"])
        if output_index >= 0:
            self.output_combo.setCurrentIndex(output_index)
        latency_index = self.latency_combo.findData(values["latency"])
        if latency_index >= 0:
            self.latency_combo.setCurrentIndex(latency_index)
        self.midi_tab.set_soundfont(values.get("soundfont"))

    def _save_preferences(self) -> None:
        self.preferences.values.update(
            {
                "brightness": 0 if self._dark_mode else 100,
                "output_device": self.output_combo.currentData(),
                "latency": self.latency_combo.currentData(),
                "bpm": self.bpm_spin.value(),
            }
        )
        try:
            self.preferences.save()
        except OSError:
            pass

    def _new_project(self) -> None:
        if self.engine.is_recording or self.midi_tab.engine.is_recording:
            self._show_error(AudioEngineError("Arrête les enregistrements en cours avant de créer un projet."))
            return
        answer = QMessageBox.question(
            self,
            "Nouveau projet",
            "Créer un nouveau projet ?\nLa prise audio en cours et les notes MIDI seront effacées. Les prises de Mes audios seront conservées.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        self._playing = False
        self.engine.clear_audio()
        self.editor_tab.clear_audio(record_history=False)
        self.midi_tab.reset()
        self.track_tab.reset()
        self.midi_editor_tab.refresh()
        self.current_project_path = None
        self.progress_bar.setRange(0, 1000)
        self.progress_bar.setValue(0)
        self.time_label.setText("00:00.0")
        self.level_bar.setValue(0)
        self.clipping_label.setText("")
        self._refresh_controls()
        self.tabs.setCurrentIndex(0)
        self.status_label.setText("Nouveau projet créé. Tes prises de Mes audios sont conservées.")

    def _save_project(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Enregistrer le projet",
            str(self.current_project_path or Path("takeone.takeone")),
            "Projets TakeOne (*.takeone *.monstudio)",
        )
        if not path:
            return
        self._save_preferences()
        current_audio = (
            (self.engine.audio_samples, self.engine.sample_rate)
            if self.engine.has_recording
            else None
        )
        try:
            saved = self.project_manager.save_project(
                path,
                self.library_tab.library,
                midi=self.midi_tab.engine.midi_file,
                preferences=self.preferences.values,
                current_audio=current_audio,
            )
        except ProjectError as exc:
            self._show_error(exc)
            return
        self.current_project_path = saved
        self.status_label.setText(f"Projet enregistré : {saved.name}")

    def _open_project(self) -> None:
        if self.engine.is_recording or self.midi_tab.engine.is_recording:
            self._show_error(AudioEngineError("Arrête les enregistrements en cours avant d’ouvrir un projet."))
            return
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Ouvrir un projet",
            "",
            "Projets TakeOne (*.takeone *.monstudio)",
        )
        if not path:
            return
        try:
            loaded = self.project_manager.load_project(path)
            library = self.library_tab.library
            for item in loaded.audio:
                entry = library.import_file(item.path, item.favorite)
                if item.folder:
                    if item.folder not in library.folders():
                        library.create_folder(item.folder)
                    library.move_to_folder(entry, item.folder)

            # Un projet décrit l’état complet : ne pas conserver l’ancien contenu
            # lorsque le fichier ne contient ni audio courant ni MIDI.
            self._playing = False
            self.engine.clear_audio()
            self.editor_tab.clear_audio(record_history=False)
            self.midi_tab.reset()
            self.track_tab.reset()
            self.progress_bar.setRange(0, 1000)
            self.progress_bar.setValue(0)
            self.time_label.setText("00:00.0")
            self.level_bar.setValue(0)
            self.clipping_label.setText("")
            if loaded.midi_path is not None:
                self.midi_tab.engine.import_midi_file(loaded.midi_path)
            if loaded.current_audio_path is not None:
                self.engine.load_audio(loaded.current_audio_path)
                self.editor_tab.load_audio(loaded.current_audio_path)
            for key, value in loaded.preferences.items():
                if key in self.preferences.values:
                    self.preferences.values[key] = value
            self.preferences._validate()
        except Exception as exc:
            self._show_error(ProjectError(str(exc)))
            return
        self.library_tab.refresh()
        self.editor_tab.refresh_library()
        self.midi_editor_tab.refresh()
        self._apply_preferences()
        self._refresh_controls()
        self.current_project_path = loaded.path
        self.status_label.setText(f"Projet chargé : {loaded.path.name}")

    def _midi_playback_options(self) -> tuple[str | None, str | None]:
        return (
            self.midi_tab.output_combo.currentData(),
            self.midi_tab._selected_soundfont(),
        )

    def _on_tab_changed(self, index: int) -> None:
        if self.tabs.widget(index) is self.editor_tab:
            self.editor_tab.refresh_library()
        elif self.tabs.widget(index) is self.midi_editor_tab:
            self.midi_editor_tab.refresh()
        elif self.tabs.widget(index) is self.midi_library_tab:
            self.midi_library_tab.refresh()

    def _refresh_devices(self) -> None:
        selected_input = self.device_combo.currentData()
        selected_output = self.output_combo.currentData()
        self.output_combo.clear()
        self.output_combo.addItem("Sortie par défaut", None)
        try:
            for index, name in self.engine.output_devices():
                self.output_combo.addItem(name, index)
        except AudioEngineError:
            pass
        output_index = self.output_combo.findData(selected_output)
        if output_index >= 0:
            self.output_combo.setCurrentIndex(output_index)

        try:
            devices = self.engine.input_devices()
        except AudioEngineError as exc:
            self.device_combo.clear()
            self.device_combo.addItem("Audio indisponible", None)
            self.status_label.setText(str(exc))
            return

        self.device_combo.clear()
        pc_microphone = self.engine.pc_microphone_device(devices)
        if pc_microphone is not None:
            self.device_combo.addItem("Microphone du PC (sans câble)", pc_microphone)

        for index, name in devices:
            self.device_combo.addItem(name, index)

        if selected_input is not None:
            input_index = self.device_combo.findData(selected_input)
            if input_index >= 0:
                self.device_combo.setCurrentIndex(input_index)
        elif pc_microphone is not None:
            self.device_combo.setCurrentIndex(0)

        if self.device_combo.currentData() == pc_microphone and pc_microphone is not None:
            self.status_label.setText(
                "Microphone du PC sélectionné (sans câble). Clique sur Enregistrer."
            )
        elif devices:
            self.status_label.setText("Entrée audio prête. Clique sur Enregistrer.")
        else:
            self.device_combo.addItem("Aucune entrée détectée", None)
            self.status_label.setText(
                "Aucune entrée audio détectée. Vérifie le microphone ou l’interface audio."
            )

    def _selected_latency(self) -> float | None:
        return self.latency_combo.currentData()

    def _toggle_metronome(self) -> None:
        try:
            if self.metronome.is_playing:
                self.metronome.stop()
                self.metronome_button.setText("▶ Démarrer")
                self.status_label.setText("Métronome arrêté.")
            else:
                self.metronome.start(
                    self.bpm_spin.value(),
                    self.output_combo.currentData(),
                    self._selected_latency(),
                )
                self.metronome_button.setText("■ Arrêter")
                self.status_label.setText(f"Métronome à {self.bpm_spin.value()} BPM.")
        except MetronomeError as exc:
            self._show_error(exc)

    def _toggle_recording(self) -> None:
        try:
            if self.engine.is_recording:
                self.engine.stop_recording()
                self.progress_bar.setRange(0, 1000)
                self.progress_bar.setValue(0)
                self.time_label.setText(format_time(self.engine.duration))
                self.status_label.setText(
                    f"Enregistrement terminé ({format_time(self.engine.duration)}). "
                    "Tu peux l’écouter ou l’exporter."
                )
            else:
                device_index = self.device_combo.currentData()
                if device_index is None:
                    raise AudioEngineError("Sélectionne d’abord une entrée audio.")
                sample_rate = int(self.sample_rate_combo.currentText())
                self.engine.start_recording(
                    device_index,
                    sample_rate,
                    self._selected_latency(),
                )
                self.status_label.setText("Enregistrement en cours… Clique sur Arrêter quand tu as fini.")
        except AudioEngineError as exc:
            self._show_error(exc)
        finally:
            if self._playing and not self.engine.is_playing:
                self._playing = False
                self.progress_bar.setValue(0)
                self.time_label.setText(format_time(self.engine.duration))
            self._refresh_controls()

    def _toggle_playback(self) -> None:
        try:
            if self._playing:
                self.engine.stop_playback()
                self._playing = False
                self.progress_bar.setValue(0)
                self.time_label.setText(format_time(self.engine.duration))
                self.status_label.setText("Lecture arrêtée.")
            else:
                self.engine.start_playback(
                    self.output_combo.currentData(),
                    self._selected_latency(),
                )
                self._playing = True
                self.status_label.setText("Lecture en cours…")
        except AudioEngineError as exc:
            self._show_error(exc)
        finally:
            self._refresh_controls()

    def _change_volume(self, value: int) -> None:
        self.engine.set_playback_volume(value / 100)
        self.volume_label.setText(f"{value} %")

    def _export_wav(self) -> None:
        path, selected_filter = QFileDialog.getSaveFileName(
            self,
            "Exporter l’enregistrement",
            "enregistrement.wav",
            "WAV (*.wav);;MP3 (*.mp3);;FLAC (*.flac);;OGG (*.ogg)",
        )
        if not path:
            return
        extensions = (".wav", ".mp3", ".flac", ".ogg")
        if not any(path.lower().endswith(extension) for extension in extensions):
            path += next(
                (extension for extension in extensions if extension in selected_filter),
                ".wav",
            )

        try:
            self.engine.export_audio(path)
        except (AudioEngineError, OSError, ValueError) as exc:
            self._show_error(exc)
        else:
            self.status_label.setText(f"Fichier exporté : {path}")

    def _keep_current_recording(self) -> None:
        try:
            entry = self.library_tab.add_current_recording()
        except (AudioEngineError, LibraryError, OSError, ValueError) as exc:
            self._show_error(exc)
        else:
            self.status_label.setText(f"« {entry.name} » a été gardé dans Mes audios.")

    def _update_level_meter(self) -> None:
        self.level_bar.setValue(round(min(1.0, self.engine.peak_level) * 100))
        self.clipping_label.setText("⚠ Saturation détectée" if self.engine.clipping else "")

    def _update_timer(self) -> None:
        self._update_level_meter()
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
                self.status_label.setText("Lecture terminée.")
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
        busy = recording or self._playing
        self.record_button.setText("■ Arrêter" if recording else "● Enregistrer")
        self.play_button.setText("■ Arrêter" if self._playing else "▶ Lecture")
        self.play_button.setEnabled(self.engine.has_recording and not recording)
        self.export_button.setEnabled(self.engine.has_recording and not busy)
        self.keep_button.setEnabled(self.engine.has_recording and not busy)
        self.device_combo.setEnabled(not busy)
        self.sample_rate_combo.setEnabled(not busy)
        self.output_combo.setEnabled(not busy)
        self.latency_combo.setEnabled(not busy)
        self.refresh_devices_button.setEnabled(not busy)

    def _show_error(self, error: Exception) -> None:
        self.status_label.setText(str(error))
        QMessageBox.critical(self, "Erreur audio", str(error))

    def closeEvent(self, event) -> None:
        if not self.editor_tab.can_close():
            event.ignore()
            return
        if self.engine.is_recording or self.midi_tab.engine.is_recording:
            answer = QMessageBox.question(
                self,
                "Enregistrement en cours",
                "Un enregistrement est en cours. Fermer quand même ?\n"
                "La prise en cours sera perdue.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        self._save_preferences()
        self.timer.stop()
        self.metronome.close()
        self.engine.close()
        self.track_tab.shutdown()
        self.midi_tab.shutdown()
        self.midi_library_tab.shutdown()
        self.library_tab.shutdown()
        self.editor_tab.shutdown()
        event.accept()
