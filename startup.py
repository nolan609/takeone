"""Animation visuelle de mise en route de TakeOne."""

from __future__ import annotations

import math
from pathlib import Path

from PySide6.QtCore import (
    QEasingCurve,
    QParallelAnimationGroup,
    QPropertyAnimation,
    QRect,
    QRectF,
    Qt,
    Property,
    Signal,
)
from PySide6.QtGui import (
    QBrush,
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QWidget


class StartupSplash(QWidget):
    """Animation de démarrage avec logo, vagues audio et particules."""

    closed = Signal()

    def __init__(self, icon_path: str) -> None:
        super().__init__(
            None,
            Qt.WindowType.SplashScreen
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint,
        )
        source = QPixmap(icon_path)
        self._icon = self._rounded_pixmap(source, 512) if not source.isNull() else QPixmap()
        self._icon_scale = 0.75
        self._glow = 0.0
        self._content_opacity = 0.0
        self._splash_opacity = 1.0
        self._wave_phase = 0.0
        self._particle_progress = 0.0
        self._logo_rotation = 0.0
        self._fade_animation: QPropertyAnimation | None = None
        self._animation_group: QParallelAnimationGroup | None = None

    @staticmethod
    def _rounded_pixmap(source: QPixmap, size: int) -> QPixmap:
        scaled = source.scaled(
            size,
            size,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        rounded = QPixmap(size, size)
        rounded.fill(Qt.GlobalColor.transparent)
        painter = QPainter(rounded)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, size, size), size * 0.18, size * 0.18)
        painter.setClipPath(path)
        painter.drawPixmap(0, 0, scaled)
        painter.end()
        return rounded

    def _get_icon_scale(self) -> float:
        return self._icon_scale

    def _set_icon_scale(self, value: float) -> None:
        self._icon_scale = value
        self.update()

    def _get_glow(self) -> float:
        return self._glow

    def _set_glow(self, value: float) -> None:
        self._glow = value
        self.update()

    def _get_content_opacity(self) -> float:
        return self._content_opacity

    def _set_content_opacity(self, value: float) -> None:
        self._content_opacity = value
        self.update()

    def _get_splash_opacity(self) -> float:
        return self._splash_opacity

    def _set_splash_opacity(self, value: float) -> None:
        self._splash_opacity = value
        self.update()

    def _get_wave_phase(self) -> float:
        return self._wave_phase

    def _set_wave_phase(self, value: float) -> None:
        self._wave_phase = value
        self.update()

    def _get_particle_progress(self) -> float:
        return self._particle_progress

    def _set_particle_progress(self, value: float) -> None:
        self._particle_progress = value
        self.update()

    def _get_logo_rotation(self) -> float:
        return self._logo_rotation

    def _set_logo_rotation(self, value: float) -> None:
        self._logo_rotation = value
        self.update()

    iconScale = Property(float, _get_icon_scale, _set_icon_scale)
    glow = Property(float, _get_glow, _set_glow)
    contentOpacity = Property(float, _get_content_opacity, _set_content_opacity)
    splashOpacity = Property(float, _get_splash_opacity, _set_splash_opacity)
    wavePhase = Property(float, _get_wave_phase, _set_wave_phase)
    particleProgress = Property(float, _get_particle_progress, _set_particle_progress)
    logoRotation = Property(float, _get_logo_rotation, _set_logo_rotation)

    def _draw_waveform(self, painter: QPainter, center) -> None:
        """Dessine des barres audio qui oscillent avec wavePhase."""
        width = min(760, max(320, self.width() - 120))
        start_x = center.x() - width // 2
        base_y = center.y() + 125
        phase = self._wave_phase * math.pi * 2
        for index in range(48):
            x = start_x + int(index * width / 48)
            wave = math.sin(index * 0.42 + phase) * 0.65 + math.sin(index * 0.17 - phase) * 0.35
            height = int(12 + abs(wave) * 72 * self._content_opacity)
            color = QColor("#A99BEA") if index % 2 == 0 else QColor("#67E8F9")
            color.setAlpha(150)
            painter.setPen(QPen(color, 3))
            painter.drawLine(x, base_y - height // 2, x, base_y + height // 2)

    def _draw_particles(self, painter: QPainter, center) -> None:
        """Fait orbiter de petites particules autour du logo."""
        painter.setPen(Qt.PenStyle.NoPen)
        for index in range(18):
            angle = self._particle_progress * math.pi * 2 + index * math.pi * 2 / 18
            radius = 175 + 35 * math.sin(index * 1.7 + self._particle_progress * math.pi * 2)
            x = center.x() + int(math.cos(angle) * radius)
            y = center.y() + int(math.sin(angle) * radius * 0.65)
            color = QColor("#FFFFFF") if index % 3 == 0 else QColor("#A99BEA")
            color.setAlpha(180)
            painter.setBrush(color)
            size = 5 + index % 4
            painter.drawEllipse(x - size // 2, y - size // 2, size, size)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(self._splash_opacity)

        gradient = QLinearGradient(0, 0, self.width(), self.height())
        gradient.setColorAt(0, QColor("#111827"))
        gradient.setColorAt(0.55, QColor("#1E1B4B"))
        gradient.setColorAt(1, QColor("#312E81"))
        painter.fillRect(self.rect(), QBrush(gradient))
        painter.setOpacity(self._splash_opacity * self._content_opacity)

        center = self.rect().center()
        self._draw_particles(painter, center)
        self._draw_waveform(painter, center)

        radius = int(85 + 105 * self._glow)
        alpha = max(0, int(130 * (1.0 - self._glow)))
        painter.setPen(QPen(QColor(169, 155, 234, alpha), 3))
        painter.drawEllipse(center, radius, radius)

        size = max(1, int(144 * self._icon_scale))
        painter.save()
        painter.translate(center)
        painter.rotate(self._logo_rotation)
        if not self._icon.isNull():
            pixmap = self._icon.scaled(
                size,
                size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            painter.drawPixmap(-pixmap.width() // 2, -pixmap.height() // 2, pixmap)
        else:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#6C5CE7"))
            painter.drawRoundedRect(-size // 2, -size // 2, size, size, 24, 24)
        painter.restore()

        painter.setPen(QColor("#FFFFFF"))
        font = painter.font()
        font.setPointSize(22)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(
            QRect(center.x() - 220, center.y() + 175, 440, 42),
            Qt.AlignmentFlag.AlignCenter,
            "TakeOne",
        )
        painter.setPen(QColor("#C4B5FD"))
        font.setPointSize(10)
        font.setBold(False)
        painter.setFont(font)
        painter.drawText(
            QRect(center.x() - 220, center.y() + 215, 440, 28),
            Qt.AlignmentFlag.AlignCenter,
            "ENREGISTRE  •  CRÉE  •  GARDE",
        )

    def closeEvent(self, event) -> None:
        self.closed.emit()
        super().closeEvent(event)

    def fade_out(self, duration: int = 400, window: QWidget | None = None) -> None:
        """Révèle l’accueil progressivement en faisant fondre le splash."""
        if window is not None:
            window.showMaximized()

        animation = QPropertyAnimation(self, b"splashOpacity", self)
        animation.setDuration(duration)
        animation.setStartValue(1.0)
        animation.setEndValue(0.0)
        animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        animation.finished.connect(self.close)
        self._fade_animation = animation
        animation.start()


def play_startup_animation(window: QWidget) -> StartupSplash:
    """Affiche l’animation pendant environ deux secondes."""
    previous = getattr(window, "_startup_splash", None)
    if previous is not None:
        previous.close()

    icon_path = Path(__file__).resolve().parent / "assets" / "takeone-logo.png"
    splash = StartupSplash(str(icon_path))
    screen = window.screen()
    if screen is not None:
        splash.setGeometry(screen.geometry())
    else:
        splash.resize(1280, 800)
    window._startup_splash = splash
    window.destroyed.connect(splash.close)
    # Remplir l’écran visuellement sans passer la fenêtre en mode plein écran.
    splash.show()

    group = QParallelAnimationGroup(splash)
    splash._animation_group = group
    animations = (
        (b"iconScale", 0.75, 1.0, QEasingCurve.Type.OutCubic),
        (b"glow", 0.0, 1.0, QEasingCurve.Type.OutCubic),
        (b"contentOpacity", 0.0, 1.0, QEasingCurve.Type.OutCubic),
        (b"wavePhase", 0.0, 2.0, QEasingCurve.Type.Linear),
        (b"particleProgress", 0.0, 1.0, QEasingCurve.Type.Linear),
        (b"logoRotation", 0.0, 360.0, QEasingCurve.Type.OutCubic),
    )
    for property_name, start, end, easing in animations:
        animation = QPropertyAnimation(splash, property_name, group)
        animation.setDuration(1600)
        animation.setStartValue(start)
        animation.setEndValue(end)
        animation.setEasingCurve(easing)
        group.addAnimation(animation)

    group.finished.connect(lambda: splash.fade_out(1000, window))
    group.start()
    return splash
