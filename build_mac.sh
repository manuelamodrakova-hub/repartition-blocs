#!/usr/bin/env bash
# Construit l'application macOS (dist/RepartitionBlocs.app). À exécuter SUR UN MAC.
# Prérequis : Python 3.12, puis :
#   python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
set -euo pipefail
cd "$(dirname "$0")"
[ -x .venv/bin/pyinstaller ] || { echo "Environnement manquant : python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt"; exit 1; }
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q
.venv/bin/pyinstaller RepartitionBlocs.spec --noconfirm --clean
dist/RepartitionBlocs.app/Contents/MacOS/RepartitionBlocs --selftest=dist/selftest.txt && cat dist/selftest.txt
echo
echo "Terminé : dist/RepartitionBlocs.app"
echo "Archive à distribuer :  ditto -c -k --keepParent dist/RepartitionBlocs.app RepartitionBlocs-mac.zip"
