"""Optimisation de la répartition de blocs (modèle exact, programmation linéaire en nombres entiers).

Ce module est volontairement autonome (numpy + highspy uniquement) : il est copié tel quel dans
l'archive de reproductibilité et peut être relancé sans l'application.

Modèle
------
Variables binaires  x[p, t] = 1  si l'option p = (étudiant i, rang k, groupe g) est suivie au bloc t.
Une option est soit un choix listé (rang k = 1..N), soit un groupe NON listé par l'étudiant
(rang N+1, « hors liste ») : dernier recours, en nombre minimal.

    sous         sum_{p de i} x[p, t]        = 1       (un groupe par étudiant et par bloc)
                 sum_t x[p, t]              <= 1       (jamais deux fois le même groupe)
                 sum_{p: g(p)=g} x[p, t]    <= capacité[g]   (capacité par groupe et par bloc)
                 x[p, t] = 0 si l'étudiant est « garanti » et rang(p) > garantie

Résolution
----------
    1. Modèle « choix listés seulement » : minimiser  sum_{p,t} poids_i * coût(rang_p) * x[p, t].
       S'il a une solution, c'est le résultat (aucune affectation hors liste n'est nécessaire).
    2. Sinon seulement, modèle élargi aux options hors liste, en deux étapes :
       A. minimiser le nombre d'affectations hors liste ;
       B. ce nombre étant figé, minimiser le coût pondéré.
    3. Départage (reproductibilité) : à coût optimal figé, minimiser un critère secondaire fixe
       sum_{p,t} r[p, t] * x[p, t], où r est tiré par hachage de (identifiant de l'étudiant, groupe, bloc).
       Parmi toutes les répartitions de coût optimal, la même est ainsi retenue à chaque relance,
       quel que soit l'ordre des lignes du fichier.

Le cas 1 est le modèle du classeur Excel (feuilles Modèle / Contraintes), résolu par HiGHS
(appelé directement par son interface Python, highspy). Pour un seul bloc c'est un problème d'affectation : l'optimum est exact et
trouvé en quelques secondes pour des centaines d'étudiants.
"""
from __future__ import annotations

import hashlib
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, NamedTuple, Sequence

import highspy
import numpy as np

SOLVER_VERSION = "1.5"
COST_FUNCTIONS = ("Rang", "Rang au carré", "Exponentielle")
CANCELLED = "Annulé"                # statut d'un calcul interrompu par l'utilisateur
TIE_BREAK_MAX = 4096                # poids de départage dans [1, TIE_BREAK_MAX]
COST_TOLERANCE = 1e-6               # marge relative sur le coût optimal figé lors du départage...
TIE_BREAK_MARGIN = 0.5              # ...plafonnée : les coûts sont entiers, une solution plus chère l'est d'au moins 1


def rank_cost(rank: int, fn: str) -> float:
    """Coût de base d'un choix de rang `rank` (1 = premier choix ; N+1 = hors liste)."""
    if fn == "Rang":
        return float(rank)
    if fn == "Rang au carré":
        return float(rank) ** 2
    if fn == "Exponentielle":
        return float(2 ** (rank - 1))
    raise ValueError(f"Fonction de coût inconnue : {fn}")


class Option(NamedTuple):
    """Une affectation possible : l'étudiant `student` dans le groupe `group`, de rang `rank`."""
    student: int
    rank: int
    group: int
    off_list: bool = False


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
    off_list: list[tuple[int, int]] = field(default_factory=list)    # (étudiant, bloc) hors liste
    worst_rank: int = 0              # pire rang obtenu (N+1 si hors liste)
    stages: list[str] = field(default_factory=list)
    # Départage : "Optimal" (affectation reproductible), "Non prouvé" (limite de temps pendant le départage),
    # "Ignoré" (pas de temps pour le départage) ou "" (départage désactivé)
    tie_break: str = ""


def _clean_prefs(prefs: Sequence[Sequence[str]], index: dict[str, int]) -> list[list[tuple[int, int]]]:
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


def _options(clean: list[list[tuple[int, int]]], n_groups: int, off_rank: int, guard: set[int],
             guarantee_rank: int, with_off_list: bool) -> list[Option]:
    """Options de chaque étudiant ; un étudiant garanti n'a que ses choix de rang <= guarantee_rank."""
    out: list[Option] = []
    for i, lst in enumerate(clean):
        if i in guard:
            out.extend(Option(i, k, g) for k, g in lst if k <= guarantee_rank)
            continue
        out.extend(Option(i, k, g) for k, g in lst)
        if with_off_list:
            listed = {g for _, g in lst}
            out.extend(Option(i, off_rank, g, True) for g in range(n_groups) if g not in listed)
    return out


