"""Onglet d’édition des prises audio WAV."""

from pathlib import Path

import numpy as np
from PySide6.QtCore import QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from audio_effects import compressor, default_eq_cutoffs, noise_gate, reverb, simple_eq
from audio_engine import AudioEngine, AudioEngineError
from library import AudioLibrary, LibraryError


def format_time(seconds: float) -> str:
    minutes = int(seconds // 60)
    remaining = seconds - minutes * 60
    return f"{minutes:02d}:{remaining:04.1f}"


class WaveformWidget(QWidget):
    selectionChanged = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("waveform")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setMinimumHeight(180)
        self._samples = np.empty(0, dtype=np.float32)
        self._sample_rate = 48000
        self._selection_start: float | None = None
        self._selection_end: float | None = None
        self._dragging = False

    @property
    def sample_rate(self) -> int:
        return self._sample_rate

    def set_audio(self, samples: np.ndarray, sample_rate: int) -> None:
        self._samples = np.asarray(samples, dtype=np.float32)
        self._sample_rate = sample_rate
        self.clear_selection()
        self.update()

    def clear_selection(self) -> None:
        self._selection_start = None
        self._selection_end = None
        self._dragging = False
        self.update()
        self.selectionChanged.emit()

    def selection_bounds(self) -> tuple[int, int] | None:
        if self._samples.size == 0 or self._selection_start is None or self._selection_end is None:
            return None
        start_fraction = min(self._selection_start, self._selection_end)
        end_fraction = max(self._selection_start, self._selection_end)
        start = max(0, min(int(round(start_fraction * self._samples.size)), self._samples.size - 1))
        end = max(start + 1, min(int(round(end_fraction * self._samples.size)), self._samples.size))
        if end <= start:
            return None
        return start, end

    def _fraction_from_x(self, x: int) -> float:
        return min(1.0, max(0.0, x / max(1, self.width() - 1)))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._selection_start = self._fraction_from_x(event.position().x())
            self._selection_end = self._selection_start
            self.update()

    def mouseMoveEvent(self, event) -> None:
        if self._dragging:
            self._selection_end = self._fraction_from_x(event.position().x())
            self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton or not self._dragging:
            return
        self._dragging = False
        self._selection_end = self._fraction_from_x(event.position().x())
        if abs(self._selection_end - self._selection_start) < 0.005:
            self.clear_selection()
        else:
            self.selectionChanged.emit()
            self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width = self.width()
        height = self.height()
        if width <= 0 or height <= 0:
            return
        center = height / 2
        painter.setPen(QPen(QColor(128, 128, 128, 70), 1))
        painter.drawLine(0, int(center), width, int(center))

        if self._samples.size == 0:
            painter.setPen(QColor("#6B7280"))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Ouvre un fichier WAV pour commencer")
            return

        amplitude = height * 0.42
        painter.setPen(QPen(QColor("#6C5CE7"), 1))
        sample_count = self._samples.size
        for x in range(width):
            start = int(x * sample_count / width)
            end = min(sample_count, max(start + 1, int((x + 1) * sample_count / width)))
            chunk = self._samples[start:end]
            if chunk.size == 0:
                continue
            low = float(chunk.min())
            high = float(chunk.max())
            painter.drawLine(x, int(center - high * amplitude), x, int(center - low * amplitude))

        if self._selection_start is not None and self._selection_end is not None:
            start_fraction = min(self._selection_start, self._selection_end)
            end_fraction = max(self._selection_start, self._selection_end)
            x1 = int(start_fraction * width)
            x2 = int(end_fraction * width)
            painter.fillRect(QRect(x1, 0, max(1, x2 - x1), height), QColor(108, 92, 231, 45))
            painter.setPen(QPen(QColor("#6C5CE7"), 2))
            painter.drawLine(x1, 0, x1, height)
            painter.drawLine(x2, 0, x2, height)


class EditorTab(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.engine = AudioEngine()
        self.library = AudioLibrary()
        self.current_path: Path | None = None
        self._undo_history: list[tuple[np.ndarray, int, Path | None]] = []
        self._redo_history: list[tuple[np.ndarray, int, Path | None]] = []
        self._build_ui()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._update_timer)
        self.timer.start(50)
        self.refresh_library()
        self._update_info()
        self._update_selection_label()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)

        title = QLabel("Éditeur audio")
        title.setObjectName("pageTitle")
        subtitle = QLabel("Charge une prise WAV, modifie-la, puis enregistre une nouvelle copie.")
        subtitle.setObjectName("subtitleLabel")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        file_row = QHBoxLayout()
        self.library_combo = QComboBox()
        self.library_combo.setMinimumWidth(260)
        self.load_library_button = self._button("Charger la prise", self.load_library_selected)
        self.refresh_library_button = self._button("Actualiser", self.refresh_library)
        self.open_button = self._button("Ouvrir un WAV…", self.open_wav)
        file_row.addWidget(self.library_combo, 1)
        file_row.addWidget(self.load_library_button)
        file_row.addWidget(self.refresh_library_button)
        file_row.addWidget(self.open_button)
        layout.addLayout(file_row)

        self.file_label = QLabel("Aucune prise chargée")
        self.file_label.setObjectName("fileLabel")
        layout.addWidget(self.file_label)

        self.waveform = WaveformWidget()
        self.waveform.selectionChanged.connect(self._update_selection_label)
        layout.addWidget(self.waveform, 1)

        self.selection_label = QLabel("Clique-glisse sur la forme d’onde pour sélectionner une partie.")
        self.selection_label.setObjectName("mutedLabel")
        self.selection_label.setWordWrap(True)
        layout.addWidget(self.selection_label)

        selection_row = QHBoxLayout()
        selection_row.addWidget(self._button("Couper la sélection", self.cut_selection))
        selection_row.addWidget(self._button("Garder uniquement la sélection", self.keep_selection))
        selection_row.addWidget(self._button("Effacer la sélection", self.waveform.clear_selection))
        selection_row.addWidget(self._button("Vider l’éditeur", lambda: self.clear_audio()))
        selection_row.addWidget(self._button("Annuler", self.undo))
        selection_row.addWidget(self._button("Rétablir", self.redo))
        selection_row.addStretch(1)
        layout.addLayout(selection_row)

        effects_row = QHBoxLayout()
        effects_row.addWidget(self._button("Fondu entrée", lambda: self.apply_fade(True)))
        effects_row.addWidget(self._button("Fondu sortie", lambda: self.apply_fade(False)))
        effects_row.addWidget(self._button("Inverser", self.reverse_audio))
        effects_row.addWidget(self._button("Normaliser", self.normalize_audio))
        effects_row.addWidget(self._button("Égaliseur", self.apply_eq))
        effects_row.addWidget(self._button("Compression", self.apply_compressor))
        effects_row.addWidget(self._button("Réverbération", self.apply_reverb))
        effects_row.addWidget(self._button("Noise gate", self.apply_noise_gate))
        effects_row.addStretch(1)
        layout.addLayout(effects_row)

        volume_row = QHBoxLayout()
        volume_row.addWidget(QLabel("Volume"))
        self.volume_slider = QSlider(Qt.Orientation.Horizontal)
        self.volume_slider.setRange(0, 200)
        self.volume_slider.setValue(100)
        self.volume_slider.valueChanged.connect(self._update_volume_label)
        self.volume_label = QLabel("100 %")
        self.volume_label.setObjectName("valueLabel")
        self.volume_label.setMinimumWidth(48)
        volume_row.addWidget(self.volume_slider, 1)
        volume_row.addWidget(self.volume_label)
        volume_row.addWidget(self._button("Appliquer", self.apply_volume))
        layout.addLayout(volume_row)

        playback_row = QHBoxLayout()
        self.play_button = self._button("▶ Écouter", self.toggle_playback)
        self.play_button.setObjectName("playButton")
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 1000)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.time_label = QLabel("00:00.0")
        self.time_label.setObjectName("timeLabel")
        playback_row.addWidget(self.play_button)
        playback_row.addWidget(self.progress_bar, 1)
        playback_row.addWidget(self.time_label)
        layout.addLayout(playback_row)

        bottom_row = QHBoxLayout()
        self.save_copy_button = self._button("Enregistrer une copie WAV…", self.save_copy)
        self.status_label = QLabel("Sélectionne une prise pour commencer.")
        self.status_label.setObjectName("statusLabel")
        self.status_label.setWordWrap(True)
        bottom_row.addWidget(self.save_copy_button)
        bottom_row.addWidget(self.status_label, 1)
        layout.addLayout(bottom_row)

    def _button(self, text: str, slot) -> QPushButton:
        button = QPushButton(text)
        button.clicked.connect(slot)
        return button

    def refresh_library(self) -> None:
        entries = self.library.entries()
        self.library_combo.clear()
        for entry in entries:
            location = f" • {entry.folder}/" if entry.folder else ""
            self.library_combo.addItem(
                f"{entry.name}{location} • {format_time(entry.duration)}",
                str(entry.path),
            )
        if self.library_combo.count() == 0:
            self.library_combo.addItem("Aucune prise dans Mes audios", None)

        if (
            self.current_path is not None
            and not self.current_path.exists()
            and self.current_path.resolve().is_relative_to(self.library.directory.resolve())
        ):
            self.clear_audio(record_history=False)

    def clear_audio(self, record_history: bool = True) -> None:
        """Vide la prise en mémoire et la forme d’onde de l’éditeur."""
        if record_history:
            self._push_undo()
        self.engine.clear_audio()
        self.current_path = None
        if not record_history:
            self._undo_history.clear()
            self._redo_history.clear()
        self.waveform.set_audio(self.engine.audio_samples, self.engine.sample_rate)
        self._update_info()
        self._reset_playback_display()
        self._update_selection_label()
        self.status_label.setText("Aucune prise chargée.")

    def load_library_selected(self) -> None:
        path = self.library_combo.currentData()
        if not path:
            self._show_error(LibraryError("Choisis d’abord une prise dans Mes audios."))
            return
        self.load_wav(Path(path))

    def open_wav(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Ouvrir un enregistrement audio",
            "",
            "Fichiers audio (*.wav *.mp3 *.flac *.ogg);;Tous les fichiers (*)",
        )
        if path:
            self.load_audio(Path(path))

    def load_wav(self, path: Path) -> None:
        self._load_file(path, self.engine.load_wav)

    def load_audio(self, path: Path) -> None:
        self._load_file(path, self.engine.load_audio)

    def _load_file(self, path: Path, loader) -> None:
        try:
            loader(path)
        except AudioEngineError as exc:
            self._show_error(exc)
            return
        self.current_path = path
        self._undo_history.clear()
        self._redo_history.clear()
        self.waveform.set_audio(self.engine.audio_samples, self.engine.sample_rate)
        self._update_info()
        self._reset_playback_display()
        self.status_label.setText(f"Prise chargée : {path.name}")

    def _update_info(self) -> None:
        if not self.engine.has_recording:
            self.file_label.setText("Aucune prise chargée")
            return
        name = self.current_path.name if self.current_path else "Prise en mémoire"
        self.file_label.setText(
            f"{name} • {format_time(self.engine.duration)} • {self.engine.sample_rate} Hz"
        )

    def _update_selection_label(self) -> None:
        bounds = self.waveform.selection_bounds()
        if bounds is None:
            self.selection_label.setText("Clique-glisse sur la forme d’onde pour sélectionner une partie.")
            return
        start, end = bounds
        rate = self.waveform.sample_rate
        self.selection_label.setText(
            f"Sélection : {start / rate:.2f} s → {end / rate:.2f} s "
            f"({(end - start) / rate:.2f} s)"
        )

    def _snapshot(self) -> tuple[np.ndarray, int, Path | None]:
        return self.engine.audio_samples, self.engine.sample_rate, self.current_path

    def _push_undo(self) -> None:
        if self.engine.has_recording:
            self._undo_history.append(self._snapshot())
            self._redo_history.clear()

    def _restore_snapshot(self, snapshot: tuple[np.ndarray, int, Path | None]) -> None:
        samples, sample_rate, path = snapshot
        self.engine.set_audio_samples(samples, sample_rate)
        self.current_path = path
        self.waveform.set_audio(self.engine.audio_samples, self.engine.sample_rate)
        self._update_info()
        self._reset_playback_display()

    def undo(self) -> None:
        if not self._undo_history:
            self.status_label.setText("Rien à annuler.")
            return
        self._redo_history.append(self._snapshot())
        self._restore_snapshot(self._undo_history.pop())
        self.status_label.setText("Modification annulée.")

    def redo(self) -> None:
        if not self._redo_history:
            self.status_label.setText("Rien à rétablir.")
            return
        self._undo_history.append(self._snapshot())
        self._restore_snapshot(self._redo_history.pop())
        self.status_label.setText("Modification rétablie.")

    def _set_samples(self, samples: np.ndarray, record_history: bool = True) -> None:
        if record_history:
            self._push_undo()
        self.engine.set_audio_samples(samples, self.engine.sample_rate)
        self.waveform.set_audio(self.engine.audio_samples, self.engine.sample_rate)
        self._update_info()
        self._reset_playback_display()

    def _reset_playback_display(self) -> None:
        self.progress_bar.setValue(0)
        self.time_label.setText("00:00.0")
        self.play_button.setText("▶ Écouter")

    def toggle_playback(self) -> None:
        try:
            if self.engine.is_playing:
                self.engine.stop_playback()
                self._reset_playback_display()
                self.status_label.setText("Lecture arrêtée.")
            else:
                if not self.engine.has_recording:
                    raise AudioEngineError("Charge d’abord un enregistrement WAV.")
                self.engine.start_playback()
                self.play_button.setText("■ Arrêter")
                self.status_label.setText("Lecture en cours…")
        except AudioEngineError as exc:
            self._show_error(exc)

    def _update_timer(self) -> None:
        if not self.engine.is_playing:
            if self.play_button.text() != "▶ Écouter":
                self.engine.stop_playback()
                self._reset_playback_display()
                self.status_label.setText("Lecture terminée.")
            return
        duration = self.engine.duration
        progress = int(1000 * self.engine.playback_elapsed / duration) if duration > 0 else 0
        self.progress_bar.setValue(progress)
        self.time_label.setText(format_time(self.engine.playback_elapsed))

    def _modify_selection(self, modifier, message: str) -> None:
        if not self.engine.has_recording:
            self._show_error(AudioEngineError("Charge d’abord un enregistrement WAV."))
            return
        samples = self.engine.audio_samples
        bounds = self.waveform.selection_bounds()
        try:
            if bounds is None:
                modified = modifier(samples.copy())
            else:
                start, end = bounds
                modified = samples.copy()
                modified[start:end] = modifier(samples[start:end].copy())
        except (ValueError, OSError) as exc:
            self._show_error(AudioEngineError(str(exc)))
            return
        self._set_samples(modified)
        self.status_label.setText(message)

    def cut_selection(self) -> None:
        bounds = self.waveform.selection_bounds()
        if bounds is None:
            self._show_error(AudioEngineError("Sélectionne d’abord une partie de la forme d’onde."))
            return
        start, end = bounds
        samples = self.engine.audio_samples
        self._set_samples(np.concatenate((samples[:start], samples[end:])))
        self.status_label.setText("La sélection a été coupée.")

    def keep_selection(self) -> None:
        bounds = self.waveform.selection_bounds()
        if bounds is None:
            self._show_error(AudioEngineError("Sélectionne d’abord une partie de la forme d’onde."))
            return
        start, end = bounds
        self._set_samples(self.engine.audio_samples[start:end].copy())
        self.status_label.setText("Seule la sélection a été conservée.")

    def apply_fade(self, fade_in: bool) -> None:
        rate = self.engine.sample_rate

        def fade(samples: np.ndarray) -> np.ndarray:
            result = samples.copy()
            if result.size == 0:
                return result
            length = min(rate, result.size)
            ramp = np.linspace(0.0, 1.0, length, dtype=np.float32)
            if fade_in:
                result[:length] *= ramp
            else:
                result[-length:] *= ramp[::-1]
            return result

        self._modify_selection(fade, "Fondu appliqué à la sélection ou à toute la prise.")

    def reverse_audio(self) -> None:
        self._modify_selection(lambda samples: samples[::-1].copy(), "Audio inversé.")

    def normalize_audio(self) -> None:
        def normalize(samples: np.ndarray) -> np.ndarray:
            peak = float(np.max(np.abs(samples))) if samples.size else 0.0
            if peak <= 0:
                return samples
            return samples * (0.95 / peak)

        self._modify_selection(normalize, "Audio normalisé à 95 %.")

    def apply_eq(self) -> None:
        low_cutoff, high_cutoff = default_eq_cutoffs(self.engine.sample_rate)
        self._modify_selection(
            lambda samples: simple_eq(
                samples,
                self.engine.sample_rate,
                low_gain_db=2.0,
                high_gain_db=2.0,
                low_cutoff=low_cutoff,
                high_cutoff=high_cutoff,
            ),
            "Égaliseur appliqué (graves et aigus +2 dB).",
        )

    def apply_compressor(self) -> None:
        self._modify_selection(
            lambda samples: compressor(samples, self.engine.sample_rate),
            "Compression appliquée.",
        )

    def apply_reverb(self) -> None:
        self._modify_selection(
            lambda samples: reverb(samples, self.engine.sample_rate, mix=0.25),
            "Réverbération appliquée.",
        )

    def apply_noise_gate(self) -> None:
        self._modify_selection(
            lambda samples: noise_gate(samples, self.engine.sample_rate),
            "Noise gate appliqué.",
        )

    def _update_volume_label(self, value: int) -> None:
        self.volume_label.setText(f"{value} %")

    def apply_volume(self) -> None:
        gain = self.volume_slider.value() / 100

        def adjust(samples: np.ndarray) -> np.ndarray:
            return np.clip(samples * gain, -1.0, 1.0).astype(np.float32)

        self._modify_selection(adjust, f"Volume appliqué : {self.volume_slider.value()} %.")

    def save_copy(self) -> None:
        if not self.engine.has_recording:
            self._show_error(AudioEngineError("Charge ou modifie d’abord un enregistrement."))
            return
        path, selected_filter = QFileDialog.getSaveFileName(
            self,
            "Enregistrer une copie audio",
            "copie.wav",
            "WAV (*.wav);;MP3 (*.mp3);;FLAC (*.flac);;OGG (*.ogg)",
        )
        if not path:
            return
        extensions = (".wav", ".mp3", ".flac", ".ogg")
        if not any(path.lower().endswith(extension) for extension in extensions):
            extension = next(
                (item for item in extensions if item in selected_filter),
                ".wav",
            )
            path += extension
        if self.current_path and Path(path).resolve() == self.current_path.resolve():
            self._show_error(AudioEngineError("Choisis un autre nom pour ne pas écraser l’original."))
            return
        try:
            self.engine.export_audio(path)
        except (AudioEngineError, OSError, ValueError) as exc:
            self._show_error(exc)
        else:
            self.status_label.setText(f"Copie enregistrée : {path}")
            if Path(path).resolve().is_relative_to(self.library.directory.resolve()):
                self.refresh_library()

    def can_close(self) -> bool:
        return True

    def shutdown(self) -> None:
        self.timer.stop()
        self.engine.close()

    def _show_error(self, error: Exception) -> None:
        self.status_label.setText(str(error))
        QMessageBox.critical(self, "Erreur audio", str(error))
