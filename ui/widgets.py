"""Composants réutilisables : barre d'étapes, page de base, bandeau, zone de dépôt."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget, QScrollArea)

STEPS = ["Configuration", "Choix", "Données étudiantes", "Priorités", "Répartition"]


class StepBar(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("stepbar")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 0, 16, 0)
        self.labels = []
        for i, name in enumerate(STEPS):
            lab = QLabel(f"{i + 1}  {name}")
            self.labels.append(lab)
            lay.addWidget(lab)
        lay.addStretch()
        self.set_current(0)

    def set_current(self, idx: int) -> None:
        for i, lab in enumerate(self.labels):
            name = STEPS[i]
            if i < idx:
                lab.setObjectName("stepDone")
                lab.setText(f"✓  {name}")
            elif i == idx:
                lab.setObjectName("stepActive")
                lab.setText(f"{i + 1}  {name}")
            else:
                lab.setObjectName("step")
                lab.setText(f"{i + 1}  {name}")
            lab.style().unpolish(lab)
            lab.style().polish(lab)


class Banner(QLabel):
    """Bandeau d'information (kind : ok | warn | bad | info)."""

    def __init__(self, text: str = "", kind: str = "info"):
        super().__init__()
        self.setWordWrap(True)
        self.setTextFormat(Qt.RichText)
        self.set(text, kind)

    def set(self, text: str, kind: str = "info") -> None:
        self.setObjectName({"ok": "bannerOk", "warn": "bannerWarn", "bad": "bannerBad"}.get(kind, "bannerInfo"))
        self.style().unpolish(self)
        self.style().polish(self)
        self.setText(text)
        self.setVisible(bool(text))


def card() -> tuple[QFrame, QVBoxLayout]:
    f = QFrame()
    f.setObjectName("card")
    lay = QVBoxLayout(f)
    lay.setContentsMargins(18, 16, 18, 16)
    lay.setSpacing(10)
    return f, lay


class Page(QWidget):
    """Page : titre, corps défilant, pied avec Retour / Continuer."""
    back_requested = Signal()
    next_requested = Signal()

    def __init__(self, title: str, subtitle: str = "", back_text: str | None = "Retour",
                 next_text: str | None = "Continuer"):
        super().__init__()
        self.setObjectName("page")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 20, 28, 16)
        outer.setSpacing(10)
        t = QLabel(title)
        t.setObjectName("title")
        outer.addWidget(t)
        if subtitle:
            s = QLabel(subtitle)
            s.setObjectName("subtitle")
            s.setWordWrap(True)
            outer.addWidget(s)
        body = QWidget()
        body.setObjectName("page")
        self.body = QVBoxLayout(body)
        self.body.setContentsMargins(0, 6, 0, 6)
        self.body.setSpacing(12)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(body)
        scroll.setStyleSheet("QScrollArea { background: transparent; }")
        outer.addWidget(scroll, 1)
        foot = QHBoxLayout()
        self.footer = foot
        self.back_btn = QPushButton(back_text or "")
        self.back_btn.setVisible(bool(back_text))
        self.back_btn.clicked.connect(self.back_requested.emit)
        self.next_btn = QPushButton(next_text or "")
        self.next_btn.setObjectName("primary")
        self.next_btn.setVisible(bool(next_text))
        self.next_btn.clicked.connect(self.next_requested.emit)
        foot.addWidget(self.back_btn)
        foot.addStretch()
        foot.addWidget(self.next_btn)
        outer.addLayout(foot)

    def on_enter(self) -> None:           # appelé à chaque affichage de la page
        pass

    def leave(self) -> None:              # appelé avant de quitter la page vers l'avant
        pass


class DropZone(QLabel):
    """Zone où l'on dépose un fichier (ou clic pour parcourir via le bouton externe)."""
    file_dropped = Signal(str)
    TEXT = "Déposez ici votre fichier Excel (.xlsx) ou CSV\nou utilisez le bouton « Parcourir… »"

    def __init__(self, extensions=(".xlsx", ".xlsm", ".csv")):
        super().__init__(self.TEXT)
        self.extensions = extensions
        self.setObjectName("dropzone")
        self.setAlignment(Qt.AlignCenter)
        self.setAcceptDrops(True)
        self.setMinimumHeight(110)

    def _set(self, hover: bool):
        self.setObjectName("dropzoneHover" if hover else "dropzone")
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, e):
        urls = e.mimeData().urls()
        if urls and urls[0].isLocalFile():
            self._set(True)
            e.acceptProposedAction()

    def dragLeaveEvent(self, e):
        self._set(False)

    def dropEvent(self, e):
        self._set(False)
        urls = e.mimeData().urls()
        if urls and urls[0].isLocalFile():
            self.file_dropped.emit(urls[0].toLocalFile())

    def show_file(self, path: str | None):
        self.setText(f"Fichier chargé :\n{Path(path).name}\n(déposez un autre fichier pour le remplacer)"
                     if path else self.TEXT)
