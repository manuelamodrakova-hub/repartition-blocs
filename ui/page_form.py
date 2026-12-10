"""Page : génération du formulaire Google (script Apps Script + guide)."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QMessageBox, QPushButton, QTextBrowser

from repartition import forms_gen
from .state import AppState
from .widgets import Banner, Page, card


class FormPage(Page):
    def __init__(self, state: AppState):
        super().__init__("Générer le formulaire Google",
                         "Le formulaire est créé par un petit script à coller dans Google Apps Script "
                         "(une seule exécution).", back_text="Retour", next_text="Continuer vers Données Étudiantes")
        self.state = state
        self.info = Banner("", "info")
        self.body.addWidget(self.info)
        f, lay = card()
        row = QHBoxLayout()
        self.btn_save = QPushButton("Enregistrer le script et le guide…")
        self.btn_save.setObjectName("primary")
        self.btn_save.clicked.connect(self.save_kit_dialog)
        self.btn_copy = QPushButton("Copier le script")
        self.btn_copy.clicked.connect(self.copy_script)
        self.btn_open = QPushButton("Ouvrir script.google.com")
        self.btn_open.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://script.google.com")))
        for b in (self.btn_save, self.btn_copy, self.btn_open):
            row.addWidget(b)
        row.addStretch()
        lay.addLayout(row)
        self.status = Banner("", "ok")
        lay.addWidget(self.status)
        self.guide = QTextBrowser()
        self.guide.setMinimumHeight(330)
        lay.addWidget(self.guide)
        self.body.addWidget(f)

    def on_enter(self):
        c = self.state.cfg
        self.info.set(f"Le formulaire enregistre l'<b>adresse e-mail</b> de chaque étudiant (c'est elle qui l'identifie) et demande <b>Nom</b> et <b>Prénom</b>, puis un classement de "
                      f"<b>{c.n_prefs}</b> groupes parmi <b>{len(c.groups)}</b> (grille « un seul choix par colonne » : "
                      f"aucun doublon possible). Les étudiants doivent être connectés à Google.", "info")
        self.guide.setMarkdown(forms_gen.build_guide(c))
        self.status.set("", "ok")

    def script(self) -> str:
        return forms_gen.build_apps_script(self.state.cfg)

    def save_kit(self, directory: str | Path) -> list[Path]:
        return forms_gen.save_form_kit(directory, self.state.cfg)

    def save_kit_dialog(self):
        d = QFileDialog.getExistingDirectory(self, "Dossier de destination")
        if d:
            try:
                paths = self.save_kit(d)
                self.status.set("Fichiers enregistrés :<br>" + "<br>".join(str(p) for p in paths), "ok")
            except OSError as e:
                QMessageBox.warning(self, "Enregistrement impossible", str(e))

    def copy_script(self):
        QGuiApplication.clipboard().setText(self.script())
        self.status.set("Script copié dans le presse-papiers : collez-le dans un projet Google Apps Script.", "ok")