def _count_per_student(options: Sequence[Option], n_students: int) -> list[int]:
    count = [0] * n_students
    for o in options:
        count[o.student] += 1
    return count


def tie_break_weight(student_key: str, group_name: str, bloc: int) -> int:
    """Poids de départage, entier dans [1, TIE_BREAK_MAX], fixé par hachage : indépendant de l'ordre du fichier."""
    h = hashlib.sha256(f"{student_key}\x1f{group_name}\x1f{bloc}".encode("utf-8")).digest()
    return int.from_bytes(h[:4], "big") % TIE_BREAK_MAX + 1


class Row(NamedTuple):
    """Contrainte supplémentaire  lo <= coef . x <= hi  (coef : vecteur dense sur les variables)."""
    coef: np.ndarray
    lo: float
    hi: float


class Cancel:
    """Demande d'arrêt du calcul, utilisable depuis un autre fil que celui du solveur.

    `request()` arrête la résolution en cours (HiGHS s'interrompt en une fraction de seconde) et
    empêche les suivantes de démarrer.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._requested = False
        self._highs: "highspy.Highs | None" = None

    @property
    def requested(self) -> bool:
        return self._requested

    def request(self) -> None:
        with self._lock:
            self._requested = True
            if self._highs is not None:
                self._highs.cancelSolve()

    def _attach(self, h: "highspy.Highs | None") -> None:
        with self._lock:
            self._highs = h
            if h is not None and self._requested:
                h.cancelSolve()


@dataclass
class _Solution:
    """Issue d'une résolution : `x` vaut None s'il n'y a pas de solution réalisable."""
    x: np.ndarray | None
    objective: float | None = None
    optimal: bool = False            # optimalité prouvée
    infeasible: bool = False         # preuve qu'aucune solution n'existe
    bound: float | None = None
    gap: float | None = None


