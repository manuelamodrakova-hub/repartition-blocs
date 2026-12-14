"""Composants réutilisables : barre d'étapes, page de base, bandeau, zone de dépôt, section repliable."""
from __future__ import annotations

import html
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton, QToolButton, QVBoxLayout, QWidget,
                               QScrollArea)

STEPS = ["Configuration", "Données étudiantes", "Répartition"]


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


def esc(s) -> str:
    """Texte venant de l'utilisateur ou d'un fichier, à insérer dans un libellé en texte riche : balises neutralisées."""
    return html.escape(str(s))


class Banner(QLabel):
    """Bandeau d'information (kind : ok | warn | bad | info). Texte riche : passer les chaînes externes par `esc`."""

    def __init__(self, text: str = "", kind: str = "info"):
        super().__init__()
        self.setWordWrap(True)
        self.setTextFormat(Qt.TextFormat.RichText)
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


class Collapsible(QWidget):
    """Section repliable : un titre cliquable (flèche) et un contenu masqué par défaut."""
    toggled = Signal(bool)

    def __init__(self, title: str, content: QWidget, expanded: bool = False):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.button = QToolButton()
        self.button.setObjectName("collapsible")
        self.button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.button.setCheckable(True)
        self.button.setText(title)
        self.button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.content = content
        lay.addWidget(self.button)
        lay.addWidget(content)
        self.button.toggled.connect(self.set_expanded)
        self.set_expanded(expanded)

    @property
    def expanded(self) -> bool:
        return self.button.isChecked()

    def set_expanded(self, on: bool) -> None:
        if self.button.isChecked() != on:
            self.button.setChecked(on)          # déclenche à nouveau cette méthode
            return
        self.button.setArrowType(Qt.ArrowType.DownArrow if on else Qt.ArrowType.RightArrow)
        self.content.setVisible(on)
        self.toggled.emit(on)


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
        scroll.setFrameShape(QFrame.Shape.NoFrame)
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
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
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
