"""Page 3 : dépôt / chargement du fichier Excel des préférences, avec validation détaillée."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QMessageBox,
                               QPushButton, QTableWidget, QTableWidgetItem)

from repartition.validation import validate, write_template, ValidationResult
from .state import AppState
from .widgets import Banner, DropZone, Page

MAX_ROWS_SHOWN = 1000
OK_EXT = (".xlsx", ".xlsm", ".csv")


class DataPage(Page):
    def __init__(self, state: AppState):
        super().__init__("Données étudiantes",
                         "Déposez le fichier des préférences (export Excel du formulaire, ou modèle ci-dessous). "
                         "Il est vérifié : nombre de préférences, noms de groupes, doublons.",
                         back_text="Retour", next_text="Continuer aux Priorités")
        self.state = state
        self.drop = DropZone(OK_EXT)
        self.drop.file_dropped.connect(self.load_file)
        self.body.addWidget(self.drop)
        row = QHBoxLayout()
        browse = QPushButton("Parcourir…")
        browse.clicked.connect(self._browse)
        tpl = QPushButton("Télécharger un modèle Excel…")
        tpl.clicked.connect(self._template)
        self.chk_dup = QCheckBox("Tolérer les doublons de choix (le doublon est ignoré)")
        self.chk_dup.toggled.connect(self._revalidate)
        row.addWidget(browse)
        row.addWidget(tpl)
        row.addWidget(self.chk_dup)
        row.addStretch()
        self.body.addLayout(row)
        idrow = QHBoxLayout()
        self.id_label = QLabel("Identification des étudiants :")
        self.id_combo = QComboBox()
        self.id_combo.currentIndexChanged.connect(self._on_strategy)
        idrow.addWidget(self.id_label)
        idrow.addWidget(self.id_combo, 1)
        self.body.addLayout(idrow)
        self.banner = Banner("", "info")
        self.body.addWidget(self.banner)
        self.issues = QTableWidget(0, 4)
        self.issues.setHorizontalHeaderLabels(["Gravité", "Ligne", "Colonne", "Détail"])
        self.issues.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.issues.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.issues.setMinimumHeight(170)
        self.issues.setEditTriggers(QTableWidget.NoEditTriggers)
        self.issues.setWordWrap(True)
        self.body.addWidget(self.issues)
        self.preview_label = QLabel("")
        self.preview = QTableWidget(0, 0)
        self.preview.setEditTriggers(QTableWidget.NoEditTriggers)
        self.preview.setMinimumHeight(170)
        self.body.addWidget(self.preview_label)
        self.body.addWidget(self.preview)
        self._set_idle()

    # -------------------------------------------------------------------------- chargement
    def _browse(self):
        path, _ = QFileDialog.getOpenFileName(self, "Fichier des préférences", "",
                                              "Excel / CSV (*.xlsx *.xlsm *.csv)")
        if path:
            self.load_file(path)

    def _template(self):
        path, _ = QFileDialog.getSaveFileName(self, "Enregistrer le modèle", "modele_preferences.xlsx",
                                              "Excel (*.xlsx)")
        if path:
            write_template(path, self.state.cfg)

    def load_file(self, path: str):
        p = Path(path)
        if p.suffix.lower() not in OK_EXT:
            hint = " Enregistrez-le d'abord au format .xlsx." if p.suffix.lower() == ".xls" else ""
            self.banner.set(f"❌ <b>Format non pris en charge</b> : « {p.name} ». Formats acceptés : .xlsx, .xlsm, .csv."
                            f"{hint} Déposez un nouveau fichier.", "bad")
            return
        self.state.source_path = str(p)
        self.state.id_strategy = ""
        self._validate()

    def on_enter(self):
        if self.state.source_path:                 # la configuration a pu changer : revalider
            self._validate()
        else:
            self._set_idle()

    def _revalidate(self, *_):
        self.state.tolerate_duplicates = self.chk_dup.isChecked()
        if self.state.source_path:
            self._validate()

    def _on_strategy(self, *_):
        if getattr(self, "_filling", False) or not self.state.source_path:
            return
        self.state.id_strategy = self.id_combo.currentText()
        self._validate()

    # -------------------------------------------------------------------------- validation
    def _validate(self):
        st = self.state
        res = validate(st.source_path, st.cfg, id_strategy=st.id_strategy or None,
                       tolerate_duplicates=self.chk_dup.isChecked())
        st.validation = res
        self.drop.show_file(st.source_path)
        self._fill_strategies(res)
        self._show_result(res)

    def _fill_strategies(self, res: ValidationResult):
        self._filling = True
        self.id_combo.clear()
        self.id_combo.addItems(res.id_strategies)
        if res.id_strategy:
            self.id_combo.setCurrentText(res.id_strategy)
        show = len(res.id_strategies) > 1
        self.id_label.setVisible(show)
        self.id_combo.setVisible(show)
        self._filling = False

    def _show_result(self, res: ValidationResult):
        cfg = self.state.cfg
        errors, warns = res.errors, res.warnings
        self.issues.setRowCount(0)
        shown = (errors + warns)[:MAX_ROWS_SHOWN]
        self.issues.setRowCount(len(shown))
        for r, i in enumerate(shown):
            vals = [i.severity, "" if i.row is None else str(i.row), i.column, i.message]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if i.severity == "Erreur":
                    it.setForeground(Qt.darkRed)
                self.issues.setItem(r, c, it)
        self.issues.resizeRowsToContents()
        self.issues.setVisible(bool(shown))
        if not res.ok:
            self.banner.set(
                f"❌ <b>Fichier refusé</b> — {len(errors)} erreur(s). Corrigez le fichier puis déposez-le à "
                f"nouveau (il remplacera celui-ci). Le détail des problèmes est listé ci-dessous"
                + (f" (les {MAX_ROWS_SHOWN} premiers)." if len(errors) + len(warns) > MAX_ROWS_SHOWN else "."),
                "bad")
            self.next_btn.setEnabled(False)
            self._fill_preview([])
            return
        extra = f" {len(warns)} avertissement(s) à lire." if warns else ""
        self.banner.set(f"✅ <b>Fichier valide</b> — {len(res.students)} étudiants, {cfg.n_prefs} préférences "
                        f"par étudiant, groupes reconnus.{extra}", "ok")
        self.next_btn.setEnabled(True)
        self._fill_preview(res.students)

    def _fill_preview(self, students):
        cfg = self.state.cfg
        self.preview.clear()
        n = min(8, len(students))
        self.preview.setColumnCount(1 + cfg.n_prefs)
        self.preview.setHorizontalHeaderLabels(["Étudiant"] + [f"Choix {k}" for k in range(1, cfg.n_prefs + 1)])
        self.preview.setRowCount(n)
        for r, s in enumerate(students[:n]):
            self.preview.setItem(r, 0, QTableWidgetItem(s.id))
            for k, g in enumerate(s.prefs):
                self.preview.setItem(r, 1 + k, QTableWidgetItem(g))
        self.preview.resizeColumnsToContents()
        self.preview_label.setText(f"<b>Aperçu</b> ({n} premiers étudiants sur {len(students)})" if students else "")

    def _set_idle(self):
        self.banner.set("Aucun fichier chargé. Déposez un fichier Excel ou CSV pour continuer.", "info")
        self.next_btn.setEnabled(False)
        self.id_label.setVisible(False)
        self.id_combo.setVisible(False)
        self.issues.setRowCount(0)
        self.issues.setVisible(False)
        self._fill_preview([])
        self.drop.show_file(None)
