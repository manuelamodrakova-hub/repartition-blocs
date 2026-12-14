"""Fenêtre principale : écran d'accueil, puis barre d'étapes + pages."""
from __future__ import annotations

from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox, QStackedWidget, QVBoxLayout, QWidget

from repartition.config import Config
from repartition.repro_zip import Archive
from .page_config import ConfigPage
from .page_data import DataPage
from .page_run import RunPage
from .page_start import StartPage
from .state import AppState, clear_archive_dir
from .widgets import StepBar

# index de page -> index de l'étape affichée dans la barre (l'accueil n'est pas une étape)
STEP_OF = {"config": 0, "data": 1, "run": 2}


class MainWindow(QMainWindow):
    def __init__(self, state: AppState | None = None):
        super().__init__()
        self.state = state or AppState()
        self.setWindowTitle("Répartition de blocs")
        self.resize(1120, 760)
        central = QWidget()
        lay = QVBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.steps = StepBar()
        lay.addWidget(self.steps)
        self.stack = QStackedWidget()
        lay.addWidget(self.stack, 1)
        self.setCentralWidget(central)
        s = self.state
        self.pages = {"start": StartPage(s), "config": ConfigPage(s), "data": DataPage(s), "run": RunPage(s)}
        for p in self.pages.values():
            self.stack.addWidget(p)
        P = self.pages
        P["start"].start_new.connect(lambda: self.begin(Config()))
        P["start"].start_last.connect(self.begin)
        P["start"].start_preset.connect(self.begin)
        P["start"].start_archive.connect(self.begin_archive)
        P["config"].back_requested.connect(lambda: self.go("start"))
        P["config"].next_requested.connect(lambda: self.go("data", leave="config"))
        P["data"].back_requested.connect(lambda: self.go("config"))
        P["data"].next_requested.connect(lambda: self.go("run"))
        P["run"].back_requested.connect(lambda: self.go("data"))
        P["run"].restart_requested.connect(self.restart)
        self.go("start")

    def go(self, name: str, leave: str | None = None) -> None:
        if leave:
            self.pages[leave].leave()
        page = self.pages[name]
        self.stack.setCurrentWidget(page)
        self.steps.setVisible(name in STEP_OF)
        if name in STEP_OF:
            self.steps.set_current(STEP_OF[name])
        page.on_enter()

    # ------------------------------------------------------------------------ démarrages
    def begin(self, cfg: Config) -> None:
        """Nouvelle répartition à partir d'une configuration (vierge, dernière utilisée ou préréglage)."""
        self.state.reset_all()
        self.state.cfg = cfg
        self.pages["config"].load_from_cfg(cfg)
        self.pages["data"]._set_idle()
        self.go("config")

    def begin_archive(self, archive: Archive, source_path: str) -> None:
        """Reprend une répartition depuis son archive : configuration, priorités et fichier source."""
        self.begin(archive.cfg)
        self.state.priorities = archive.priorities
        self.state.source_path = source_path

    def closeEvent(self, event) -> None:
        """Pendant un calcul : on l'annule et on attend l'arrêt du solveur plutôt que de détruire un fil actif."""
        run = self.pages["run"]
        if not run.is_running():
            clear_archive_dir()
            event.accept()
            return
        event.ignore()
        if run.close_when_done:
            return
        answer = QMessageBox.question(
            self, "Calcul en cours",
            "Une répartition est en cours de calcul. Quitter quand même ?\n\n"
            "Le calcul sera annulé et son résultat perdu.")
        if answer == QMessageBox.StandardButton.Yes:
            run.close_when_done = True
            run.cancel()
            app = QApplication.instance()
            if isinstance(app, QApplication):
                app.setQuitOnLastWindowClosed(False)                # quitter seulement à la fin du calcul
            self.hide()

    def restart(self) -> None:
        self.state.reset_all()
        clear_archive_dir()
        self.pages["config"].load_from_cfg(self.state.cfg)
        self.pages["data"]._set_idle()
        self.go("start")
