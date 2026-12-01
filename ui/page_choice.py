"""Page 2 : deux actions possibles (formulaire ou données étudiantes)."""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from .state import AppState
from .widgets import Page, card


class ChoicePage(Page):
    go_form = Signal()
    go_data = Signal()

    def __init__(self, state: AppState):
        super().__init__("Que souhaitez-vous faire ?",
                         "Vous pouvez d'abord générer le formulaire Google pour récolter les préférences, "
                         "ou passer directement aux données étudiantes si vous les avez déjà.",
                         back_text="Retour", next_text=None)
        self.state = state
        self.summary = QLabel()
        self.summary.setObjectName("hint")
        self.body.addWidget(self.summary)
        row = QHBoxLayout()
        row.setSpacing(18)
        for title, desc, signal, primary in (
                ("Continuer vers Données Étudiantes",
                 "Déposez le fichier Excel des préférences. Il sera vérifié (colonnes, groupes, doublons).",
                 self.go_data, True),
                ("Générer formulaire",
                 "Crée un script Google Forms : chaque étudiant classe ses groupes préférés, sans doublon possible.",
                 self.go_form, False)):
            f, lay = card()
            b = QPushButton(title)
            b.setObjectName("primary" if primary else "big")
            if primary:
                b.setStyleSheet("padding: 22px 28px; font-size: 12pt; text-align: left;")
            b.clicked.connect(signal.emit)
            lay.addWidget(b)
            d = QLabel(desc)
            d.setWordWrap(True)
            d.setObjectName("hint")
            lay.addWidget(d)
            lay.addStretch()
            row.addWidget(f, 1)
        self.body.addLayout(row)
        self.body.addStretch()

    def on_enter(self):
        c = self.state.cfg
        self.summary.setText(f"Configuration : {len(c.groups)} groupes, {c.n_blocs} bloc(s), "
                             f"{c.n_prefs} préférences par étudiant, {sum(c.capacities)} places par bloc.")
