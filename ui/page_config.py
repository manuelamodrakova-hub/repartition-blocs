"""Page 1 : configuration du cadre d'optimisation (onglets General et Personalisation)."""
from __future__ import annotations

from datetime import date

from PySide6.QtCore import Qt, QDate
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QComboBox, QFileDialog, QFormLayout, QGridLayout, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox,
                               QTabWidget, QTableWidget, QTableWidgetItem, QToolButton, QVBoxLayout, QWidget)

from repartition.config import Config, Group, MAX_BLOCS, MAX_PREFS
from repartition.solver import COST_FUNCTIONS
from .state import AppState, last_config_path, load_last_config, save_last_config
from .widgets import Banner, Page

NO_DATE = QDate(2000, 1, 1)


def _qdate_edit():
    from PySide6.QtWidgets import QDateEdit
    d = QDateEdit()
    d.setCalendarPopup(True)
    d.setDisplayFormat("dd.MM.yyyy")
    d.setMinimumDate(NO_DATE)
    d.setSpecialValueText("—")
    d.setDate(NO_DATE)
    return d


class ConfigPage(Page):
    def __init__(self, state: AppState):
        super().__init__("Configuration",
                         "Définissez le cadre de l'optimisation : nombre de blocs, nombre de préférences, "
                         "groupes et capacités.", back_text=None, next_text="Continuer")
        self.state = state
        self.tabs = QTabWidget()
        self.body.addWidget(self.tabs)
        self._build_general()
        self._build_personalisation()
        self.errors = Banner("", "bad")
        self.body.addWidget(self.errors)
        row = QHBoxLayout()
        for text, fn in (("Charger une configuration…", self._load), ("Enregistrer la configuration…", self._save),
                         ("Dernière configuration", self._load_last), ("Exemple", self._example),
                         ("Tout effacer", self._reset)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
            if fn == self._load_last:
                self.btn_last = b
                b.setToolTip("Recharge la configuration utilisée lors de la dernière répartition.")
        row.addStretch()
        self.body.addLayout(row)
        self.body.addStretch()
        self.load_from_cfg(state.cfg)

    # ------------------------------------------------------------------------ onglet General
    def _build_general(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        mode = QHBoxLayout()
        self.btn_single, self.btn_multi = QPushButton("Un seul bloc"), QPushButton("Plusieurs blocs")
        self.mode_group = QButtonGroup(self)
        for b in (self.btn_single, self.btn_multi):
            b.setCheckable(True)
            self.mode_group.addButton(b)
            mode.addWidget(b)
        mode.addStretch()
        self.btn_single.setChecked(True)
        lay.addLayout(mode)
        form = QFormLayout()
        self.spin_blocs = QSpinBox()
        self.spin_blocs.setRange(1, MAX_BLOCS)
        self.spin_blocs.setMaximumWidth(110)
        self.spin_prefs = QSpinBox()
        self.spin_prefs.setRange(1, MAX_PREFS)
        self.spin_prefs.setMaximumWidth(110)
        self.lbl_blocs = QLabel("Numero de Blocs :")
        form.addRow(self.lbl_blocs, self.spin_blocs)
        form.addRow("Nombre de préférences par étudiant :", self.spin_prefs)
        lay.addLayout(form)
        lay.addWidget(QLabel("<b>Groupes</b> — nom et capacité (places par bloc)"))
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Nom du groupe", "Capacité (places par bloc)"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setMinimumHeight(340)
        lay.addWidget(self.table)
        row = QHBoxLayout()
        add = QPushButton("+ Ajouter un groupe")
        add.clicked.connect(lambda: self._add_group("", 10))
        rem = QPushButton("Supprimer la sélection")
        rem.clicked.connect(self._remove_selected)
        row.addWidget(add)
        row.addWidget(rem)
        row.addStretch()
        self.summary = QLabel()
        self.summary.setObjectName("hint")
        row.addWidget(self.summary)
        lay.addLayout(row)
        self.tabs.addTab(w, "General")
        self.btn_single.toggled.connect(self._on_mode)
        self.spin_blocs.valueChanged.connect(self._on_change)
        self.spin_prefs.valueChanged.connect(self._on_change)
        self.table.cellChanged.connect(lambda *_: self._on_change())

    @property
    def multi(self) -> bool:
        return self.btn_multi.isChecked()

    def _apply_mode(self):
        """Mode un seul bloc : on masque tout ce qui concerne les blocs multiples."""
        m = self.multi
        self.lbl_blocs.setVisible(m)
        self.spin_blocs.setVisible(m)
        self.blocs_box.setVisible(m)

    def _on_mode(self, *_):
        if getattr(self, "_loading", False):
            return
        self._apply_mode()
        if self.multi and self.spin_blocs.value() < 2:
            self.spin_blocs.setValue(2)
        elif not self.multi:
            self.spin_blocs.setValue(1)
        self._on_change()

    def _add_group(self, name: str, cap: int):
        self.table.blockSignals(True)
        r = self.table.rowCount()
        self.table.insertRow(r)
        self.table.setItem(r, 0, QTableWidgetItem(name))
        it = QTableWidgetItem()
        it.setData(Qt.EditRole, int(cap))
        it.setTextAlignment(Qt.AlignCenter)
        self.table.setItem(r, 1, it)
        self.table.blockSignals(False)
        self._on_change()
        if not name:
            self.table.editItem(self.table.item(r, 0))

    def _remove_selected(self):
        rows = sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True)
        for r in rows:
            self.table.removeRow(r)
        self._on_change()

    # ------------------------------------------------------------------------ onglet Personalisation
    def _build_personalisation(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        form = QFormLayout()
        self.edit_title = QLineEdit()
        self.edit_title.setPlaceholderText("Titre affiché dans les rapports")
        form.addRow("Titre de la répartition :", self.edit_title)
        self.combo_cost = QComboBox()
        self.combo_cost.addItems(COST_FUNCTIONS)
        form.addRow("Fonction de coût du rang :", self.combo_cost)
        self.spin_time = QSpinBox()
        self.spin_time.setRange(5, 3600)
        self.spin_time.setMaximumWidth(130)
        self.spin_time.setSuffix(" s")
        form.addRow("Limite de temps du solveur :", self.spin_time)
        lay.addLayout(form)
        self.blocs_box = QWidget()
        bl = QVBoxLayout(self.blocs_box)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.addWidget(QLabel("<b>Blocs</b> — libellé et dates (facultatif)"))
        self.blocs_grid = QGridLayout()
        bl.addLayout(self.blocs_grid)
        lay.addWidget(self.blocs_box)
        hint = QLabel("Rang au carré : pénalise davantage les mauvais choix (répartition plus équitable). "
                      "Rang : somme des rangs. Exponentielle : pénalise très fortement les derniers choix.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        lay.addStretch()
        self.tabs.addTab(w, "Personalisation")
        self._bloc_widgets: list[tuple[QLineEdit, object, object]] = []
        self.edit_title.textChanged.connect(self._on_change)
        self.combo_cost.currentIndexChanged.connect(self._on_change)
        self.spin_time.valueChanged.connect(self._on_change)

    def _rebuild_blocs(self, n: int, labels=(), starts=(), ends=()):
        while self.blocs_grid.count():
            it = self.blocs_grid.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        self._bloc_widgets = []
        for j, h in enumerate(["Bloc", "Libellé", "Début", "", "Fin", ""]):
            self.blocs_grid.addWidget(QLabel(f"<b>{h}</b>"), 0, j)
        for t in range(n):
            lab = QLineEdit(labels[t] if t < len(labels) else "")
            lab.setPlaceholderText(f"Bloc {t + 1}")
            ds, de = _qdate_edit(), _qdate_edit()
            for d, val in ((ds, starts[t] if t < len(starts) else ""), (de, ends[t] if t < len(ends) else "")):
                if val:
                    d.setDate(QDate.fromString(val, Qt.ISODate))
                d.dateChanged.connect(self._on_change)
            lab.textChanged.connect(self._on_change)
            clear_s, clear_e = QToolButton(), QToolButton()
            for b, d in ((clear_s, ds), (clear_e, de)):
                b.setText("✕")
                b.setToolTip("Effacer la date")
                b.clicked.connect(lambda _=False, dd=d: dd.setDate(NO_DATE))
            r = t + 1
            self.blocs_grid.addWidget(QLabel(f"{t + 1}"), r, 0)
            self.blocs_grid.addWidget(lab, r, 1)
            self.blocs_grid.addWidget(ds, r, 2)
            self.blocs_grid.addWidget(clear_s, r, 3)
            self.blocs_grid.addWidget(de, r, 4)
            self.blocs_grid.addWidget(clear_e, r, 5)
            self._bloc_widgets.append((lab, ds, de))
        self.blocs_grid.setColumnStretch(1, 1)

    # ------------------------------------------------------------------------ lecture / écriture
    def read_cfg(self) -> Config:
        groups = []
        for r in range(self.table.rowCount()):
            name = (self.table.item(r, 0).text() if self.table.item(r, 0) else "").strip()
            try:
                cap = int(self.table.item(r, 1).data(Qt.EditRole))
            except (TypeError, ValueError, AttributeError):
                cap = 0
            groups.append(Group(name, cap))
        iso = lambda d: "" if d.date() == NO_DATE else d.date().toString(Qt.ISODate)
        return Config(title=self.edit_title.text().strip() or "Répartition de blocs",
                      n_blocs=self.spin_blocs.value() if self.multi else 1, n_prefs=self.spin_prefs.value(), groups=groups,
                      bloc_labels=[w[0].text().strip() for w in self._bloc_widgets],
                      bloc_starts=[iso(w[1]) for w in self._bloc_widgets],
                      bloc_ends=[iso(w[2]) for w in self._bloc_widgets],
                      cost_function=self.combo_cost.currentText(), time_limit=self.spin_time.value())

    def load_from_cfg(self, cfg: Config):
        self._loading = True
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        self.table.blockSignals(False)
        for g in cfg.groups:
            self._add_group(g.name, g.capacity)
        self.spin_blocs.setValue(cfg.n_blocs)
        (self.btn_multi if cfg.n_blocs > 1 else self.btn_single).setChecked(True)
        self._apply_mode()
        self.spin_prefs.setValue(cfg.n_prefs)
        self.edit_title.setText(cfg.title)
        self.combo_cost.setCurrentText(cfg.cost_function)
        self.spin_time.setValue(cfg.time_limit)
        self._rebuild_blocs(cfg.n_blocs, cfg.bloc_labels, cfg.bloc_starts, cfg.bloc_ends)
        self._loading = False
        self._on_change()

    def _on_change(self, *_):
        if getattr(self, "_loading", False):
            return
        n = self.spin_blocs.value() if self.multi else 1
        if n != len(self._bloc_widgets):                   # conserver ce qui est déjà saisi
            cur = self.read_cfg()
            self._rebuild_blocs(n, cur.bloc_labels, cur.bloc_starts, cur.bloc_ends)
        cfg = self.read_cfg()
        errs = cfg.validate()
        total = sum(g.capacity for g in cfg.groups)
        self.summary.setText(f"{len(cfg.groups)} groupe(s) — {total} places par bloc")
        self.errors.set("<b>À corriger :</b><br>• " + "<br>• ".join(errs) if errs else "", "bad")
        self.next_btn.setEnabled(not errs)

    # ------------------------------------------------------------------------ actions
    def leave(self):
        self.state.cfg = self.read_cfg()
        self.state.notice = save_last_config(self.state.cfg)

    def _save(self):
        path, _ = QFileDialog.getSaveFileName(self, "Enregistrer la configuration", "configuration.json",
                                              "Configuration (*.json)")
        if path:
            self.read_cfg().save(path)

    def _load(self):
        path, _ = QFileDialog.getOpenFileName(self, "Charger une configuration", "", "Configuration (*.json)")
        if path:
            try:
                self.load_from_cfg(Config.load(path))
            except (OSError, ValueError) as e:
                QMessageBox.warning(self, "Configuration invalide", f"Impossible de lire ce fichier : {e}")

    def on_enter(self):
        self.btn_last.setEnabled(last_config_path().exists())

    def _load_last(self):
        try:
            self.load_from_cfg(load_last_config())
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Dernière configuration", f"Impossible de la recharger : {e}")

    def _example(self):
        self.load_from_cfg(Config.example())

    def _reset(self):
        self.load_from_cfg(Config())
