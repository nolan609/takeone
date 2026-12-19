"""Thème dynamique clair / mode nuit de Mon Studio."""

from functools import lru_cache

from PySide6.QtWidgets import QApplication


_COLOR_PAIRS = {
    # Palette assortie au dégradé de l’animation TakeOne.
    "app_bg": ("#F7F5FF", "#111827"),
    "surface": ("#FCFBFF", "#1B1830"),
    "surface_alt": ("#F1EDFF", "#111827"),
    "text": ("#252134", "#FFFFFF"),
    "muted": ("#6B6478", "#C4B5FD"),
    "border": ("#E4DFF2", "#3B3563"),
    "input_border": ("#D8D0EC", "#4C3F78"),
    "button_border": ("#D8D0EC", "#4C3F78"),
    "button_bg": ("#FFFFFF", "#251F45"),
    "button_text": ("#3F3654", "#F2F4F8"),
    "button_hover_bg": ("#F0EBFF", "#332A5C"),
    "button_hover_border": ("#A99BEA", "#A99BEA"),
    "button_hover_text": ("#5B46C7", "#E9E2FF"),
    "button_pressed_bg": ("#E4DDFE", "#3B2F68"),
    "disabled_bg": ("#F1EDF8", "#1B1830"),
    "disabled_text": ("#A39AAA", "#777287"),
    "disabled_border": ("#E4DFF2", "#2A2440"),
    "combo_text": ("#2D2740", "#FFFFFF"),
    "accent": ("#7C5CE7", "#A99BEA"),
    "accent_hover": ("#5848D6", "#8B7CF6"),
    "accent_soft": ("#F0EBFF", "#2A2440"),
    "accent_text": ("#5B46C7", "#D8CCFF"),
    "slider_groove": ("#E5E0F2", "#353052"),
    "slider_secondary": ("#8B7CF6", "#A99BEA"),
    "progress_bg": ("#ECE7F8", "#252043"),
    "list_alt": ("#F8F6FD", "#151221"),
    "list_border": ("#EEE9F7", "#2A2440"),
    "waveform_bg": ("#F5F2FF", "#111827"),
    "tooltip_bg": ("#252A37", "#F2F4F8"),
    "tooltip_text": ("#FFFFFF", "#1E1B4B"),
    "audio_record": ("#EF6A6A", "#F87171"),
    "audio_record_hover": ("#E45757", "#FCA5A5"),
    "midi_record": ("#7C5CE7", "#8B7CF6"),
    "midi_record_hover": ("#5848D6", "#A99BEA"),
}


