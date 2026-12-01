"""Optimisation de la répartition de blocs (modèle exact, programmation linéaire en nombres entiers).

Ce module est volontairement autonome (numpy + scipy uniquement) : il est copié tel quel dans
l'archive de reproductibilité et peut être relancé sans l'application.

Modèle
------
Variables binaires  x[i, k, t] = 1  si l'étudiant i suit son k-ième choix (groupe g(i,k)) au bloc t.

    minimiser    sum_{i,k,t}  poids_i * coût(rang_k) * x[i, k, t]
    sous         sum_k x[i, k, t]            = 1       (un groupe par étudiant et par bloc)
                 sum_t x[i, k, t]           <= 1       (jamais deux fois le même groupe)
                 sum_{(i,k): g(i,k)=g} x[i, k, t] <= capacité[g]   (capacité par groupe et par bloc)

C'est le même modèle que celui du classeur Excel (feuilles Modèle / Contraintes), résolu ici par
HiGHS (scipy.optimize.milp). Pour un seul bloc c'est un problème d'affectation : l'optimum est exact
et trouvé en quelques secondes pour des centaines d'étudiants.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable, Sequence

import numpy as np
from scipy import sparse
from scipy.optimize import milp, LinearConstraint, Bounds

SOLVER_VERSION = "1.0"
COST_FUNCTIONS = ("Rang", "Rang au carré", "Exponentielle")


def rank_cost(rank: int, fn: str) -> float:
    """Coût de base d'un choix de rang `rank` (1 = premier choix)."""
    if fn == "Rang":
        return float(rank)
    if fn == "Rang au carré":
        return float(rank) ** 2
    if fn == "Exponentielle":
        return float(2 ** (rank - 1))
    raise ValueError(f"Fonction de coût inconnue : {fn}")


@dataclass
class SolveResult:
    status: str                      # "Optimal", "Réalisable (limite de temps)", "Infaisable", ...
    ok: bool
    message: str = ""
    objective: float | None = None
    best_bound: float | None = None
    gap: float | None = None
    runtime: float = 0.0
    n_variables: int = 0
    n_constraints: int = 0
    # assignment[i][t] = index du groupe ; rank[i][t] = rang du choix obtenu (1..N)
    assignment: list[list[int]] = field(default_factory=list)
    rank: list[list[int]] = field(default_factory=list)


def _clean_prefs(prefs: Sequence[Sequence[str]], index: dict[str, int]):
    """Pour chaque étudiant : liste [(rang_original, idx_groupe)] sans doublon ni choix vide/inconnu."""
    out = []
    for row in prefs:
        seen, lst = set(), []
        for k, name in enumerate(row, start=1):
            g = index.get(name)
            if g is None or g in seen:
                continue
            seen.add(g)
            lst.append((k, g))
        out.append(lst)
    return out


def solve(group_names: Sequence[str], capacities: Sequence[int], n_blocs: int,
          prefs: Sequence[Sequence[str]], weights: Sequence[float] | None = None,
          cost_function: str = "Rang au carré", time_limit: float = 120.0,
          log: Callable[[str], None] | None = None) -> SolveResult:
    log = log or (lambda s: None)
    t0 = time.time()
    n_stu, n_grp, T = len(prefs), len(group_names), int(n_blocs)
    weights = list(weights) if weights is not None else [1.0] * n_stu
    index = {g: i for i, g in enumerate(group_names)}
    clean = _clean_prefs(prefs, index)

    # --- contrôles de faisabilité évidents -----------------------------------------------
    short = [i for i, c in enumerate(clean) if len(c) < T]
    if short:
        return SolveResult("Infaisable", False,
                           f"{len(short)} étudiant(s) ont moins de {T} choix valides distincts "
                           f"(un groupe différent est nécessaire à chaque bloc).")
    if sum(capacities) < n_stu:
        return SolveResult("Infaisable", False,
                           f"Capacité totale ({sum(capacities)}) inférieure au nombre d'étudiants ({n_stu}).")

    # --- construction du modèle ----------------------------------------------------------
    pairs = [(i, k, g) for i, lst in enumerate(clean) for (k, g) in lst]       # (étudiant, rang, groupe)
    P = len(pairs)
    nvar = P * T
    log(f"Modèle : {n_stu} étudiants, {n_grp} groupes, {T} bloc(s), {P} choix valides "
        f"-> {nvar} variables binaires.")

    def var(p: int, t: int) -> int:
        return p * T + t

    cost = np.empty(nvar)
    for p, (i, k, g) in enumerate(pairs):
        c = weights[i] * rank_cost(k, cost_function)
        for t in range(T):
            cost[var(p, t)] = c

    rows, cols, vals = [], [], []
    lo, hi = [], []
    r = 0
    # (1) un groupe par étudiant et par bloc
    by_student = {}
    for p, (i, k, g) in enumerate(pairs):
        by_student.setdefault(i, []).append(p)
    for i in range(n_stu):
        for t in range(T):
            for p in by_student[i]:
                rows.append(r); cols.append(var(p, t)); vals.append(1.0)
            lo.append(1.0); hi.append(1.0); r += 1
    # (2) jamais deux fois le même groupe (une seule période par choix)
    if T > 1:
        for p in range(P):
            for t in range(T):
                rows.append(r); cols.append(var(p, t)); vals.append(1.0)
            lo.append(0.0); hi.append(1.0); r += 1
    # (3) capacités par groupe et par bloc
    by_group = {}
    for p, (i, k, g) in enumerate(pairs):
        by_group.setdefault(g, []).append(p)
    for g, plist in by_group.items():
        for t in range(T):
            for p in plist:
                rows.append(r); cols.append(var(p, t)); vals.append(1.0)
            lo.append(0.0); hi.append(float(capacities[g])); r += 1

    A = sparse.csr_matrix((vals, (rows, cols)), shape=(r, nvar))
    log(f"{r} contraintes. Lancement du solveur HiGHS (limite de temps : {time_limit:.0f} s)...")

    res = milp(c=cost, constraints=LinearConstraint(A, lo, hi), integrality=np.ones(nvar),
               bounds=Bounds(0, 1), options={"time_limit": float(time_limit), "mip_rel_gap": 0.0,
                                             "presolve": True})
    runtime = time.time() - t0
    base = dict(runtime=runtime, n_variables=nvar, n_constraints=r)
    if res.x is None:
        status = "Infaisable" if res.status == 2 else "Aucune solution"
        msg = ("Le problème est infaisable : les capacités sont insuffisantes par rapport aux choix "
               "exprimés (essayez d'augmenter les capacités, de réduire le nombre de blocs ou "
               "d'augmenter le nombre de préférences).") if res.status == 2 else (res.message or "")
        return SolveResult(status, False, msg, **base)

    x = np.round(res.x).astype(int)
    assignment = [[-1] * T for _ in range(n_stu)]
    rank = [[0] * T for _ in range(n_stu)]
    for p, (i, k, g) in enumerate(pairs):
        for t in range(T):
            if x[var(p, t)] == 1:
                assignment[i][t] = g
                rank[i][t] = k
    optimal = res.status == 0
    gap = getattr(res, "mip_gap", None)
    bound = getattr(res, "mip_dual_bound", None)
    status = "Optimal" if optimal else "Réalisable (limite de temps atteinte)"
    log(f"Statut : {status} — objectif = {res.fun:.2f} — durée = {runtime:.2f} s")
    return SolveResult(status, True, "", objective=float(res.fun), best_bound=bound, gap=gap,
                       assignment=assignment, rank=rank, **base)
