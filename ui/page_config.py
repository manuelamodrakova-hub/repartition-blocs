"""Page 1 : configuration (groupes, places, préférences) et options avancées (coût, temps, plusieurs blocs)."""
from __future__ import annotations

from PySide6.QtCore import Qt, QDate
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QFormLayout, QGridLayout, QHBoxLayout,
                               QHeaderView, QInputDialog, QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox,
                               QTableWidget, QTableWidgetItem, QToolButton, QVBoxLayout, QWidget)

from repartition.config import Config, Group, MAX_BLOCS, MAX_PREFS
from repartition.solver import COST_FUNCTIONS
from .state import AppState, save_last_config, save_preset
from .widgets import Banner, Collapsible, Page, esc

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
                         "Les groupes et leurs places, et le nombre de groupes que chaque étudiant a classés.",
                         back_text="Accueil", next_text="Continuer")
        self.state = state
        self._loading = False
        self._build_general()
        self._build_advanced()
        self.errors = Banner("", "bad")
        self.body.addWidget(self.errors)
        self.saved = Banner("", "ok")
        self.body.addWidget(self.saved)
        row = QHBoxLayout()
        self.btn_preset = QPushButton("Enregistrer comme préréglage…")
        self.btn_preset.setToolTip("Enregistre cette configuration sous un nom ; elle apparaît sur l'écran d'accueil.")
        self.btn_preset.clicked.connect(self._save_preset)
        row.addWidget(self.btn_preset)
        row.addStretch()
        self.body.addLayout(row)
        self.body.addStretch()
        self.load_from_cfg(state.cfg)

    # ------------------------------------------------------------------------ partie principale
    def _build_general(self):
        form = QFormLayout()
        self.edit_title = QLineEdit()
        self.edit_title.setPlaceholderText("Titre affiché dans les rapports")
        form.addRow("Titre de la répartition :", self.edit_title)
        self.spin_prefs = QSpinBox()
        self.spin_prefs.setRange(1, MAX_PREFS)
        self.spin_prefs.setMaximumWidth(110)
        form.addRow("Nombre de préférences par étudiant :", self.spin_prefs)
        self.body.addLayout(form)
        self.lbl_groups = QLabel("<b>Groupes</b> — nom et nombre de places")
        self.body.addWidget(self.lbl_groups)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Nom du groupe", "Places"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setMinimumHeight(300)
        self.body.addWidget(self.table)
        row = QHBoxLayout()
        add = QPushButton("+ Ajouter un groupe")
        add.clicked.connect(lambda: self._add_group("", 10))
        rem = QPushButton("Supprimer la sélection")
        rem.clicked.connect(self._remove_selected)
        ex = QPushButton("Exemple")
        ex.setToolTip("Remplit 12 groupes de démonstration.")
        ex.clicked.connect(self._example)
        clear = QPushButton("Tout effacer")
        clear.clicked.connect(self._reset)
        for b in (add, rem, ex, clear):
            row.addWidget(b)
        row.addStretch()
        self.summary = QLabel()
        self.summary.setObjectName("hint")
        row.addWidget(self.summary)
        self.body.addLayout(row)
        self.edit_title.textChanged.connect(self._on_change)
        self.spin_prefs.valueChanged.connect(self._on_change)
        self.table.cellChanged.connect(lambda *_: self._on_change())

    # ------------------------------------------------------------------------ options avancées
    def _build_advanced(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(12, 4, 0, 4)
        form = QFormLayout()
        self.combo_cost = QComboBox()
        self.combo_cost.addItems(COST_FUNCTIONS)
        form.addRow("Fonction de coût du rang :", self.combo_cost)
        hint = QLabel("Rang au carré (recommandé) : pénalise davantage les mauvais choix, répartition plus équitable. "
                      "Rang : somme des rangs. Exponentielle : pénalise très fortement les derniers choix.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        form.addRow("", hint)
        self.spin_time = QSpinBox()
        self.spin_time.setRange(5, 3600)
        self.spin_time.setMaximumWidth(130)
        self.spin_time.setSuffix(" s")
        form.addRow("Limite de temps du solveur :", self.spin_time)
        lay.addLayout(form)
        self.chk_multi = QCheckBox("Plusieurs blocs : chaque étudiant suit un groupe différent à chaque bloc")
        lay.addWidget(self.chk_multi)
        self.blocs_box = QWidget()
        bl = QVBoxLayout(self.blocs_box)
        bl.setContentsMargins(24, 0, 0, 0)
        brow = QHBoxLayout()
        self.lbl_blocs = QLabel("Nombre de blocs :")
        self.spin_blocs = QSpinBox()
        self.spin_blocs.setRange(1, MAX_BLOCS)
        self.spin_blocs.setMaximumWidth(110)
        brow.addWidget(self.lbl_blocs)
        brow.addWidget(self.spin_blocs)
        brow.addStretch()
        bl.addLayout(brow)
        bl.addWidget(QLabel("Libellé et dates de chaque bloc (facultatif) :"))
        self.blocs_grid = QGridLayout()
        bl.addLayout(self.blocs_grid)
        lay.addWidget(self.blocs_box)
        self.advanced = Collapsible("Options avancées", w)
        self.body.addWidget(self.advanced)
        self._bloc_widgets: list[tuple[QLineEdit, object, object]] = []
        self.combo_cost.currentIndexChanged.connect(self._on_change)
        self.spin_time.valueChanged.connect(self._on_change)
        self.chk_multi.toggled.connect(self._on_mode)
        self.spin_blocs.valueChanged.connect(self._on_change)

    @property
    def multi(self) -> bool:
        return self.chk_multi.isChecked()

    def _apply_mode(self):
        """Mode un seul bloc : tout ce qui concerne les blocs multiples est masqué."""
        self.blocs_box.setVisible(self.multi)
        self.lbl_groups.setText("<b>Groupes</b> — nom et nombre de places" + (" par bloc" if self.multi else ""))

    def _on_mode(self, *_):
        if self._loading:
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
        it.setData(Qt.ItemDataRole.EditRole, int(cap))
        it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.table.setItem(r, 1, it)
        self.table.blockSignals(False)
        self._on_change()
        item = self.table.item(r, 0)
        if not name and item is not None:
            self.table.editItem(item)

    def _remove_selected(self):
        rows = sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True)
        for r in rows:
            self.table.removeRow(r)
        self._on_change()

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
                    d.setDate(QDate.fromString(val, Qt.DateFormat.ISODate))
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
            name_item, cap_item = self.table.item(r, 0), self.table.item(r, 1)
            name = (name_item.text() if name_item is not None else "").strip()
            try:
                cap = int(cap_item.data(Qt.ItemDataRole.EditRole)) if cap_item is not None else 0
            except (TypeError, ValueError):
                cap = 0
            groups.append(Group(name, cap))
        iso = lambda d: "" if d.date() == NO_DATE else d.date().toString(Qt.DateFormat.ISODate)
        return Config(title=self.edit_title.text().strip() or "Répartition de blocs",
                      n_blocs=self.spin_blocs.value() if self.multi else 1, n_prefs=self.spin_prefs.value(),
                      groups=groups,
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
        n_blocs = min(max(cfg.n_blocs, 1), MAX_BLOCS)            # la valeur peut venir d'un JSON : jamais plus de widgets
        self.spin_blocs.setValue(n_blocs)
        self.chk_multi.setChecked(n_blocs > 1)
        self._apply_mode()
        self.spin_prefs.setValue(cfg.n_prefs)
        self.edit_title.setText(cfg.title)
        self.combo_cost.setCurrentText(cfg.cost_function)
        self.spin_time.setValue(cfg.time_limit)
        self._rebuild_blocs(n_blocs, cfg.bloc_labels, cfg.bloc_starts, cfg.bloc_ends)
        default = Config()
        self.advanced.set_expanded(n_blocs > 1 or cfg.cost_function != default.cost_function
                                   or cfg.time_limit != default.time_limit)
        self.saved.set("", "ok")
        self._loading = False
        self._on_change()

    def _on_change(self, *_):
        if self._loading:
            return
        n = self.spin_blocs.value() if self.multi else 1
        if n != len(self._bloc_widgets):                   # conserver ce qui est déjà saisi
            cur = self.read_cfg()
            self._rebuild_blocs(n, cur.bloc_labels, cur.bloc_starts, cur.bloc_ends)
        cfg = self.read_cfg()
        errs = cfg.validate()
        total = sum(g.capacity for g in cfg.groups)
        self.summary.setText(f"{len(cfg.groups)} groupe(s) — {total} places" + (" par bloc" if self.multi else ""))
        self.errors.set("<b>À corriger :</b><br>• " + "<br>• ".join(errs) if errs else "", "bad")
        self.next_btn.setEnabled(not errs)
        self.btn_preset.setEnabled(not errs)

    # ------------------------------------------------------------------------ actions
    def leave(self):
        self.state.cfg = self.read_cfg()
        self.state.notice = save_last_config(self.state.cfg)

    def _save_preset(self):
        cfg = self.read_cfg()
        if cfg.validate():
            return
        name, ok = QInputDialog.getText(self, "Enregistrer comme préréglage", "Nom du préréglage :",
                                        QLineEdit.EchoMode.Normal, cfg.title)
        if not ok:
            return
        try:
            used = save_preset(name, cfg)
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Préréglage", f"Impossible d'enregistrer le préréglage : {e}")
            return
        self.saved.set(f"Préréglage « {esc(used)} » enregistré : il apparaît sur l'écran d'accueil.", "ok")

    def _example(self):
        self.load_from_cfg(Config.example())

    def _reset(self):
        self.load_from_cfg(Config())
