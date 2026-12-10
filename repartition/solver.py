"""Optimisation de la répartition de blocs (modèle exact, programmation linéaire en nombres entiers).

Ce module est volontairement autonome (numpy + scipy uniquement) : il est copié tel quel dans
l'archive de reproductibilité et peut être relancé sans l'application.

Modèle
------
Variables binaires  x[p, t] = 1  si l'option p = (étudiant i, rang k, groupe g) est suivie au bloc t.
Une option est soit un choix listé (rang k = 1..N), soit un groupe NON listé
par l'étudiant (rang N+1, « hors liste ») : dernier recours, en nombre minimal.

    sous         sum_{p de i} x[p, t]        = 1       (un groupe par étudiant et par bloc)
                 sum_t x[p, t]              <= 1       (jamais deux fois le même groupe)
                 sum_{p: g(p)=g} x[p, t]    <= capacité[g]   (capacité par groupe et par bloc)
                 x[p, t] = 0 si l'étudiant est « garanti » et rang(p) > garantie

Résolution lexicographique (chaque étape fige le résultat de la précédente) :
    A. minimiser le nombre d'affectations hors liste ;
    B. minimiser   sum_{p,t}  poids_i * coût(rang_p) * x[p, t].

Sans option, c'est le même modèle que celui du classeur Excel (feuilles Modèle / Contraintes), résolu
par HiGHS (scipy.optimize.milp). Pour un seul bloc c'est un problème d'affectation : l'optimum est
exact et trouvé en quelques secondes pour des centaines d'étudiants.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable, Sequence

import numpy as np
from scipy import sparse
from scipy.optimize import milp, LinearConstraint, Bounds

SOLVER_VERSION = "1.1"
COST_FUNCTIONS = ("Rang", "Rang au carré", "Exponentielle")


def rank_cost(rank: int, fn: str) -> float:
    """Coût de base d'un choix de rang `rank` (1 = premier choix ; N+1 = hors liste)."""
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
    # assignment[i][t] = index du groupe ; rank[i][t] = rang du choix obtenu (1..N, N+1 = hors liste)
    assignment: list[list[int]] = field(default_factory=list)
    rank: list[list[int]] = field(default_factory=list)
    n_off_list: int = 0              # affectations hors liste (rang N+1)
    worst_rank: int = 0              # pire rang obtenu (N+1 si hors liste)
    stages: list[str] = field(default_factory=list)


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
          log: Callable[[str], None] | None = None, *,
          guaranteed: Sequence[int] = (), guarantee_rank: int = 0) -> SolveResult:
    """Résout la répartition.

    guaranteed : indices des étudiants dont le rang est garanti <= guarantee_rank (contrainte dure).
    """
    log = log or (lambda s: None)
    t0 = time.time()
    n_stu, n_grp, T = len(prefs), len(group_names), int(n_blocs)
    weights = list(weights) if weights is not None else [1.0] * n_stu
    index = {g: i for i, g in enumerate(group_names)}
    clean = _clean_prefs(prefs, index)
    N = max((len(r) for r in prefs), default=0)
    off_rank = N + 1
    guard = set(guaranteed) if guarantee_rank > 0 else set()

    # --- options (étudiant, rang, groupe, hors_liste) -----------------------------------------
    pairs = []
    for i, lst in enumerate(clean):
        listed = {g for _, g in lst}
        for k, g in lst:
            if i in guard and k > guarantee_rank:
                continue
            pairs.append((i, k, g, False))
        if i not in guard:
            pairs.extend((i, off_rank, g, True) for g in range(n_grp) if g not in listed)
    P = len(pairs)
    nvar = P * T

    # --- contrôles de faisabilité évidents -----------------------------------------------
    count = [0] * n_stu
    for (i, _, _, _) in pairs:
        count[i] += 1
    short = [i for i in range(n_stu) if count[i] < T]
    if short:
        if guard & set(short):
            msg = (f"{len(guard & set(short))} étudiant(s) garanti(s) ont moins de {T} choix de rang "
                   f"<= {guarantee_rank} : la garantie est impossible (un groupe différent par bloc).")
        else:
            msg = f"{len(short)} étudiant(s) n'ont pas {T} groupes distincts disponibles."
        return SolveResult("Infaisable", False, msg)
    if sum(capacities) < n_stu:
        return SolveResult("Infaisable", False,
                           f"Capacité totale ({sum(capacities)}) inférieure au nombre d'étudiants ({n_stu}).")

    log(f"Modèle : {n_stu} étudiants, {n_grp} groupes, {T} bloc(s), {P} options "
        f"({sum(1 for q in pairs if q[3])} hors liste) -> {nvar} variables binaires.")

    def var(p: int, t: int) -> int:
        return p * T + t

    # --- contraintes communes ------------------------------------------------------------
    rows, cols, vals, lo, hi = [], [], [], [], []
    r = 0
    by_student, by_group = {}, {}
    for p, (i, k, g, off) in enumerate(pairs):
        by_student.setdefault(i, []).append(p)
        by_group.setdefault(g, []).append(p)
    for i in range(n_stu):                                   # (1) un groupe par étudiant et par bloc
        for t in range(T):
            for p in by_student[i]:
                rows.append(r); cols.append(var(p, t)); vals.append(1.0)
            lo.append(1.0); hi.append(1.0); r += 1
    if T > 1:                                                # (2) jamais deux fois le même groupe
        for p in range(P):
            for t in range(T):
                rows.append(r); cols.append(var(p, t)); vals.append(1.0)
            lo.append(0.0); hi.append(1.0); r += 1
    for g, plist in by_group.items():                        # (3) capacités par groupe et par bloc
        for t in range(T):
            for p in plist:
                rows.append(r); cols.append(var(p, t)); vals.append(1.0)
            lo.append(0.0); hi.append(float(capacities[g])); r += 1
    n_base = r
    A_base = sparse.csr_matrix((vals, (rows, cols)), shape=(n_base, nvar))
    lo_a, hi_a = np.array(lo), np.array(hi)
    is_off = np.array([1.0 if q[3] else 0.0 for q in pairs for _ in range(T)])
    cost = np.array([weights[q[0]] * rank_cost(q[1], cost_function)
                     for q in pairs for _ in range(T)])
    integrality = np.ones(nvar)
    base = dict(n_variables=nvar, n_constraints=n_base)
    log(f"{n_base} contraintes. Lancement du solveur HiGHS (limite de temps : {time_limit:.0f} s)...")

    def run(c, ub, extra=None, label=""):
        """Un MILP sur le modèle commun + lignes `extra` = [(matrice creuse, lo, hi)]."""
        A, l, h = [A_base], [lo_a], [hi_a]
        for (M, a, b) in extra or []:
            A.append(M); l.append(np.atleast_1d(a)); h.append(np.atleast_1d(b))
        remaining = max(1.0, float(time_limit) - (time.time() - t0))
        res = milp(c=c, constraints=LinearConstraint(sparse.vstack(A).tocsr(), np.concatenate(l),
                                                     np.concatenate(h)),
                   integrality=integrality, bounds=Bounds(np.zeros(nvar), ub),
                   options={"time_limit": remaining, "mip_rel_gap": 0.0, "presolve": True})
        if res.x is not None:
            log(f"  {label} : valeur = {res.fun:.2f}")
        return res

    def row(vec):
        return sparse.csr_matrix(vec.reshape(1, -1))

    def fail(res):
        runtime = time.time() - t0
        if res.status != 2:
            return SolveResult("Aucune solution", False, res.message or "", runtime=runtime, **base)
        if guard:
            msg = _guarantee_diagnosis(pairs, guard, guarantee_rank, capacities, group_names, T)
        else:
            msg = ("Le problème est infaisable : les capacités sont insuffisantes par rapport aux choix "
                   "exprimés (essayez d'augmenter les capacités, de réduire le nombre de blocs, "
                   "ou d'augmenter le nombre de préférences).")
        return SolveResult("Infaisable", False, msg, runtime=runtime, **base)

    ub = np.ones(nvar)
    stages, all_optimal, extra = [], True, []

    # --- étape A : minimiser le nombre d'affectations hors liste -------------------------------
    resA = run(is_off, ub, label="A (hors liste)")
    if resA.x is None:
        return fail(resA)
    all_optimal &= resA.status == 0
    n_off = int(round(resA.fun))
    stages.append(f"A : {n_off} affectation(s) hors liste (minimum)")
    if n_off == 0:
        ub[is_off > 0] = 0
    else:
        extra.append((row(is_off), 0.0, float(n_off)))

    # --- étape B : minimiser le coût pondéré ----------------------------------------------------
    resB = run(cost, ub, extra=extra, label="B (coût)")
    if resB.x is None:
        return fail(resB)
    all_optimal &= resB.status == 0
    runtime = time.time() - t0

    x = np.round(resB.x).astype(int)
    assignment = [[-1] * T for _ in range(n_stu)]
    rank = [[0] * T for _ in range(n_stu)]
    for p, (i, k, g, off) in enumerate(pairs):
        for t in range(T):
            if x[var(p, t)] == 1:
                assignment[i][t] = g
                rank[i][t] = k
    n_off_res = sum(1 for p, q in enumerate(pairs) if q[3] for t in range(T) if x[var(p, t)] == 1)
    worst = max((v for rw in rank for v in rw), default=0)
    status = "Optimal" if all_optimal else "Réalisable (limite de temps atteinte)"
    log(f"Statut : {status} — objectif = {resB.fun:.2f} — durée = {runtime:.2f} s")
    return SolveResult(status, True, "", objective=float(resB.fun),
                       best_bound=getattr(resB, "mip_dual_bound", None), gap=getattr(resB, "mip_gap", None),
                       runtime=runtime, assignment=assignment, rank=rank, n_off_list=n_off_res,
                       worst_rank=worst, stages=stages, **base)


def _guarantee_diagnosis(pairs, guard, k_max, capacities, group_names, T) -> str:
    """Message expliquant pourquoi la garantie des étudiants prioritaires est impossible."""
    msg = (f"Impossible de garantir à tous les étudiants prioritaires un rang <= {k_max} : "
           f"leurs demandes entrent en conflit avec les capacités.")
    if T == 1:
        allowed = {}
        for (i, k, g, off) in pairs:
            if i in guard:
                allowed.setdefault(i, set()).add(g)
        forced = {}
        for gs in allowed.values():
            if len(gs) == 1:
                (g,) = gs
                forced[g] = forced.get(g, 0) + 1
        over = [f"{group_names[g]} ({n} étudiants prioritaires pour {capacities[g]} places)"
                for g, n in forced.items() if n > capacities[g]]
        if over:
            msg += " Groupes surdemandés : " + ", ".join(over) + "."
    return msg + (" Augmentez le rang garanti, retirez des étudiants de la liste ou augmentez des "
                  "capacités.")
