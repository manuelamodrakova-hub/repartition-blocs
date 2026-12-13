"""Orchestration : données -> résolution -> résultats + statistiques."""
from __future__ import annotations

import platform
import sys
import time
from dataclasses import dataclass, field
from functools import cached_property
from typing import Callable
from datetime import datetime

from importlib.metadata import PackageNotFoundError, version

import numpy as np
import pandas as pd

from . import solver
from .config import Config, Priorities
from .validation import Student


@dataclass
class RunData:
    cfg: Config
    priorities: Priorities
    students: list[Student]
    result: solver.SolveResult
    started: str = ""
    log: list[str] = field(default_factory=list)
    source_file: str = ""
    environment: dict = field(default_factory=dict)

    # --- vues pratiques ------------------------------------------------------------------------
    @property
    def n(self) -> int:
        return len(self.students)

    @cached_property
    def _priority_ids(self) -> frozenset[str]:
        return frozenset(self.priorities.students)

    def is_priority(self, s: Student) -> bool:
        return s.id in self._priority_ids

    def student_by_id(self, sid: str) -> Student | None:
        return next((s for s in self.students if s.id == sid), None)

    @cached_property
    def info_columns(self) -> list[str]:
        """Colonnes d'identité présentes chez au moins un étudiant, dans l'ordre de première apparition."""
        return list(dict.fromkeys(k for s in self.students for k in s.info))

    def long_table(self) -> pd.DataFrame:
        """Une ligne par (étudiant, bloc). Calculée une fois ; une copie est retournée."""
        return self._long.copy()

    @cached_property
    def _long(self) -> pd.DataFrame:
        rows = []
        N = self.cfg.n_prefs
        for i, s in enumerate(self.students):
            for t in range(self.cfg.n_blocs):
                g = self.result.assignment[i][t]
                rows.append({"id": s.id, "prioritaire": self.is_priority(s), "bloc": t + 1,
                             "groupe": self.cfg.group_names[g], "rang": self.result.rank[i][t],
                             **{f"info_{k}": v for k, v in s.info.items()}})
        df = pd.DataFrame(rows)
        df["score"] = np.clip(np.where(N > 1, 100.0 * (N - df["rang"]) / max(N - 1, 1), 100.0), 0.0, 100.0)
        return df

    def student_table(self) -> pd.DataFrame:
        """Une ligne par étudiant : rang moyen, score."""
        lt = self._long
        g = lt.groupby("id", sort=False).agg(rang_moyen=("rang", "mean"), score=("score", "mean"),
                                              pire_rang=("rang", "max"))
        return g.reset_index()


def _highspy_version() -> str:
    try:
        return version("highspy")
    except PackageNotFoundError:               # paquet figé sans métadonnées
        return "inconnue"


def environment_info() -> dict:
    return {"python": sys.version.split()[0], "platform": platform.platform(),
            "numpy": np.__version__, "highspy": _highspy_version(), "pandas": pd.__version__,
            "solver_version": solver.SOLVER_VERSION}


def check_guarantee(cfg: Config, students: list[Student], priorities: Priorities) -> str:
    """Vérifie à l'avance que la garantie des prioritaires est tenable ; retourne le motif si elle ne l'est pas.

    Condition nécessaire, rapide : les prioritaires seuls, limités à leurs choix de rang <= K, doivent pouvoir être
    placés. Le calcul complet peut encore échouer pour d'autres raisons (places totales), mais pas à cause de la
    garantie si ce contrôle passe.
    """
    errs = priorities.validate(cfg)
    if errs:
        return " ".join(errs)
    prio_ids = set(priorities.students)
    subset = [s for s in students if s.id in prio_ids]
    if not subset:
        return ""
    res = solver.solve(cfg.group_names, cfg.capacities, cfg.n_blocs, [s.prefs for s in subset], None,
                       cfg.cost_function, min(cfg.time_limit, 10), guaranteed=list(range(len(subset))),
                       guarantee_rank=priorities.guarantee_rank, tie_break=False)
    return res.message if res.status == "Infaisable" else ""


def run(cfg: Config, students: list[Student], priorities: Priorities, source_file: str = "",
        log: Callable[[str], None] = lambda s: None, cancel: solver.Cancel | None = None) -> RunData:
    lines: list[str] = []

    def _log(msg: str):
        stamp = datetime.now().strftime("%H:%M:%S")
        lines.append(f"[{stamp}] {msg}")
        log(lines[-1])

    started = datetime.now().isoformat(timespec="seconds")
    _log(f"Démarrage — {len(students)} étudiants, {len(cfg.groups)} groupes, {cfg.n_blocs} bloc(s), "
         f"{cfg.n_prefs} préférences, coût « {cfg.cost_function} ».")
    prio_ids = set(priorities.students)
    guaranteed = [i for i, s in enumerate(students) if s.id in prio_ids]
    if guaranteed:
        _log(f"{len(guaranteed)} étudiant(s) prioritaire(s) : rang garanti <= {priorities.guarantee_rank}.")
    t0 = time.time()
    res = solver.solve(cfg.group_names, cfg.capacities, cfg.n_blocs, [s.prefs for s in students],
                       None, cfg.cost_function, cfg.time_limit, log=_log,
                       guaranteed=guaranteed, guarantee_rank=priorities.guarantee_rank if guaranteed else 0,
                       cancel=cancel, student_keys=[s.id for s in students])
    if res.status == solver.CANCELLED:
        _log("Calcul annulé par l'utilisateur.")
    elif not res.ok:
        _log(f"ÉCHEC — {res.status} : {res.message}")
    else:
        _log(f"Terminé en {time.time() - t0:.2f} s.")
    return RunData(cfg, priorities, students, res, started, lines, source_file, environment_info())
