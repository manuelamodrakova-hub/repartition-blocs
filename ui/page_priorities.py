"""Page 4 : étudiants prioritaires et poids (liste vide et poids 3 par défaut)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QSpinBox, QDialogButtonBox, QDoubleSpinBox, QHBoxLayout,
                               QHeaderView, QLabel, QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout)

from repartition.config import DEFAULT_PRIORITY_WEIGHT, Priorities
from repartition.validation import Student, norm
from .state import AppState
from .widgets import Banner, Page, card


class PrioritiesPage(Page):
    def __init__(self, state: AppState):
        super().__init__("Priorités",
                         "Facultatif : les étudiants prioritaires voient le coût de leurs choix multiplié par un "
                         "poids ; ils ont donc plus de chances d'obtenir leurs premiers choix. Par défaut : aucune "
                         "priorité, poids 3.", back_text="Retour", next_text="Continuer")
        self.state = state
        f, lay = card()
        row = QHBoxLayout()
        row.addWidget(QLabel("Poids par défaut :"))
        self.weight = QDoubleSpinBox()
        self.weight.setRange(1.0, 100.0)
        self.weight.setSingleStep(0.5)
        self.weight.setDecimals(2)
        self.weight.setValue(DEFAULT_PRIORITY_WEIGHT)
        row.addWidget(self.weight)
        apply_all = QPushButton("Appliquer à toute la liste")
        apply_all.clicked.connect(self._apply_all)
        row.addWidget(apply_all)
        row.addStretch()
        lay.addLayout(row)
        rowg = QHBoxLayout()
        rowg.addWidget(QLabel("Garantir aux prioritaires un choix de rang ≤"))
        self.guarantee = QSpinBox()
        self.guarantee.setRange(0, 20)
        self.guarantee.setSpecialValueText("aucune garantie")
        self.guarantee.setToolTip("0 = simple pondération. Sinon contrainte stricte : chaque prioritaire obtient "
                                  "un choix de rang ≤ cette valeur (1 = premier choix). Si c'est impossible, "
                                  "le calcul le signale au lieu de l'ignorer.")
        rowg.addWidget(self.guarantee)
        rowg.addStretch()
        lay.addLayout(rowg)
        row2 = QHBoxLayout()
        self.search = QComboBox()
        self.search.setEditable(True)
        self.search.setInsertPolicy(QComboBox.NoInsert)
        self.search.setMinimumWidth(320)
        comp = self.search.completer()
        comp.setFilterMode(Qt.MatchContains)
        comp.setCaseSensitivity(Qt.CaseInsensitive)
        self.search.lineEdit().setPlaceholderText("Rechercher un étudiant…")
        add = QPushButton("Ajouter")
        add.clicked.connect(self._add_from_search)
        paste = QPushButton("Coller une liste…")
        paste.clicked.connect(self._paste_dialog)
        row2.addWidget(self.search, 1)
        row2.addWidget(add)
        row2.addWidget(paste)
        lay.addLayout(row2)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Étudiant prioritaire", "Poids"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setMinimumHeight(260)
        lay.addWidget(self.table)
        row3 = QHBoxLayout()
        rem = QPushButton("Retirer la sélection")
        rem.clicked.connect(self._remove_selected)
        clear = QPushButton("Vider la liste")
        clear.clicked.connect(self.clear)
        self.count = QLabel()
        self.count.setObjectName("hint")
        row3.addWidget(rem)
        row3.addWidget(clear)
        row3.addStretch()
        row3.addWidget(self.count)
        lay.addLayout(row3)
        self.msg = Banner("", "info")
        lay.addWidget(self.msg)
        self.body.addWidget(f)

    # ---------------------------------------------------------------------------- données
    def students(self) -> dict[str, Student]:
        """Étudiants du fichier validé, par identifiant interne."""
        res = self.state.validation
        return {s.id: s for s in res.students} if res and res.ok else {}

    @staticmethod
    def shown(s: Student) -> str:
        """Libellé d'un étudiant dans cette page : « Nom Prénom (e-mail) », sans ambiguïté entre homonymes."""
        return f"{s.name} ({s.email})" if s.name and s.email else s.label

    def resolve(self, text: str) -> str | None:
        """Identifiant de l'étudiant désigné par `text` : une adresse e-mail, un libellé ou un nom non ambigu."""
        key = norm(text)
        hits = [s.id for s in self.students().values()
                if key in (norm(s.email), norm(self.shown(s)), norm(s.name))]
        return hits[0] if len(hits) == 1 else None

    def on_enter(self):
        ids = self.students()
        self.search.clear()
        self.search.addItems([self.shown(s) for s in ids.values()])
        self.search.setCurrentIndex(-1)
        self.weight.setValue(self.state.priorities.default_weight)
        self.guarantee.setValue(self.state.priorities.guarantee_rank)
        known = set(ids)
        current = {k: v for k, v in self.state.priorities.weights.items() if k in known}   # ignore les inconnus
        self._fill(current)

    def _fill(self, weights: dict[str, float]):
        self.table.setRowCount(0)
        for sid, w in weights.items():
            self._append(sid, w)
        self._update_count()

    def _append(self, sid: str, w: float):
        r = self.table.rowCount()
        self.table.insertRow(r)
        student = self.students().get(sid)
        it = QTableWidgetItem(self.shown(student) if student else sid)
        it.setData(Qt.UserRole, sid)                    # la priorité est enregistrée sous l'identifiant interne
        self.table.setItem(r, 0, it)
        sp = QDoubleSpinBox()
        sp.setRange(1.0, 100.0)
        sp.setSingleStep(0.5)
        sp.setValue(float(w))
        self.table.setCellWidget(r, 1, sp)

    def current(self) -> dict[str, float]:
        out = {}
        for r in range(self.table.rowCount()):
            out[self.table.item(r, 0).data(Qt.UserRole)] = float(self.table.cellWidget(r, 1).value())
        return out

    def _update_count(self):
        n = self.table.rowCount()
        self.count.setText(f"{n} étudiant(s) prioritaire(s)" if n else "Aucune priorité (par défaut)")

    # ---------------------------------------------------------------------------- actions
    def add_ids(self, ids: list[str]) -> tuple[int, list[str]]:
        """Ajoute des étudiants désignés par e-mail (ou par nom s'il est unique) ; retourne (nb ajoutés, inconnus)."""
        have = set(self.current())
        added, unknown = 0, []
        for text in ids:
            text = text.strip()
            if not text:
                continue
            sid = self.resolve(text)
            if sid is None:
                unknown.append(text)
            elif sid not in have:
                self._append(sid, self.weight.value())
                have.add(sid)
                added += 1
        self._update_count()
        return added, unknown

    def _add_from_search(self):
        text = self.search.currentText().strip()
        added, unknown = self.add_ids([text])
        if unknown:
            self.msg.set(f"« {unknown[0]} » ne désigne pas un étudiant unique du fichier : "
                         f"utilisez son adresse e-mail.", "bad")
        else:
            self.msg.set("", "info")
        self.search.setCurrentIndex(-1)
        self.search.clearEditText()

    def _paste_dialog(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("Coller une liste d'étudiants")
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel("Un étudiant par ligne : adresse e-mail (ou nom, s'il n'est porté que par un étudiant) :"))
        box = QPlainTextEdit()
        lay.addWidget(box)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        dlg.resize(420, 360)
        if dlg.exec():
            added, unknown = self.add_ids(box.toPlainText().splitlines())
            txt = f"{added} étudiant(s) ajouté(s)."
            if unknown:
                txt += f" Non reconnus ({len(unknown)}) : " + ", ".join(unknown[:8]) + ("…" if len(unknown) > 8 else "")
            self.msg.set(txt, "bad" if unknown else "ok")

    def _remove_selected(self):
        for r in sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True):
            self.table.removeRow(r)
        self._update_count()

    def clear(self):
        self.table.setRowCount(0)
        self._update_count()

    def _apply_all(self):
        for r in range(self.table.rowCount()):
            self.table.cellWidget(r, 1).setValue(self.weight.value())

    def leave(self):
        self.state.priorities = Priorities(default_weight=float(self.weight.value()), weights=self.current(),
                                      guarantee_rank=int(self.guarantee.value()))
