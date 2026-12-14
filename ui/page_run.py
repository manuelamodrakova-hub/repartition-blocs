"""Page 3 : étudiants prioritaires (facultatif), lancement de la répartition, journal et téléchargements."""
from __future__ import annotations

import tempfile
import traceback
from datetime import date
from pathlib import Path

from PySide6.QtCore import QObject, QThread, Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QApplication, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit,
                               QProgressBar, QPushButton)

from repartition import pipeline, stats
from repartition.pipeline import RunData
from repartition.solver import CANCELLED, Cancel
from .priorities_panel import PrioritiesPanel
from .state import AppState
from .widgets import Banner, Collapsible, Page, card, esc


class Worker(QObject):
    log = Signal(str)
    finished = Signal(object)

    def __init__(self, cfg, students, priorities, source):
        super().__init__()
        self.args = (cfg, students, priorities, source)
        self.cancel = Cancel()

    def run(self):
        try:
            cfg, students, prio, source = self.args
            self.finished.emit(pipeline.run(cfg, students, prio, source, log=self.log.emit, cancel=self.cancel))
        except Exception as e:                       # erreur inattendue : remontée à l'interface, avec sa trace
            setattr(e, "details", traceback.format_exc())
            self.finished.emit(e)


class RunPage(Page):
    restart_requested = Signal()

    def __init__(self, state: AppState):
        super().__init__("Répartition", "Vérifiez le résumé, désignez d'éventuels étudiants prioritaires, puis "
                                        "lancez le calcul.",
                         back_text="Retour", next_text="Nouvelle répartition")
        self.next_btn.setObjectName("")
        self.next_btn.setStyleSheet("")
        self.next_btn.clicked.disconnect()
        self.next_btn.clicked.connect(self.restart_requested.emit)
        self.state = state
        self._thread: QThread | None = None
        self._worker: Worker | None = None
        self.close_when_done = False            # la fenêtre a été fermée pendant un calcul
        # --- résumé + priorités + lancement
        f, lay = card()
        self.summary = QLabel()
        self.summary.setTextFormat(Qt.TextFormat.RichText)
        self.summary.setWordWrap(True)
        lay.addWidget(self.summary)
        self.prio_panel = PrioritiesPanel()
        self.prio_panel.changed.connect(self._refresh_summary)
        self.prio_box = Collapsible("Étudiants prioritaires (facultatif)", self.prio_panel)
        lay.addWidget(self.prio_box)
        row = QHBoxLayout()
        self.run_btn = QPushButton("Lancer la répartition")
        self.run_btn.setObjectName("primary")
        self.run_btn.setStyleSheet("padding: 14px 40px; font-size: 13pt;")
        self.run_btn.clicked.connect(self.start)
        row.addWidget(self.run_btn)
        self.cancel_btn = QPushButton("Annuler")
        self.cancel_btn.setToolTip("Interrompt le calcul en cours ; aucun résultat n'est conservé.")
        self.cancel_btn.clicked.connect(self.cancel)
        self.cancel_btn.setVisible(False)
        row.addWidget(self.cancel_btn)
        row.addStretch()
        lay.addLayout(row)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        lay.addWidget(self.progress)
        self.body.addWidget(f)
        # --- journal
        self.logbox = QPlainTextEdit()
        self.logbox.setReadOnly(True)
        mono = QFont()
        mono.setFamilies(["Consolas", "Menlo", "Monaco", "Courier New"])
        mono.setPointSize(9)
        self.logbox.setFont(mono)
        self.logbox.setMinimumHeight(150)
        self.logbox.setPlaceholderText("Le journal d'exécution s'affichera ici.")
        self.body.addWidget(self.logbox)
        # --- résultat
        self.result_banner = Banner("", "ok")
        self.body.addWidget(self.result_banner)
        self.kpi_card, kl = card()
        self.kpis = QGridLayout()
        kl.addLayout(self.kpis)
        dl = QHBoxLayout()
        self.btn_xlsx = QPushButton("Répartition finale (Excel)")
        self.btn_pdf = QPushButton("Statistiques et résultats (PDF)")
        self.btn_zip = QPushButton("Archive de reproductibilité (ZIP)")
        for b, fn in ((self.btn_xlsx, self.download_excel), (self.btn_pdf, self.download_pdf),
                      (self.btn_zip, self.download_zip)):
            b.setObjectName("primary")
            b.clicked.connect(fn)
            dl.addWidget(b)
        kl.addLayout(dl)
        self.saved = Banner("", "ok")
        kl.addWidget(self.saved)
        self.body.addWidget(self.kpi_card)
        self.kpi_card.setVisible(False)

    # ------------------------------------------------------------------------ cycle de vie
    def on_enter(self):
        st = self.state
        students = st.validation.students if st.validation and st.validation.ok else []
        self.prio_panel.set_students(students, st.cfg.n_prefs, st.cfg.n_blocs, st.cfg)
        self.prio_panel.set_priorities(st.priorities)
        self.prio_box.set_expanded(bool(st.priorities.students))
        self._refresh_summary()
        self.run_btn.setEnabled(bool(students))
        if st.run is not None and (st.run.cfg != st.cfg or st.run.students != students):
            st.run = None                       # la configuration ou les données ont changé : résultat périmé
        if st.run is None:                      # idem après « Recommencer » ou une annulation : rien à montrer
            self._clear_result()

    def _clear_result(self):
        """Efface le résultat affiché : bannière, indicateurs et téléchargements, journal, mention d'enregistrement."""
        self.logbox.clear()
        self.result_banner.set("", "ok")
        self.kpi_card.setVisible(False)
        self.saved.set("", "ok")

    def _refresh_summary(self):
        st, c = self.state, self.state.cfg
        n = len(st.validation.students) if st.validation and st.validation.ok else 0
        prio = self.prio_panel.priorities()
        blocs = ""
        if c.n_blocs > 1:
            blocs = f"<br>{c.n_blocs} blocs :" + "".join(f"<br>&nbsp;&nbsp;• {esc(c.bloc_title(t))}"
                                                        for t in range(c.n_blocs))
        self.summary.setText(
            f"<b>{esc(c.title)}</b><br>{n} étudiants — {len(c.groups)} groupes ({sum(c.capacities)} places"
            f"{' par bloc' if c.n_blocs > 1 else ''}) — {c.n_prefs} préférences — coût « {esc(c.cost_function)} »{blocs}"
            + (f"<br>{len(prio.students)} étudiant(s) prioritaire(s), rang garanti ≤ {prio.guarantee_rank}"
               if prio.students else ""))

    def start(self):
        st = self.state
        if self.is_running() or not (st.validation and st.validation.ok):
            return
        st.priorities = self.prio_panel.priorities()
        errs = st.priorities.validate(st.cfg)
        if errs:
            self.result_banner.set("❌ <b>Priorités invalides</b><br>" + "<br>".join(errs), "bad")
            return
        self._clear_result()
        self._set_busy(True)
        self._thread = QThread(self)
        self._worker = Worker(st.cfg, st.validation.students, st.priorities, st.source_path)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.log.connect(self.logbox.appendPlainText)
        self._worker.finished.connect(self._done)
        self._worker.finished.connect(self._thread.quit)
        self._worker.finished.connect(self._worker.deleteLater)
        self._thread.finished.connect(self._thread_finished)
        self._thread.start()

    def is_running(self) -> bool:
        return self._thread is not None

    def cancel(self):
        """Demande l'arrêt du calcul en cours ; la page revient à l'état initial dès que le solveur s'arrête."""
        if self._worker is not None:
            self.cancel_btn.setEnabled(False)
            self.cancel_btn.setText("Annulation…")
            self._worker.cancel.request()

    def _set_busy(self, busy: bool):
        """Pendant un calcul, rien ne doit modifier l'état partagé : seul « Annuler » reste actif."""
        for b in (self.run_btn, self.back_btn, self.next_btn):
            b.setEnabled(not busy)
        self.prio_panel.setEnabled(not busy)
        self.cancel_btn.setVisible(busy)
        self.cancel_btn.setEnabled(busy)
        self.cancel_btn.setText("Annuler")
        self.progress.setRange(0, 0 if busy else 1)          # (0, 0) = indéterminé

    def _thread_finished(self):
        """Le fil est réellement terminé : on peut le libérer, et fermer si l'utilisateur l'avait demandé."""
        thread, self._thread, self._worker = self._thread, None, None
        if thread is not None:
            thread.deleteLater()
        if self.close_when_done:
            self.window().close()
            app = QApplication.instance()
            if app is not None:
                app.quit()

    def _done(self, out):
        self._set_busy(False)
        self.progress.setValue(1 if not isinstance(out, Exception) and out.result.ok else 0)
        self.finish(out)

    def finish(self, out):
        if isinstance(out, Exception):
            self.logbox.appendPlainText(f"ERREUR INATTENDUE : {out}\n{getattr(out, 'details', '')}")
            self.result_banner.set(f"❌ <b>Erreur inattendue</b> : {esc(out)}", "bad")
            return
        self.state.run = out
        if self.state.notice:
            self.logbox.appendPlainText(f"Avertissement : {self.state.notice}")
        r = out.result
        if r.status == CANCELLED:
            self.state.run = None
            self.result_banner.set("Calcul annulé. Aucun résultat n'a été conservé.", "info")
            return
        if not r.ok:
            self.result_banner.set(f"❌ <b>{esc(r.status)}</b><br>{esc(r.message)}", "bad")
            return
        s = stats.compute(out)
        k = s["kpi"]
        status = "solution optimale" if r.status == "Optimal" else r.status
        head = f"<b>Répartition terminée</b> — {esc(status)}, calculée en {r.runtime:.2f} s."
        if r.tie_break and r.tie_break != "Optimal":
            head += (" Départage non prouvé (limite de temps) : une autre répartition de même coût pourrait être "
                     "retenue à la relance.")
        if r.off_list:
            self.result_banner.set("⚠ " + head + "<br>" + self.off_list_text(out), "warn")
        else:
            self.result_banner.set("✅ " + head + "<br>Tous les étudiants sont placés dans un de leurs choix.", "ok")
        while self.kpis.count():
            it = self.kpis.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        items = [("Étudiants", f"{k['n_students']}"), ("Affectations", f"{k['n_assignments']}"),
                 ("1er choix", f"{k['pct_top1']:.0%}"), (f"Top {k['top3']}", f"{k['pct_top3']:.0%}"),
                 ("Rang moyen", f"{k['mean_rank']:.2f}"), ("Pire rang", f"{k['worst_rank']}"),
                 ("Score moyen (0–100)", f"{k['mean_score']:.1f}"), ("Durée", f"{r.runtime:.2f} s")]
        for i, (lab, val) in enumerate(items):
            col = i % 4
            row = (i // 4) * 2
            v = QLabel(f"<span style='font-size:16pt;font-weight:600'>{val}</span>")
            h = QLabel(lab)
            h.setObjectName("hint")
            self.kpis.addWidget(v, row, col)
            self.kpis.addWidget(h, row + 1, col)
        self.kpi_card.setVisible(True)

    @staticmethod
    def off_list_text(run, limit: int = 8) -> str:
        """Explication des affectations hors préférences, avec les étudiants concernés."""
        cfg, r = run.cfg, run.result
        who = [f"{esc(run.students[i].label)} ({esc(cfg.bloc_label(t)) + ' : ' if cfg.n_blocs > 1 else ''}"
               f"{esc(cfg.group_names[r.assignment[i][t]])})" for i, t in r.off_list]
        more = f" … et {len(who) - limit} autre(s)" if len(who) > limit else ""
        return (f"<b>{len(who)} affectation(s) hors des préférences.</b> Aucune répartition ne permettait de placer "
                f"tout le monde dans ses choix ; ce nombre est le minimum possible. Étudiants concernés : "
                + ", ".join(who[:limit]) + more + f".<br>Dans l'Excel, ces affectations ont le rang "
                f"{cfg.n_prefs + 1}. Le groupe a été choisi sans préférence de l'étudiant : vous pouvez le "
                f"recontacter, ou augmenter des capacités et relancer.")

    # ------------------------------------------------------------------------ enregistrements
    def _stamp(self) -> str:
        return date.today().isoformat()

    def _run_data(self) -> RunData:
        if self.state.run is None:
            raise RuntimeError("Aucune répartition calculée.")
        return self.state.run

    # Les modules d'export (openpyxl, matplotlib) ne sont chargés qu'au premier enregistrement :
    # ils ne ralentissent pas le démarrage de l'application.
    def save_excel(self, path):
        from repartition.export_excel import build_excel
        build_excel(self._run_data(), path)

    def save_pdf(self, path):
        from repartition.report_pdf import build_pdf
        build_pdf(self._run_data(), path)

    def save_zip(self, path):
        from repartition.report_pdf import build_pdf
        from repartition.repro_zip import build_zip
        run = self._run_data()
        with tempfile.TemporaryDirectory() as td:
            pdf = Path(td) / "statistiques_et_resultats.pdf"
            build_pdf(run, pdf)
            build_zip(run, path, extra={"output/statistiques_et_resultats.pdf": pdf})

    def _download(self, title, default, flt, fn):
        if not self.state.run or not self.state.run.result.ok:
            return
        path, _ = QFileDialog.getSaveFileName(self, title, default, flt)
        if not path:
            return
        try:
            fn(path)
            self.saved.set(f"Enregistré : {esc(path)}", "ok")
        except PermissionError:
            QMessageBox.warning(self, "Enregistrement impossible",
                                "Le fichier est ouvert dans un autre programme (ex. Excel). Fermez-le et réessayez.")
        except Exception as e:
            QMessageBox.warning(self, "Enregistrement impossible", str(e))

    def download_excel(self):
        self._download("Enregistrer la répartition", f"repartition_{self._stamp()}.xlsx", "Excel (*.xlsx)",
                       self.save_excel)

    def download_pdf(self):
        self._download("Enregistrer les statistiques", f"statistiques_{self._stamp()}.pdf", "PDF (*.pdf)",
                       self.save_pdf)

    def download_zip(self):
        self._download("Enregistrer l'archive", f"reproductibilite_{self._stamp()}.zip", "ZIP (*.zip)",
                       self.save_zip)
