"""Statistiques des résultats et des préférences."""
from __future__ import annotations

from collections import Counter

import numpy as np
import pandas as pd

from .pipeline import RunData


def compute(run: RunData) -> dict:
    cfg, T, N = run.cfg, run.cfg.n_blocs, run.cfg.n_prefs
    lt = run.long_table()
    n_assign = len(lt)
    names = cfg.group_names

    def share(mask) -> float:
        return float(mask.sum()) / n_assign if n_assign else 0.0

    top3 = min(3, N)
    top5 = min(5, N)
    Nd = N + 1 if (lt["rang"] > N).any() else N      # le rang N+1 = « hors liste » (si présent)
    rank_counts = [int((lt["rang"] == k).sum()) for k in range(1, Nd + 1)]
    kpi = {
        "n_students": run.n, "n_blocs": T, "n_assignments": n_assign,
        "mean_rank": float(lt["rang"].mean()), "worst_rank": int(lt["rang"].max()),
        "mean_score": float(lt["score"].mean()),
        "pct_top1": share(lt["rang"] == 1), "pct_top3": share(lt["rang"] <= top3),
        "pct_top5": share(lt["rang"] <= top5), "top3": top3, "top5": top5,
        "n_top1": int((lt["rang"] == 1).sum()),
        "objective": run.result.objective, "runtime": run.result.runtime,
        "status": run.result.status, "gap": run.result.gap,
        "n_priority": len(run.priorities.weights),
        "n_off_list": int((lt["rang"] > N).sum()),
    }

    # --- distribution des rangs : tous / prioritaires / autres -----------------------------------
    dist = pd.DataFrame({"rang": range(1, Nd + 1), "tous": rank_counts})
    for label, flag in (("prioritaires", True), ("autres", False)):
        sub = lt[lt["prioritaire"] == flag]
        dist[label] = [int((sub["rang"] == k).sum()) for k in range(1, Nd + 1)]
    prio = {}
    for label, flag in (("Prioritaires", True), ("Autres étudiants", False)):
        sub = lt[lt["prioritaire"] == flag]
        if len(sub):
            prio[label] = {"n_students": int(sub["id"].nunique()), "mean_rank": float(sub["rang"].mean()),
                           "pct_top1": float((sub["rang"] == 1).mean()),
                           "pct_top3": float((sub["rang"] <= top3).mean())}

    # --- par groupe ---------------------------------------------------------------------------
    first_choice = Counter(s.prefs[0] for s in run.students if s.prefs and s.prefs[0])
    cited = Counter(g for s in run.students for g in set(p for p in s.prefs if p))
    points = Counter()
    for s in run.students:
        for k, g in enumerate(s.prefs, start=1):
            if g:
                points[g] += N + 1 - k
    rows = []
    for gi, g in enumerate(names):
        sub = lt[lt["groupe"] == g]
        per_bloc = [int((sub["bloc"] == t + 1).sum()) for t in range(T)]
        cap = cfg.capacities[gi]
        got_first = int((sub["rang"] == 1).sum())
        rows.append({
            "groupe": g, "capacite": cap, **{f"bloc_{t + 1}": per_bloc[t] for t in range(T)},
            "affectes_total": len(sub), "remplissage": len(sub) / (cap * T) if cap else 0.0,
            "rang_moyen": float(sub["rang"].mean()) if len(sub) else np.nan,
            "premiers_choix_demandes": first_choice.get(g, 0),
            "premiers_choix_obtenus": got_first,
            "cites": cited.get(g, 0),
            "popularite": 100.0 * points.get(g, 0) / (run.n * N) if run.n else 0.0,
            "demande_par_place": first_choice.get(g, 0) / cap if cap else np.nan,
        })
    groups = pd.DataFrame(rows)

    # --- par étudiant --------------------------------------------------------------------------
    stu = run.student_table()
    return {"kpi": kpi, "dist": dist, "priority": prio, "groups": groups, "students": stu,
            "long": lt}
