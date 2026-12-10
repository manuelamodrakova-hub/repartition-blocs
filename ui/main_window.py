"""Fenêtre principale : barre d'étapes + pages."""
from __future__ import annotations

from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox, QStackedWidget, QVBoxLayout, QWidget

from .page_choice import ChoicePage
from .page_config import ConfigPage
from .page_data import DataPage
from .page_form import FormPage
from .page_priorities import PrioritiesPage
from .page_run import RunPage
from .state import AppState
from .widgets import StepBar

# index de page -> index de l'étape affichée dans la barre
STEP_OF = {"config": 0, "choice": 1, "form": 1, "data": 2, "prio": 3, "run": 4}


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
        self.pages = {"config": ConfigPage(s), "choice": ChoicePage(s), "form": FormPage(s),
                      "data": DataPage(s), "prio": PrioritiesPage(s), "run": RunPage(s)}
        for p in self.pages.values():
            self.stack.addWidget(p)
        P = self.pages
        P["config"].next_requested.connect(lambda: self.go("choice", leave="config"))
        P["choice"].back_requested.connect(lambda: self.go("config"))
        P["choice"].go_data.connect(lambda: self.go("data"))
        P["choice"].go_form.connect(lambda: self.go("form"))
        P["form"].back_requested.connect(lambda: self.go("choice"))
        P["form"].next_requested.connect(lambda: self.go("data"))
        P["data"].back_requested.connect(lambda: self.go("choice"))
        P["data"].next_requested.connect(lambda: self.go("prio"))
        P["prio"].back_requested.connect(lambda: self.go("data"))
        P["prio"].next_requested.connect(lambda: self.go("run", leave="prio"))
        P["run"].back_requested.connect(lambda: self.go("prio"))
        P["run"].restart_requested.connect(self.restart)
        self.go("config")

    def go(self, name: str, leave: str | None = None) -> None:
        if leave:
            self.pages[leave].leave()
        page = self.pages[name]
        self.stack.setCurrentWidget(page)
        self.steps.set_current(STEP_OF[name])
        page.on_enter()

    def closeEvent(self, event) -> None:
        """Le solveur ne peut pas être interrompu : on attend sa fin plutôt que de détruire un fil actif."""
        run = self.pages["run"]
        if not run.is_running():
            event.accept()
            return
        event.ignore()
        if run.close_when_done:
            return
        answer = QMessageBox.question(
            self, "Calcul en cours",
            "Une répartition est en cours de calcul. Quitter quand même ?\n\n"
            "Le résultat sera perdu ; l'application se fermera dès que le solveur s'arrêtera "
            "(au plus tard à la limite de temps).")
        if answer == QMessageBox.Yes:
            run.close_when_done = True
            QApplication.instance().setQuitOnLastWindowClosed(False)   # quitter seulement à la fin du calcul
            self.hide()

    def restart(self) -> None:
        self.state.reset_all()
        self.pages["config"].load_from_cfg(self.state.cfg)
        self.pages["data"]._set_idle()
        self.pages["prio"].clear()
        self.go("config")
