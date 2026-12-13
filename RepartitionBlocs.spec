# -*- mode: python ; coding: utf-8 -*-
# Construction : uv run pyinstaller RepartitionBlocs.spec --noconfirm --clean  (faite par GitHub Actions)
# Résultat      : dist\RepartitionBlocs\RepartitionBlocs.exe (dossier à copier tel quel)
import sys
from PyInstaller.utils.hooks import collect_submodules

hidden = collect_submodules("highspy") + [
    "matplotlib.backends.backend_pdf", "openpyxl.cell._writer",
]
# Modules Qt inutiles : allègent nettement le paquet
exclude_qt = ["PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick",
              "PySide6.QtQuick", "PySide6.QtQml", "PySide6.Qt3DCore", "PySide6.QtMultimedia",
              "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtPdf", "PySide6.QtSql",
              "PySide6.QtBluetooth", "PySide6.QtSensors", "PySide6.QtSerialPort", "PySide6.QtNetwork",
              "PySide6.QtOpenGL", "PySide6.QtPositioning", "PySide6.QtRemoteObjects", "PySide6.QtTest"]

a = Analysis(
    ["app.py"],
    pathex=["."],
    binaries=[],
    # solver.py est copié dans l'archive de reproductibilité : il doit exister en tant que fichier ;
    # le guide d'utilisation est affiché depuis l'écran d'accueil
    datas=[("repartition/solver.py", "repartition"), ("docs/GUIDE_UTILISATEUR.md", "docs")],
    hiddenimports=hidden,
    excludes=["tkinter", "PyQt5", "PyQt6", "IPython", "pytest", "scipy"] + exclude_qt,
    noarchive=False,
)
# Fichiers Qt embarqués par défaut mais jamais chargés par l'application (Windows) :
# rendu OpenGL logiciel, modules QML/Quick/PDF/clavier virtuel et leurs greffons, traductions non françaises.
UNUSED_QT = ("opengl32sw.dll", "Qt6Pdf", "Qt6Qml", "Qt6Quick", "Qt6VirtualKeyboard", "qpdf.dll",
             "qtvirtualkeyboardplugin")


def _unused(entry):
    name = entry[0].replace("\\", "/")
    base = name.rsplit("/", 1)[-1]
    if base.startswith(UNUSED_QT):
        return True
    return "PySide6/translations/" in name and not base.endswith("_fr.qm")


if sys.platform == "win32":
    a.binaries = [b for b in a.binaries if not _unused(b)]
    a.datas = [d for d in a.datas if not _unused(d)]

pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="RepartitionBlocs", console=False,
          disable_windowed_traceback=False)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="RepartitionBlocs")

if sys.platform == "darwin":                       # paquet .app pour macOS
    app = BUNDLE(coll, name="RepartitionBlocs.app", icon=None,
                 bundle_identifier="ch.repartition.blocs",
                 info_plist={"CFBundleName": "Répartition de blocs", "CFBundleShortVersionString": "0.3.0",
                             "NSHighResolutionCapable": True})
