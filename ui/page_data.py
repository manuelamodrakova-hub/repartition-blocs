"""Page 2 : dépôt / chargement du fichier Excel des préférences, avec validation détaillée."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QHeaderView, QLabel, QPushButton, QTableWidget,
                               QTableWidgetItem)

from repartition.validation import DUPLICATE_CHOICE, validate, write_template, ValidationResult
from .state import AppState
from .widgets import Banner, DropZone, Page, esc

MAX_ROWS_SHOWN = 1000
OK_EXT = (".xlsx", ".xlsm", ".csv")


class DataPage(Page):
    def __init__(self, state: AppState):
        super().__init__("Données étudiantes",
                         "Déposez le fichier des préférences (un étudiant par ligne, colonnes « Choix 1 », "
                         "« Choix 2 »…). Il est vérifié : colonnes, noms de groupes, doublons, places.",
                         back_text="Retour", next_text="Continuer à la répartition")
        self.state = state
        self.drop = DropZone(OK_EXT)
        self.drop.file_dropped.connect(self.load_file)
        self.body.addWidget(self.drop)
        row = QHBoxLayout()
        browse = QPushButton("Parcourir…")
        browse.clicked.connect(self._browse)
        tpl = QPushButton("Télécharger un modèle Excel…")
        tpl.setToolTip("Fichier prêt à remplir : numéro d'étudiant, nom, prénom et colonnes « Choix 1 … N ».")
        tpl.clicked.connect(self._template)
        row.addWidget(browse)
        row.addWidget(tpl)
        row.addStretch()
        self.body.addLayout(row)
        self.id_label = QLabel("")
        self.id_label.setTextFormat(Qt.TextFormat.PlainText)      # contient un en-tête du fichier
        self.id_label.setObjectName("hint")
        self.body.addWidget(self.id_label)
        self.banner = Banner("", "info")
        self.body.addWidget(self.banner)
        duprow = QHBoxLayout()
        self.btn_dup = QPushButton()
        self.btn_dup.clicked.connect(self._toggle_duplicates)
        duprow.addWidget(self.btn_dup)
        duprow.addStretch()
        self.body.addLayout(duprow)
        self.issues = QTableWidget(0, 4)
        self.issues.setHorizontalHeaderLabels(["Gravité", "Ligne", "Colonne", "Détail"])
        self.issues.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.issues.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.issues.setMinimumHeight(170)
        self.issues.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.issues.setWordWrap(True)
        self.body.addWidget(self.issues)
        self.preview_label = QLabel("")
        self.preview = QTableWidget(0, 0)
        self.preview.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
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
            kept = (f" Le fichier précédent, « {esc(Path(self.state.source_path).name)} », reste chargé."
                    if self.state.source_path else "")
            self.banner.set(f"❌ <b>Format non pris en charge</b> : « {esc(p.name)} ». Formats acceptés : .xlsx, .xlsm, .csv."
                            f"{hint} Déposez un nouveau fichier.{kept}", "bad")
            return
        self.state.source_path = str(p)
        self.state.tolerate_duplicates = False
        self._validate()

    def on_enter(self):
        if self.state.source_path:                 # la configuration a pu changer : revalider
            self._validate()
        else:
            self._set_idle()

    def _toggle_duplicates(self):
        self.state.tolerate_duplicates = not self.state.tolerate_duplicates
        if self.state.source_path:
            self._validate()

    # -------------------------------------------------------------------------- validation
    def _validate(self):
        st = self.state
        res = validate(st.source_path, st.cfg, tolerate_duplicates=st.tolerate_duplicates)
        st.validation = res
        self.drop.show_file(st.source_path)
        # le numéro d'étudiant identifie les étudiants dès qu'une telle colonne existe, sinon Nom + Prénom
        self.id_label.setText(f"Étudiants identifiés par : {res.id_strategy}" if res.id_strategy else "")
        self.id_label.setVisible(bool(res.id_strategy))
        self._show_result(res)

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
                    it.setForeground(Qt.GlobalColor.darkRed)
                self.issues.setItem(r, c, it)
        self.issues.resizeRowsToContents()
        self.issues.setVisible(bool(shown))
        dups = [i for i in res.issues if i.code == DUPLICATE_CHOICE]
        tolerated = self.state.tolerate_duplicates
        self.btn_dup.setVisible(bool(dups))
        self.btn_dup.setText("Ne plus ignorer les choix en double" if tolerated
                             else f"Ignorer les choix en double ({len(dups)}) et continuer")
        if not res.ok:
            text = (f"❌ <b>Fichier refusé</b> — {len(errors)} erreur(s). Corrigez le fichier puis déposez-le à "
                    f"nouveau (il remplacera celui-ci). Le détail des problèmes est listé ci-dessous"
                    + (f" (les {MAX_ROWS_SHOWN} premiers)." if len(errors) + len(warns) > MAX_ROWS_SHOWN else "."))
            if dups and not tolerated:
                text += (f"<br>{len(dups)} choix en double (un étudiant a classé deux fois le même groupe). "
                         f"Vous pouvez corriger le fichier, ou ignorer ces doublons : le choix répété est alors "
                         f"laissé vide.")
            self.banner.set(text, "bad")
            self.next_btn.setEnabled(False)
            self._fill_preview([])
            return
        extra = f" {len(warns)} avertissement(s) à lire." if warns else ""
        if dups and tolerated:
            extra += f" Les {len(dups)} choix en double sont ignorés."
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
            self.preview.setItem(r, 0, QTableWidgetItem(s.label))
            for k, g in enumerate(s.prefs):
                self.preview.setItem(r, 1 + k, QTableWidgetItem(g))
        self.preview.resizeColumnsToContents()
        self.preview_label.setText(f"<b>Aperçu</b> ({n} premiers étudiants sur {len(students)})" if students else "")

    def _set_idle(self):
        self.banner.set("Aucun fichier chargé. Déposez un fichier Excel ou CSV pour continuer.", "info")
        self.next_btn.setEnabled(False)
        self.id_label.setVisible(False)
        self.btn_dup.setVisible(False)
        self.issues.setRowCount(0)
        self.issues.setVisible(False)
        self._fill_preview([])
        self.drop.show_file(None)