_STYLESHEET_TEMPLATE = """
QWidget {
    background-color: @app_bg@;
    color: @text@;
    font-family: "Inter", "Cantarell", sans-serif;
    font-size: 14px;
}
QMainWindow, QDialog, QMessageBox {
    background-color: @app_bg@;
}
QLabel {
    background: transparent;
}
QLabel#mutedLabel, QLabel#subtitleLabel {
    color: @muted@;
    background: transparent;
}
QLabel#subtitleLabel {
    font-size: 14px;
}
QLabel#appTitle {
    color: @text@;
    font-size: 30px;
    font-weight: 700;
}
QLabel#pageTitle {
    color: @text@;
    font-size: 23px;
    font-weight: 700;
}
QLabel#timeLabel {
    color: @accent_text@;
    font-family: "JetBrains Mono", "DejaVu Sans Mono", monospace;
    font-size: 24px;
    font-weight: 600;
}
QLabel#fileLabel {
    color: @accent_text@;
    font-weight: 600;
}
QLabel#valueLabel {
    color: @accent_text@;
    font-weight: 700;
}
QLabel#noteLabel {
    background-color: @accent_soft@;
    color: @accent_text@;
    border: 1px solid @border@;
    border-radius: 10px;
    padding: 12px;
    font-weight: 600;
}
QLabel#statusLabel {
    background-color: @surface@;
    color: @muted@;
    border: 1px solid @border@;
    border-radius: 8px;
    padding: 8px 10px;
}
QWidget#transportCard {
    background-color: @surface@;
    border: 1px solid @border@;
    border-radius: 14px;
}
QTabWidget::pane {
    background-color: @surface@;
    border: 1px solid @border@;
    border-radius: 16px;
    top: -1px;
}
QTabBar::tab {
    background: transparent;
    color: @muted@;
    padding: 12px 24px;
    margin: 4px 4px 4px 0;
    border: 1px solid transparent;
    border-radius: 10px;
}
QTabBar::tab:hover {
    color: @accent_text@;
    background-color: @button_hover_bg@;
}
QTabBar::tab:selected {
    color: @accent_text@;
    background-color: @accent_soft@;
    border-color: @button_hover_border@;
}
QGroupBox {
    background-color: @surface@;
    border: 1px solid @border@;
    border-radius: 14px;
    margin-top: 14px;
    padding: 16px;
    font-weight: 600;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 14px;
    padding: 0 6px;
    color: @accent_text@;
    font-weight: 700;
}
QPushButton {
    background-color: @button_bg@;
    color: @button_text@;
    border: 1px solid @button_border@;
    border-radius: 10px;
    padding: 10px 16px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: @button_hover_bg@;
    border-color: @button_hover_border@;
    color: @button_hover_text@;
}
QPushButton:pressed {
    background-color: @button_pressed_bg@;
}
QPushButton:focus {
    border: 1px solid @accent@;
}
QPushButton:disabled {
    background-color: @disabled_bg@;
    color: @disabled_text@;
    border-color: @disabled_border@;
}
QPushButton#playButton {
    background-color: @accent@;
    color: #FFFFFF;
    border: none;
    border-radius: 10px;
    padding: 10px 18px;
    font-weight: 700;
}
QPushButton#playButton:hover {
    background-color: @accent_hover@;
    color: #FFFFFF;
}
QPushButton#playButton:disabled {
    background-color: @disabled_bg@;
    color: @disabled_text@;
}
QPushButton#modeToggle {
    background-color: @accent@;
    color: #FFFFFF;
    border: none;
    border-radius: 10px;
    padding: 8px 14px;
    font-weight: 700;
}
QPushButton#modeToggle:hover {
    background-color: @accent_hover@;
    color: #FFFFFF;
}
QPushButton#windowControlButton, QPushButton#windowCloseButton {
    background: transparent;
    color: @muted@;
    border: none;
    border-radius: 7px;
    padding: 2px;
    font-size: 16px;
    font-weight: 700;
}
QPushButton#windowControlButton:hover, QPushButton#windowCloseButton:hover {
    background-color: @button_hover_bg@;
    color: @accent_text@;
}
QPushButton#windowCloseButton:hover {
    background-color: @audio_record@;
    color: #FFFFFF;
}
QPushButton#audioRecordButton {
    background-color: @audio_record@;
    color: #FFFFFF;
    border: none;
    border-radius: 12px;
    padding: 12px 18px;
    font-size: 15px;
    font-weight: bold;
}
QPushButton#audioRecordButton:hover {
    background-color: @audio_record_hover@;
}
QPushButton#audioRecordButton:disabled {
    background-color: @disabled_bg@;
    color: @disabled_text@;
}
QPushButton#midiRecordButton {
    background-color: @midi_record@;
    color: #FFFFFF;
    border: none;
    border-radius: 12px;
    padding: 12px 18px;
    font-size: 15px;
    font-weight: bold;
}
QPushButton#midiRecordButton:hover {
    background-color: @midi_record_hover@;
}
QPushButton#midiRecordButton:disabled {
    background-color: @disabled_bg@;
    color: @disabled_text@;
}
QComboBox, QLineEdit {
    background-color: @surface@;
    color: @combo_text@;
    border: 1px solid @input_border@;
    border-radius: 10px;
    padding: 9px 12px;
    selection-background-color: @accent@;
}
QComboBox:hover, QLineEdit:hover {
    border-color: @button_hover_border@;
}
QComboBox:focus, QLineEdit:focus {
    border-color: @accent@;
}
QComboBox::drop-down {
    border: none;
    width: 30px;
}
QComboBox QAbstractItemView {
    background-color: @surface@;
    color: @combo_text@;
    border: 1px solid @border@;
    selection-background-color: @accent_soft@;
    selection-color: @accent_text@;
}
QSlider::groove:horizontal {
    height: 6px;
    background: @slider_groove@;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: @accent@;
    border: 2px solid @surface@;
    width: 20px;
    margin: -7px 0;
    border-radius: 10px;
}
QSlider::handle:horizontal:hover {
    background: @accent_hover@;
}
QSlider::sub-page:horizontal {
    background: @slider_secondary@;
    border-radius: 3px;
}
QProgressBar {
    background-color: @progress_bg@;
    border: 1px solid @border@;
    border-radius: 8px;
    min-height: 8px;
    text-align: center;
    color: @accent_text@;
}
QProgressBar::chunk {
    background: @accent@;
    border-radius: 7px;
}
QListWidget {
    background-color: @surface@;
    alternate-background-color: @list_alt@;
    border: 1px solid @border@;
    border-radius: 12px;
    outline: none;
}
QListWidget::item {
    padding: 14px;
    border-bottom: 1px solid @list_border@;
}
QListWidget::item:hover {
    background: @button_hover_bg@;
}
QListWidget::item:selected {
    background: @accent_soft@;
    color: @accent_text@;
    border-bottom-color: @button_hover_border@;
}
QWidget#waveform {
    background-color: @waveform_bg@;
    border: 1px solid @input_border@;
    border-radius: 14px;
}
QWidget#midiRoll {
    border: 1px solid @input_border@;
    border-radius: 14px;
}
QTableWidget, QTableView {
    background-color: @surface@;
    color: @text@;
    border: 1px solid @border@;
    border-radius: 10px;
    gridline-color: @border@;
    selection-background-color: @accent_soft@;
    selection-color: @accent_text@;
}
QHeaderView::section {
    background-color: @surface_alt@;
    color: @text@;
    padding: 8px;
    border: 1px solid @border@;
    font-weight: 600;
}
QCheckBox {
    background: transparent;
    color: @text@;
    spacing: 8px;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    background-color: @surface@;
    border: 1px solid @input_border@;
    border-radius: 4px;
}
QCheckBox::indicator:hover {
    border-color: @accent@;
}
QCheckBox::indicator:checked {
    background-color: @accent@;
    border-color: @accent@;
}
QScrollBar:vertical, QScrollBar:horizontal {
    background: @app_bg@;
    border: none;
}
QScrollBar::handle {
    background: @border@;
    border-radius: 5px;
    min-height: 24px;
    min-width: 24px;
}
QScrollBar::handle:hover {
    background: @accent@;
}
QToolTip {
    background-color: @tooltip_bg@;
    color: @tooltip_text@;
    border: 1px solid @border@;
    border-radius: 6px;
    padding: 7px;
}
"""


