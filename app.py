"""Point d'entrée : python app.py"""
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from ui.main_window import MainWindow
from ui.style import QSS


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)      # thème clair même si Windows est en mode sombre
    app.setStyleSheet(QSS)
    app.setApplicationName("Répartition de blocs")
    win = MainWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
