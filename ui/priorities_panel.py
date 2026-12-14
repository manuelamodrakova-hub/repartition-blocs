"""Étudiants prioritaires (facultatif) : liste d'étudiants et rang garanti, intégrés à la page Répartition."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QCompleter, QDialog, QDialogButtonBox, QHBoxLayout,
                               QHeaderView, QLabel, QPlainTextEdit, QPushButton, QSpinBox, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from repartition.config import Config, MAX_PREFS, Priorities
from repartition.pipeline import check_guarantee
from repartition.validation import Student, norm
from .widgets import Banner, esc


class PrioritiesPanel(QWidget):
    changed = Signal()

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 4, 0, 4)
        intro = QLabel("Chaque étudiant de la liste obtient, sans exception, un choix de rang inférieur ou égal au "
                       "rang garanti (1 = son premier choix). Si c'est impossible (trop de prioritaires pour un même "
                       "groupe), le calcul s'arrête et nomme les groupes surdemandés. Liste vide : tout le monde est "
                       "traité de la même façon.")
        intro.setObjectName("hint")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        rowg = QHBoxLayout()
        rowg.addWidget(QLabel("Rang garanti :"))
        self.guarantee = QSpinBox()
        self.guarantee.setRange(1, MAX_PREFS)
        self.guarantee.setMaximumWidth(90)
        self.guarantee.setToolTip("1 = premier choix garanti ; 2 = l'un de ses deux premiers choix ; etc.")
        self.guarantee.valueChanged.connect(lambda *_: self._update_count())
        rowg.addWidget(self.guarantee)
        rowg.addStretch()
        lay.addLayout(rowg)
        row2 = QHBoxLayout()
        self.search = QComboBox()
        self.search.setEditable(True)
        self.search.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.search.setMinimumWidth(320)
        comp = QCompleter(self.search.model(), self.search)
        comp.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        comp.setFilterMode(Qt.MatchFlag.MatchContains)
        comp.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.search.setCompleter(comp)
        edit = self.search.lineEdit()
        assert edit is not None                  # la liste est éditable : elle a toujours un champ de saisie
        edit.setPlaceholderText("Nom ou numéro d'étudiant…")
        edit.returnPressed.connect(self._add_from_search)
        add = QPushButton("Ajouter")
        add.clicked.connect(self._add_from_search)
        paste = QPushButton("Coller une liste…")
        paste.clicked.connect(self._paste_dialog)
        row2.addWidget(self.search, 1)
        row2.addWidget(add)
        row2.addWidget(paste)
        lay.addLayout(row2)
        self.table = QTableWidget(0, 1)
        self.table.setHorizontalHeaderLabels(["Étudiant prioritaire"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setMinimumHeight(160)
        self.table.setMaximumHeight(260)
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
        self.feasibility = Banner("", "warn")      # garantie impossible à tenir (vérifiée à chaque modification)
        lay.addWidget(self.feasibility)
        self._cfg: Config | None = None
        self._students: list[Student] = []
        self._by_id: dict[str, Student] = {}
        self._by_key: dict[str, str] = {}          # texte normalisé (label, nom, identifiant) -> identifiant
        self._update_count()

    # ---------------------------------------------------------------------------- données
    def set_students(self, students: list[Student], n_prefs: int, n_blocs: int = 1,
                     cfg: Config | None = None) -> None:
        """Liste des étudiants du fichier, triée par nom ; la sélection déjà faite est conservée si possible.

        Le rang garanti est borné entre le nombre de blocs (un groupe différent par bloc) et le nombre de préférences.
        Avec `cfg`, la faisabilité de la garantie est vérifiée à chaque modification de la liste.
        """
        self._cfg = cfg
        keep = self.ids()
        self._students = sorted(students, key=lambda s: (norm(s.name or s.id), norm(s.id)))
        self._by_id = {s.id: s for s in self._students}
        self._by_key = {}
        for s in self._students:
            for key in (s.label, s.id, s.name):
                if key:
                    self._by_key.setdefault(norm(key), s.id)
        self.search.clear()
        self.search.addItems([s.label for s in self._students])
        self.search.setCurrentIndex(-1)
        self.search.clearEditText()
        lo = max(1, n_blocs)
        self.guarantee.setRange(lo, max(lo, n_prefs))
        self.guarantee.setToolTip("1 = premier choix garanti ; 2 = l'un de ses deux premiers choix ; etc."
                                  + (f" Au moins {lo} avec {lo} blocs." if lo > 1 else ""))
        self._fill([i for i in keep if i in self._by_id])

    def set_priorities(self, prio: Priorities) -> None:
        self.guarantee.setValue(max(self.guarantee.minimum(), min(prio.guarantee_rank, self.guarantee.maximum())))
        self._fill([i for i in prio.students if i in self._by_id])      # les identifiants inconnus sont ignorés

    def priorities(self) -> Priorities:
        return Priorities(students=self.ids(), guarantee_rank=int(self.guarantee.value()))

    def ids(self) -> list[str]:
        items = (self.table.item(r, 0) for r in range(self.table.rowCount()))
        return [str(it.data(Qt.ItemDataRole.UserRole)) for it in items if it is not None]

    def _fill(self, ids: list[str]) -> None:
        self.table.setRowCount(0)
        for sid in ids:
            self._append(sid)
        self._update_count()

    def _append(self, sid: str) -> None:
        r = self.table.rowCount()
        self.table.insertRow(r)
        it = QTableWidgetItem(self._by_id[sid].label)
        it.setData(Qt.ItemDataRole.UserRole, sid)
        self.table.setItem(r, 0, it)

    def _update_count(self) -> None:
        n = self.table.rowCount()
        self.count.setText(f"{n} étudiant(s) prioritaire(s)" if n else "Aucune priorité (par défaut)")
        self._check_feasibility()
        self.changed.emit()

    def _check_feasibility(self) -> None:
        """Signale tout de suite une garantie impossible à tenir, sans attendre le lancement du calcul."""
        text = ""
        if self._cfg is not None and self.table.rowCount():
            text = check_guarantee(self._cfg, self._students, self.priorities())
        self.feasibility.set(f"⚠ <b>Garantie impossible à tenir</b> : {esc(text)}" if text else "", "warn")

    # ---------------------------------------------------------------------------- actions
    def resolve(self, text: str) -> str | None:
        """Identifiant correspondant au texte saisi : égalité (nom, numéro, libellé), sinon sous-chaîne unique."""
        key = norm(text)
        if not key:
            return None
        if key in self._by_key:
            return self._by_key[key]
        found = {sid for k, sid in self._by_key.items() if key in k}
        return found.pop() if len(found) == 1 else None

    def add_texts(self, texts: list[str]) -> tuple[int, list[str]]:
        """Ajoute des étudiants (nom, numéro ou libellé) ; retourne (nb ajoutés, textes non reconnus)."""
        have = set(self.ids())
        added, unknown = 0, []
        for text in texts:
            text = text.strip()
            if not text:
                continue
            sid = self.resolve(text)
            if sid is None:
                unknown.append(text)
            elif sid not in have:
                self._append(sid)
                have.add(sid)
                added += 1
        self._update_count()
        return added, unknown

    def _add_from_search(self):
        text = self.search.currentText().strip()
        if not text:
            return
        added, unknown = self.add_texts([text])
        if unknown:
            self.msg.set(f"« {esc(unknown[0])} » ne correspond à aucun étudiant du fichier (ou à plusieurs : précisez).",
                         "bad")
        else:
            self.msg.set("", "info")
        self.search.setCurrentIndex(-1)
        self.search.clearEditText()

    def _paste_dialog(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("Coller une liste d'étudiants")
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel("Un étudiant par ligne : numéro d'étudiant, ou « Nom Prénom » tel qu'il figure dans le fichier."))
        box = QPlainTextEdit()
        lay.addWidget(box)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        dlg.resize(420, 360)
        if dlg.exec():
            added, unknown = self.add_texts(box.toPlainText().splitlines())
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