def _mix_colors(light: str, dark: str, brightness: int) -> str:
    light_rgb = tuple(int(light[index : index + 2], 16) for index in (1, 3, 5))
    dark_rgb = tuple(int(dark[index : index + 2], 16) for index in (1, 3, 5))
    factor = brightness / 100
    channels = tuple(
        round(light_channel * factor + dark_channel * (1 - factor))
        for light_channel, dark_channel in zip(light_rgb, dark_rgb)
    )
    return "#" + "".join(f"{channel:02X}" for channel in channels)


@lru_cache(maxsize=101)
def modern_stylesheet(brightness: int = 100) -> str:
    """ Génère le stylesheet en interpolant les couleurs de 0 (nuit) à 100 (clair). """
    brightness = max(0, min(100, int(round(brightness))))
    stylesheet = _STYLESHEET_TEMPLATE
    for name, (light, dark) in _COLOR_PAIRS.items():
        stylesheet = stylesheet.replace(f"@{name}@", _mix_colors(light, dark, brightness))
    return stylesheet


MODERN_STYLESHEET = modern_stylesheet()


def apply_modern_theme(app: QApplication) -> None:
    app.setStyleSheet(MODERN_STYLESHEET)
    app.setProperty("monStudioBrightness", 100)


def apply_brightness(value: int) -> None:
    app = QApplication.instance()
    if app is None:
        return
    value = max(0, min(100, int(round(value))))
    if app.property("monStudioBrightness") == value:
        return
    app.setStyleSheet(modern_stylesheet(value))
    app.setProperty("monStudioBrightness", value)
