"""Point de lancement de TakeOne."""

import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from main_window import MainWindow
from startup import play_startup_animation
from theme import apply_modern_theme


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("TakeOne")
    app.setStyle("Fusion")
    app.setWindowIcon(QIcon(str(Path(__file__).resolve().parent / "assets" / "takeone-logo-rounded.png")))
    apply_modern_theme(app)

    window = MainWindow()

    def show_main_window() -> None:
        window.showMaximized()

    def play_startup() -> None:
        splash = play_startup_animation(window)
        # L’accueil apparaît progressivement pendant le fondu final.
        splash.closed.connect(lambda: QTimer.singleShot(0, show_main_window))

    # Démarre le splash immédiatement pour éviter tout flash de l’accueil.
    QTimer.singleShot(0, play_startup)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
