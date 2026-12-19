"""Onglet de mixage multi-pistes de Mon Studio."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from audio_engine import AudioEngine, AudioEngineError
from multitrack import Track, TrackError, TrackMixer


class TrackTab(QWidget):
    def __init__(self, source_engine: AudioEngine) -> None:
        super().__init__()
        self.source_engine = source_engine
        self.mixer = TrackMixer()
        self.playback_engine = AudioEngine()
        self._playing = False
        self._build_ui()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._update_timer)
        self.timer.start(50)
        self._refresh()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)
        title = QLabel("Pistes et mixeur")
        title.setObjectName("pageTitle")
        subtitle = QLabel("Ajoute des prises, règle leur volume et écoute le mixage.")
        subtitle.setObjectName("subtitleLabel")
        layout.addWidget(title)
        layout.addWidget(subtitle)
        self.source_label = QLabel()
        self.source_label.setObjectName("mutedLabel")
        layout.addWidget(self.source_label)

        self.list_widget = QListWidget()
        self.list_widget.itemSelectionChanged.connect(self._selected_changed)
        layout.addWidget(self.list_widget, 1)

        buttons_row = QHBoxLayout()
        self.add_current_button = QPushButton("Ajouter la prise audio")
        self.add_current_button.clicked.connect(self.add_current_recording)
        add_file_button = QPushButton("Ajouter un fichier…")
        add_file_button.clicked.connect(self.add_audio_file)
        remove_button = QPushButton("Supprimer")
        remove_button.clicked.connect(self.remove_selected)
        buttons_row.addWidget(self.add_current_button)
        buttons_row.addWidget(add_file_button)
        buttons_row.addWidget(remove_button)
        buttons_row.addStretch(1)
        layout.addLayout(buttons_row)

        group = QGroupBox("Piste sélectionnée")
        form = QFormLayout(group)
        self.volume_slider = QSlider(Qt.Orientation.Horizontal)
        self.volume_slider.setRange(0, 200)
        self.volume_slider.setValue(100)
        self.volume_slider.valueChanged.connect(self._volume_changed)
        form.addRow("Volume", self.volume_slider)
        self.offset_spin = QDoubleSpinBox()
        self.offset_spin.setRange(0.0, 3600.0)
        self.offset_spin.setDecimals(3)
        self.offset_spin.setSuffix(" s")
        self.offset_spin.valueChanged.connect(self._offset_changed)
        form.addRow("Décalage", self.offset_spin)
        self.mute_check = QCheckBox()
        self.mute_check.setToolTip("Couper cette piste")
        self.mute_check.toggled.connect(self._mute_changed)
        form.addRow("Muet", self.mute_check)
        self.solo_check = QCheckBox()
        self.solo_check.setToolTip("Écouter uniquement cette piste")
        self.solo_check.toggled.connect(self._solo_changed)
        form.addRow("Solo", self.solo_check)
        layout.addWidget(group)

        transport_row = QHBoxLayout()
        self.play_button = QPushButton("▶ Écouter le mix")
        self.play_button.setObjectName("playButton")
        self.play_button.clicked.connect(self.toggle_playback)
        transport_row.addWidget(self.play_button)
        export_button = QPushButton("Exporter le mix…")
        export_button.clicked.connect(self.export_mix)
        transport_row.addWidget(export_button)
        transport_row.addStretch(1)
        layout.addLayout(transport_row)
        self.status_label = QLabel("Ajoute une piste pour commencer.")
        self.status_label.setObjectName("statusLabel")
        layout.addWidget(self.status_label)
        self._update_source_label()

    def _update_source_label(self) -> None:
        if self.source_engine.is_recording:
            text = f"Enregistrement en cours : {self.source_engine.recording_elapsed:.2f} s"
            button_text = "Enregistrement en cours…"
            enabled = False
        elif self.source_engine.has_recording:
            duration = self.source_engine.duration
            text = f"Prise en cours : {duration:.2f} s • {self.source_engine.sample_rate} Hz"
            button_text = f"Ajouter la prise en cours ({duration:.2f} s)"
            enabled = True
        else:
            text = "Aucune prise en cours. Enregistre ou importe une prise dans l’onglet Audio."
            button_text = "Ajouter la prise audio"
            enabled = False
        if self.source_label.text() != text:
            self.source_label.setText(text)
        if self.add_current_button.text() != button_text:
            self.add_current_button.setText(button_text)
        self.add_current_button.setEnabled(enabled)
        self.add_current_button.setToolTip(text)

    def _refresh(self) -> None:
        row = self.list_widget.currentRow()
        self.list_widget.clear()
        for track in self.mixer.tracks:
            item = QListWidgetItem(f"{track.name}  •  {track.duration:.2f} s")
            self.list_widget.addItem(item)
        if self.mixer.tracks:
            self.list_widget.setCurrentRow(min(max(row, 0), len(self.mixer.tracks) - 1))
        else:
            self.status_label.setText("Aucune piste pour le moment.")
        self._selected_changed()
        self._update_source_label()

    def _selected_track(self) -> Track | None:
        row = self.list_widget.currentRow()
        if 0 <= row < len(self.mixer.tracks):
            return self.mixer.tracks[row]
        return None

    def _selected_changed(self) -> None:
        track = self._selected_track()
        enabled = track is not None
        for widget in (self.volume_slider, self.offset_spin, self.mute_check, self.solo_check):
            widget.setEnabled(enabled)
        if track is None:
            return
        self.volume_slider.blockSignals(True)
        self.offset_spin.blockSignals(True)
        self.mute_check.blockSignals(True)
        self.solo_check.blockSignals(True)
        self.volume_slider.setValue(round(track.volume * 100))
        self.offset_spin.setValue(track.offset)
        self.mute_check.setChecked(track.muted)
        self.solo_check.setChecked(track.solo)
        for widget in (self.volume_slider, self.offset_spin, self.mute_check, self.solo_check):
            widget.blockSignals(False)

    def add_current_recording(self) -> None:
        if self.source_engine.is_recording:
            self._show_error(TrackError("Arrête l’enregistrement avant d’ajouter la prise."))
            return
        if not self.source_engine.has_recording:
            self._show_error(TrackError("Enregistre d’abord une prise audio."))
            return
        track = Track(
            f"Piste {len(self.mixer.tracks) + 1}",
            self.source_engine.audio_samples,
            self.source_engine.sample_rate,
        )
        self.mixer.add_track(track)
        self._refresh()
        self.status_label.setText(
            f"« {track.name} » ajoutée depuis la prise en cours ({track.duration:.2f} s)."
        )

    def add_audio_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Ajouter un fichier audio",
            "",
            "Fichiers audio (*.wav *.mp3 *.flac *.ogg);;Tous les fichiers (*)",
        )
        if not path:
            return
        try:
            from media_io import read_audio

            samples, sample_rate = read_audio(path)
            track = Track(Path(path).stem, samples, sample_rate)
            self.mixer.add_track(track)
        except Exception as exc:
            self._show_error(TrackError(f"Impossible d’ajouter ce fichier : {exc}"))
            return
        self._refresh()
        self.status_label.setText(f"« {track.name} » ajoutée au mixeur.")

    def remove_selected(self) -> None:
        track = self._selected_track()
        if track is None:
            return
        self.mixer.remove_track(track)
        self._refresh()
        self.status_label.setText("Piste supprimée du mixeur.")

    def _volume_changed(self, value: int) -> None:
        track = self._selected_track()
        if track is not None:
            track.volume = value / 100.0

    def _offset_changed(self, value: float) -> None:
        track = self._selected_track()
        if track is not None:
            track.offset = float(value)

    def _mute_changed(self, checked: bool) -> None:
        track = self._selected_track()
        if track is not None:
            track.muted = checked

    def _solo_changed(self, checked: bool) -> None:
        track = self._selected_track()
        if track is not None:
            track.solo = checked

    def toggle_playback(self) -> None:
        try:
            if self._playing:
                self.playback_engine.stop_playback()
                self._playing = False
                self.play_button.setText("▶ Écouter le mix")
                self.status_label.setText("Lecture du mix arrêtée.")
                return
            mix = self.mixer.mixdown(self.playback_engine.sample_rate)
            if mix.size == 0:
                raise TrackError("Le mixeur ne contient aucun son à écouter.")
            self.playback_engine.set_audio_samples(mix, self.playback_engine.sample_rate)
            self.playback_engine.start_playback()
            self._playing = True
            self.play_button.setText("■ Arrêter")
            self.status_label.setText("Lecture du mix en cours…")
        except (AudioEngineError, TrackError) as exc:
            self._show_error(exc)

    def _update_timer(self) -> None:
        self._update_source_label()
        if self._playing and not self.playback_engine.is_playing:
            self.playback_engine.stop_playback()
            self._playing = False
            self.play_button.setText("▶ Écouter le mix")
            self.status_label.setText("Lecture du mix terminée.")

    def export_mix(self) -> None:
        path, selected_filter = QFileDialog.getSaveFileName(
            self,
            "Exporter le mix",
            "mix.wav",
            "WAV (*.wav);;MP3 (*.mp3);;FLAC (*.flac);;OGG (*.ogg)",
        )
        if not path:
            return
        if not any(path.lower().endswith(extension) for extension in (".wav", ".mp3", ".flac", ".ogg")):
            path += next((extension for extension in (".wav", ".mp3", ".flac", ".ogg") if extension in selected_filter), ".wav")
        try:
            from media_io import write_audio

            write_audio(path, self.mixer.mixdown(), 48000)
        except Exception as exc:
            self._show_error(TrackError(f"Impossible d’exporter le mix : {exc}"))
            return
        self.status_label.setText(f"Mix exporté : {path}")

    def _show_error(self, error: Exception) -> None:
        self.status_label.setText(str(error))
        QMessageBox.critical(self, "Erreur audio", str(error))

    def reset(self) -> None:
        if self._playing:
            self.playback_engine.stop_playback()
            self._playing = False
        self.mixer.clear()
        self.play_button.setText("▶ Écouter le mix")
        self._refresh()
        self.status_label.setText("Aucune piste pour le moment.")

    def shutdown(self) -> None:
        self.timer.stop()
        self.playback_engine.close()
