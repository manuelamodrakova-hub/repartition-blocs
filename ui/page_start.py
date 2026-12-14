"""Écran d'accueil : nouvelle répartition, dernière configuration, préréglages, archive, guide."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QLabel, QListWidget,
                               QListWidgetItem, QMessageBox, QPushButton, QTextBrowser, QVBoxLayout)

from repartition.config import Config
from repartition.repro_zip import Archive, load_zip
from .state import (AppState, archive_dir, delete_preset, last_config_path, list_presets, load_last_config,
                    load_preset, resource_path)
from .widgets import Banner, Page, card, esc

GUIDE = "docs/GUIDE_UTILISATEUR.md"


class GuideDialog(QDialog):
    """Le guide d'utilisation, affiché dans l'application."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Guide d'utilisation")
        self.resize(860, 680)
        lay = QVBoxLayout(self)
        self.view = QTextBrowser()
        self.view.setOpenExternalLinks(True)
        try:
            self.view.setMarkdown(resource_path(GUIDE).read_text(encoding="utf-8"))
        except OSError:
            self.view.setPlainText("Le guide n'a pas été trouvé dans cette installation. Il est disponible dans le "
                                   "dépôt du projet : docs/GUIDE_UTILISATEUR.md.")
        lay.addWidget(self.view)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.rejected.connect(self.reject)
        bb.accepted.connect(self.accept)
        lay.addWidget(bb)


class StartPage(Page):
    start_new = Signal()
    start_last = Signal(object)          # Config
    start_preset = Signal(object)        # Config
    start_archive = Signal(object, str)  # Archive, chemin du fichier source extrait

    def __init__(self, state: AppState):
        super().__init__("Répartition de blocs",
                         "Répartit des étudiants dans des groupes à partir de leurs préférences classées, en "
                         "respectant les places disponibles. Tout se calcule sur cet ordinateur.",
                         back_text=None, next_text=None)
        self.state = state
        f, lay = card()
        self.btn_new, _ = self._big("Nouvelle répartition",
                                    "Définissez les groupes et leurs places, puis chargez le fichier des préférences.",
                                    lay, primary=True)
        self.btn_new.clicked.connect(self.start_new.emit)
        self.btn_last, self.last_hint = self._big("Reprendre la dernière configuration", "", lay)
        self.last_hint.setTextFormat(Qt.TextFormat.PlainText)     # contient le titre lu dans un JSON
        self.btn_last.clicked.connect(self._last)
        self.btn_zip, _ = self._big("Ouvrir une archive ZIP…",
                                    "Recharge la configuration, les priorités et le fichier d'une répartition déjà "
                                    "effectuée (archive de reproductibilité).", lay)
        self.btn_zip.clicked.connect(self._open_archive)
        self.body.addWidget(f)

        f2, lay2 = card()
        lay2.addWidget(QLabel("<b>Préréglages</b> — configurations enregistrées depuis la page Configuration"))
        self.presets = QListWidget()
        self.presets.setMaximumHeight(140)
        self.presets.itemDoubleClicked.connect(lambda *_: self._use_preset())
        lay2.addWidget(self.presets)
        self.presets_hint = QLabel("Aucun préréglage pour l'instant.")
        self.presets_hint.setObjectName("hint")
        lay2.addWidget(self.presets_hint)
        row = QHBoxLayout()
        self.btn_use = QPushButton("Utiliser ce préréglage")
        self.btn_use.setObjectName("primary")
        self.btn_use.clicked.connect(self._use_preset)
        self.btn_del = QPushButton("Supprimer")
        self.btn_del.clicked.connect(self._delete_preset)
        row.addWidget(self.btn_use)
        row.addWidget(self.btn_del)
        row.addStretch()
        lay2.addLayout(row)
        self.body.addWidget(f2)
        self.msg = Banner("", "bad")
        self.body.addWidget(self.msg)
        self.body.addStretch()
        guide = QPushButton("Guide d'utilisation")
        guide.clicked.connect(lambda: GuideDialog(self).exec())
        self.footer.insertWidget(0, guide)

    @staticmethod
    def _big(title: str, desc: str, lay: QVBoxLayout, primary: bool = False) -> tuple[QPushButton, QLabel]:
        b = QPushButton(title)
        b.setObjectName("primary" if primary else "big")
        if primary:
            b.setStyleSheet("padding: 18px 28px; font-size: 12pt; text-align: left;")
        lay.addWidget(b)
        d = QLabel(desc)
        d.setWordWrap(True)
        d.setObjectName("hint")
        d.setVisible(bool(desc))
        lay.addWidget(d)
        return b, d

    # ------------------------------------------------------------------------------ cycle de vie
    def on_enter(self):
        self.msg.set("", "bad")
        has_last = last_config_path().exists()
        self.btn_last.setEnabled(has_last)
        hint = "Aucune configuration mémorisée pour l'instant."
        if has_last:
            try:
                c = load_last_config()
                hint = (f"{c.title} — {len(c.groups)} groupes, {sum(c.capacities)} places"
                        + (f", {c.n_blocs} blocs" if c.n_blocs > 1 else "") + f", {c.n_prefs} préférences.")
            except Exception as e:                  # fichier de l'utilisateur : tout défaut s'affiche, rien ne bloque
                hint = f"La dernière configuration est illisible : {e}"
                self.btn_last.setEnabled(False)
        self.last_hint.setText(hint)
        self.last_hint.setVisible(True)
        self.presets.clear()
        names = list_presets()
        for n in names:
            self.presets.addItem(QListWidgetItem(n))
        self.presets.setVisible(bool(names))
        self.presets_hint.setVisible(not names)
        self.btn_use.setEnabled(bool(names))
        self.btn_del.setEnabled(bool(names))
        if names:
            self.presets.setCurrentRow(0)

    # ------------------------------------------------------------------------------ actions
    def _last(self):
        try:
            self.start_last.emit(load_last_config())
        except Exception as e:
            self.msg.set(f"Impossible de recharger la dernière configuration : {esc(e)}", "bad")

    def _selected_preset(self) -> str | None:
        it = self.presets.currentItem()
        return it.text() if it else None

    def _use_preset(self):
        name = self._selected_preset()
        if not name:
            return
        try:
            self.start_preset.emit(load_preset(name))
        except Exception as e:
            self.msg.set(f"Préréglage « {esc(name)} » illisible : {esc(e)}", "bad")

    def _delete_preset(self):
        name = self._selected_preset()
        if not name:
            return
        if QMessageBox.question(self, "Supprimer le préréglage",
                                f"Supprimer le préréglage « {name} » ?") == QMessageBox.StandardButton.Yes:
            delete_preset(name)
            self.on_enter()

    def _open_archive(self):
        path, _ = QFileDialog.getOpenFileName(self, "Ouvrir une archive de répartition", "", "Archive (*.zip)")
        if path:
            self.open_archive(path)

    def open_archive(self, path: str) -> bool:
        """Charge l'archive et émet `start_archive` ; retourne False (et affiche le motif) en cas d'échec."""
        try:
            archive: Archive = load_zip(path)
            src = archive_dir() / archive.source_name
            src.write_bytes(archive.source_bytes)
        except Exception as e:                      # archive d'un tiers : tout défaut s'affiche, rien ne bloque
            self.msg.set(f"Impossible d'ouvrir « {esc(Path(path).name)} » : {esc(e)}", "bad")
            return False
        self.start_archive.emit(archive, str(src))
        return True
