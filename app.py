"""Point d'entrée : python app.py   (ou RepartitionBlocs.exe)

Option de contrôle du paquet :  RepartitionBlocs.exe --selftest=resultat.txt
(exécute un calcul et les trois exports sans interface ; écrit le résultat dans le fichier indiqué).
"""
import sys


def _selftest(arg: str) -> int:
    from repartition.selftest import run_selftest
    from repartition import __version__
    try:
        msg = f"SELFTEST OK (v{__version__}) : " + ", ".join(run_selftest())
        code = 0
    except Exception as e:                                   # noqa: BLE001
        msg, code = f"SELFTEST ECHEC : {e!r}", 1
    if "=" in arg:                                           # exe sans console : écrire dans un fichier
        with open(arg.split("=", 1)[1], "w", encoding="utf-8") as f:
            f.write(msg + "\n")
    else:
        print(msg)
    return code


def main() -> int:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    from ui.main_window import MainWindow
    from ui.style import QSS

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)      # thème clair même si Windows est en mode sombre
    app.setStyleSheet(QSS)
    app.setApplicationName("Répartition de blocs")
    win = MainWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    flag = next((a for a in sys.argv[1:] if a.startswith("--selftest")), None)
    sys.exit(_selftest(flag) if flag else main())
