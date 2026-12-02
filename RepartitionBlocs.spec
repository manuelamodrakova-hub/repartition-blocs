# -*- mode: python ; coding: utf-8 -*-
# Construction : .venv\Scripts\pyinstaller RepartitionBlocs.spec --noconfirm
# Résultat      : dist\RepartitionBlocs\RepartitionBlocs.exe (dossier à copier tel quel)
import sys
from PyInstaller.utils.hooks import collect_submodules

hidden = collect_submodules("scipy.optimize") + collect_submodules("scipy.sparse") + [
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
    # solver.py est copié dans l'archive de reproductibilité : il doit exister en tant que fichier
    datas=[("repartition/solver.py", "repartition")],
    hiddenimports=hidden,
    excludes=["tkinter", "PyQt5", "PyQt6", "IPython", "pytest"] + exclude_qt,
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="RepartitionBlocs", console=False,
          disable_windowed_traceback=False)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="RepartitionBlocs")

if sys.platform == "darwin":                       # paquet .app pour macOS
    app = BUNDLE(coll, name="RepartitionBlocs.app", icon=None,
                 bundle_identifier="ch.repartition.blocs",
                 info_plist={"CFBundleName": "Répartition de blocs", "CFBundleShortVersionString": "0.1.0",
                             "NSHighResolutionCapable": True})