class _Model:
    """Contraintes (1) à (3) pour un jeu d'options, et résolutions MILP (HiGHS) sur ces contraintes.

    Chaque variable x[p, t] a un coefficient 1 dans exactement une ligne de chaque famille de
    contraintes : la matrice est donc décrite par colonnes, par un tableau `_rows[j, b]` donnant la
    ligne de la variable j dans la famille b.
    """

    def __init__(self, options: Sequence[Option], n_students: int, capacities: Sequence[int], n_blocs: int):
        self.options, self.T = list(options), n_blocs
        self.n_students = n_students
        T, P = n_blocs, len(self.options)
        self.nvar = P * T
        stu = np.array([o.student for o in self.options], dtype=np.int64)
        grp = np.array([o.group for o in self.options], dtype=np.int64)
        families, lo, hi = [], [], []
        self.n_rows = 0

        def add(local_rows: np.ndarray, n_rows: int, low, high):
            """Famille de contraintes : la variable j est dans la ligne local_rows[j] de la famille."""
            families.append(local_rows.reshape(-1) + self.n_rows)
            self.n_rows += n_rows
            lo.append(np.broadcast_to(np.asarray(low, dtype=float), (n_rows,)))
            hi.append(np.broadcast_to(np.asarray(high, dtype=float), (n_rows,)))

        t_idx = np.arange(T)
        add(stu[:, None] * T + t_idx, n_students * T, 1.0, 1.0)            # (1) un groupe par étudiant et bloc
        if T > 1:
            add(np.repeat(np.arange(P)[:, None], T, axis=1), P, 0.0, 1.0)  # (2) jamais deux fois le même groupe
        add(grp[:, None] * T + t_idx, len(capacities) * T, 0.0,            # (3) capacités par groupe et bloc
            np.repeat(np.asarray(capacities, dtype=float), T))
        self._rows = np.stack(families, axis=1)                             # (nvar, nombre de familles)
        self.lo, self.hi = np.concatenate(lo), np.concatenate(hi)
        self.is_off = np.repeat(np.array([float(o.off_list) for o in self.options]), T)

    def cost(self, weights: Sequence[float], cost_function: str) -> np.ndarray:
        return np.repeat(np.array([weights[o.student] * rank_cost(o.rank, cost_function)
                                   for o in self.options]), self.T)

    def tie_break(self, student_keys: Sequence[str], group_names: Sequence[str]) -> np.ndarray:
        """Vecteur de départage r[p, t] (voir `tie_break_weight`)."""
        return np.array([float(tie_break_weight(student_keys[o.student], group_names[o.group], t))
                         for o in self.options for t in range(self.T)])

    def _lp(self, c: np.ndarray, extra: Sequence[Row]) -> "highspy.HighsLp":
        # matrice par colonnes : lignes de base (coefficient 1) puis lignes supplémentaires (coefficients denses)
        rows = [self._rows]
        vals = [np.ones(self._rows.shape, dtype=float)]
        lo, hi = [self.lo], [self.hi]
        for k, r in enumerate(extra):
            rows.append(np.where(r.coef != 0, self.n_rows + k, -1)[:, None])
            vals.append(np.asarray(r.coef, dtype=float)[:, None])
            lo.append(np.array([r.lo]))
            hi.append(np.array([r.hi]))
        R, V = np.concatenate(rows, axis=1), np.concatenate(vals, axis=1)
        mask = R >= 0
        lo_all, hi_all = np.concatenate(lo), np.concatenate(hi)
        lp = highspy.HighsLp()
        lp.num_col_, lp.num_row_ = self.nvar, len(lo_all)
        lp.col_cost_ = np.asarray(c, dtype=float)
        lp.col_lower_, lp.col_upper_ = np.zeros(self.nvar), np.ones(self.nvar)
        lp.row_lower_, lp.row_upper_ = lo_all, hi_all
        lp.a_matrix_.format_ = highspy.MatrixFormat.kColwise
        lp.a_matrix_.start_ = np.concatenate([[0], np.cumsum(mask.sum(axis=1))])
        lp.a_matrix_.index_ = R[mask]                       # aplatissement ligne par ligne = variable par variable
        lp.a_matrix_.value_ = V[mask]
        lp.integrality_ = [highspy.HighsVarType.kInteger] * self.nvar
        return lp

    def solve(self, c: np.ndarray, time_limit: float, extra: Sequence[Row] = (),
              cancel: Cancel | None = None) -> _Solution:
        """Minimise c.x sous les contraintes (1)-(3) et les lignes supplémentaires `extra`."""
        h = highspy.Highs()
        h.setOptionValue("output_flag", False)
        h.setOptionValue("time_limit", float(time_limit))
        h.setOptionValue("mip_rel_gap", 0.0)
        h.passModel(self._lp(c, extra))
        if cancel is None:
            h.run()
        else:
            h.HandleUserInterrupt = True               # sans cela cancelSolve() est ignoré
            cancel._attach(h)
            try:
                h.run()
            finally:
                cancel._attach(None)
        status, info = h.getModelStatus(), h.getInfo()
        if info.primal_solution_status != highspy.SolutionStatus.kSolutionStatusFeasible:
            return _Solution(None, infeasible=status == highspy.HighsModelStatus.kInfeasible)
        return _Solution(np.array(h.getSolution().col_value), float(info.objective_function_value),
                         optimal=status == highspy.HighsModelStatus.kOptimal,
                         bound=float(info.mip_dual_bound), gap=float(info.mip_gap))

    def decode(self, x: np.ndarray) -> tuple[list[list[int]], list[list[int]], list[tuple[int, int]]]:
        """Solution -> (assignment[i][t], rank[i][t], [(étudiant, bloc) hors liste])."""
        assignment = [[-1] * self.T for _ in range(self.n_students)]
        rank = [[0] * self.T for _ in range(self.n_students)]
        off = []
        for j in np.flatnonzero(np.round(x) == 1):
            o, t = self.options[j // self.T], int(j % self.T)
            assignment[o.student][t] = o.group
            rank[o.student][t] = o.rank
            if o.off_list:
                off.append((o.student, t))
        return assignment, rank, sorted(off)


def solve(group_names: Sequence[str], capacities: Sequence[int], n_blocs: int,
          prefs: Sequence[Sequence[str]], weights: Sequence[float] | None = None,
          cost_function: str = "Rang au carré", time_limit: float = 120.0,
          log: Callable[[str], None] | None = None, *,
          guaranteed: Sequence[int] = (), guarantee_rank: int = 0,
          cancel: Cancel | None = None, tie_break: bool = True,
          student_keys: Sequence[str] | None = None) -> SolveResult:
    """Résout la répartition.

    weights      : poids par étudiant (1 par défaut) ; le coût de ses choix est multiplié par ce poids.
                   L'application n'expose pas ce réglage (les priorités y sont une garantie, pas un poids).
    guaranteed   : indices des étudiants dont le rang est garanti <= guarantee_rank (contrainte dure).
    cancel       : permet d'interrompre le calcul depuis un autre fil ; le statut est alors « Annulé ».
    tie_break    : départage déterministe entre les répartitions de coût optimal (étape 3).
    student_keys : identifiants stables des étudiants pour le départage (par défaut : leur rang dans la
                   liste, et le départage dépend alors de l'ordre des lignes).
    """
    log = log or (lambda s: None)
    t0 = time.time()
    n_stu, n_grp, T = len(prefs), len(group_names), int(n_blocs)
    weights = list(weights) if weights is not None else [1.0] * n_stu
    keys = [str(k) for k in student_keys] if student_keys is not None else [str(i) for i in range(n_stu)]
    if len(keys) != n_stu:
        raise ValueError("student_keys doit avoir un identifiant par étudiant.")
    clean = _clean_prefs(prefs, {g: i for i, g in enumerate(group_names)})
    off_rank = max((len(r) for r in prefs), default=0) + 1
    guard = set(guaranteed) if guarantee_rank > 0 else set()

    def options(with_off_list: bool) -> list[Option]:
        return _options(clean, n_grp, off_rank, guard, guarantee_rank, with_off_list)

    def cancelled() -> bool:
        return cancel is not None and cancel.requested

    def remaining() -> float:
        return float(time_limit) - (time.time() - t0)

    def failure(status: str, message: str, model: _Model | None = None) -> SolveResult:
        return SolveResult(status, False, message, runtime=time.time() - t0,
                           n_variables=model.nvar if model else 0, n_constraints=model.n_rows if model else 0)

    def timeout(model: _Model) -> SolveResult:
        if cancel is not None and cancel.requested:
            return failure(CANCELLED, "Calcul annulé.", model)
        return failure("Aucune solution", "Limite de temps atteinte avant d'obtenir une solution : "
                                          "augmentez la limite de temps du solveur.", model)

    def success(model: _Model, c: np.ndarray, res: _Solution, extra: list[Row], stages: list[str],
                optimal: bool) -> SolveResult:
        """Résultat final ; applique d'abord le départage (étape 3) si le coût optimal est prouvé."""
        assert res.x is not None and res.objective is not None
        tb = ""
        if tie_break and optimal:
            # Une marge purement relative dépasserait 1 dès que C* >= 1e6 (coût « Exponentielle », nombreuses
            # préférences) et laisserait le départage retenir une affectation de coût C* + 1 étiquetée optimale.
            margin = min(TIE_BREAK_MARGIN, COST_TOLERANCE * max(1.0, abs(res.objective)))
            bound = Row(c, -np.inf, res.objective + margin)
            if remaining() <= 0:
                tb = "Ignoré"
                log("Départage ignoré : limite de temps atteinte.")
            else:
                res_c = model.solve(model.tie_break(keys, group_names), remaining(), extra + [bound], cancel=cancel)
                if cancelled():
                    return timeout(model)
                if res_c.x is None:
                    tb = "Ignoré"
                    log("Départage ignoré : aucune solution dans le temps imparti (le coût reste optimal).")
                else:
                    # l'objectif rapporté est celui de l'affectation retournée, jamais une valeur supposée
                    res = _Solution(res_c.x, float(c @ res_c.x), True, bound=res.bound, gap=res.gap)
                    tb = "Optimal" if res_c.optimal else "Non prouvé"
                    stages = stages + ["Départage : affectation reproductible"
                                       if res_c.optimal else "Départage : non prouvé (limite de temps)"]
                    log("Départage : affectation reproductible." if res_c.optimal
                        else "Départage interrompu par la limite de temps : l'affectation peut varier.")
        assert res.x is not None
        assignment, rank, off = model.decode(res.x)
        status = "Optimal" if optimal else "Réalisable (limite de temps atteinte)"
        runtime = time.time() - t0
        log(f"Statut : {status} — objectif = {res.objective:.2f} — durée = {runtime:.2f} s")
        return SolveResult(status, True, "", objective=res.objective, best_bound=res.bound, gap=res.gap,
                           runtime=runtime, n_variables=model.nvar, n_constraints=model.n_rows,
                           assignment=assignment, rank=rank, n_off_list=len(off), off_list=off,
                           worst_rank=max((v for row in rank for v in row), default=0), stages=stages,
                           tie_break=tb)

    # --- contrôles de faisabilité évidents -----------------------------------------------
    if sum(capacities) < n_stu:
        return failure("Infaisable",
                       f"Capacité totale ({sum(capacities)}) inférieure au nombre d'étudiants ({n_stu}).")
    full = options(with_off_list=True)
    short = {i for i, n in enumerate(_count_per_student(full, n_stu)) if n < T}
    if short & guard:
        return failure("Infaisable",
                       f"{len(short & guard)} étudiant(s) garanti(s) ont moins de {T} choix de rang "
                       f"<= {guarantee_rank} : la garantie est impossible (un groupe différent par bloc).")
    if short:
        return failure("Infaisable", f"{len(short)} étudiant(s) n'ont pas {T} groupes distincts disponibles.")
    log(f"Modèle : {n_stu} étudiants, {n_grp} groupes, {T} bloc(s).")

    # --- 1. choix listés seulement ----------------------------------------------------------
    listed = options(with_off_list=False)
    if min(_count_per_student(listed, n_stu), default=0) >= T:
        model = _Model(listed, n_stu, capacities, T)
        log(f"Choix listés : {model.nvar} variables binaires, {model.n_rows} contraintes. "
            f"Lancement du solveur HiGHS (limite de temps : {time_limit:.0f} s)...")
        c = model.cost(weights, cost_function)
        res = model.solve(c, remaining(), cancel=cancel)
        if cancelled():
            return timeout(model)
        if res.x is not None:
            log("Tous les étudiants sont placés dans un de leurs choix.")
            return success(model, c, res, [], ["Tous les étudiants placés dans leurs choix"], res.optimal)
        if not res.infeasible:
            return timeout(model)
        log("Impossible de placer tous les étudiants dans leurs choix : recours aux groupes hors liste.")
    else:
        log("Certains étudiants ont moins de choix valides que de blocs : recours aux groupes hors liste.")

    # --- 2. modèle élargi aux groupes hors liste -------------------------------------------
    model = _Model(full, n_stu, capacities, T)
    log(f"Avec groupes hors liste : {model.nvar} variables binaires, {model.n_rows} contraintes.")
    if remaining() <= 0:
        return timeout(model)
    res_a = model.solve(model.is_off, remaining(), cancel=cancel)  # A : le moins possible hors liste
    if cancelled():
        return timeout(model)
    if res_a.x is None:
        if not res_a.infeasible:
            return timeout(model)
        if guard:
            return failure("Infaisable", _guarantee_diagnosis(full, guard, guarantee_rank, capacities,
                                                              group_names, T), model)
        return failure("Infaisable", "Aucune répartition ne respecte les capacités avec un groupe différent à "
                                     "chaque bloc : augmentez des capacités ou réduisez le nombre de blocs.", model)
    n_off = int(round(res_a.objective or 0.0))
    log(f"  A : {n_off} affectation(s) hors liste au minimum.")
    if remaining() <= 0:
        return timeout(model)
    off_bound = [Row(model.is_off, 0.0, float(n_off))]
    c = model.cost(weights, cost_function)
    res_b = model.solve(c, remaining(), off_bound, cancel=cancel)                   # B : coût
    if res_b.x is None or cancelled():
        return timeout(model)
    return success(model, c, res_b, off_bound,
                   [f"A : {n_off} affectation(s) hors liste (minimum)", "B : coût minimal"],
                   res_a.optimal and res_b.optimal)


def _guarantee_diagnosis(options: Sequence[Option], guard: set[int], k_max: int, capacities: Sequence[int],
                         group_names: Sequence[str], n_blocs: int) -> str:
    """Message expliquant pourquoi la garantie des étudiants prioritaires est impossible."""
    msg = (f"Impossible de garantir à tous les étudiants prioritaires un rang <= {k_max} : "
           f"leurs demandes entrent en conflit avec les capacités.")
    if n_blocs == 1:
        allowed: dict[int, set[int]] = {}
        for o in options:
            if o.student in guard:
                allowed.setdefault(o.student, set()).add(o.group)
        forced: dict[int, int] = {}
        for groups in allowed.values():
            if len(groups) == 1:
                (g,) = groups
                forced[g] = forced.get(g, 0) + 1
        over = [f"{group_names[g]} ({n} étudiants prioritaires pour {capacities[g]} places)"
                for g, n in forced.items() if n > capacities[g]]
        if over:
            msg += " Groupes surdemandés : " + ", ".join(over) + "."
    return msg + (" Augmentez le rang garanti, retirez des étudiants de la liste ou augmentez des "
                  "capacités.")
