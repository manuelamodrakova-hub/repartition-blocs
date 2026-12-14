"""Rapport PDF de synthèse (A4 portrait, matplotlib uniquement)."""
from __future__ import annotations

import textwrap
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
matplotlib.rcParams["text.parse_math"] = False      # un « $ » dans un nom de groupe ou un titre n'est pas une formule
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402

from . import stats  # noqa: E402
from .pipeline import RunData  # noqa: E402

BLUE, ORANGE, GREY = "#257de0", "#f47230", "#9c9c9c"
INK, INK2, GRID = "#191919", "#666666", "#e3e3e3"
A4 = (8.27, 11.69)
FOOTER = "Répartition de blocs — page {i}/{n}"


def _wrap(s, w: int = 26) -> str:
    return "\n".join(textwrap.wrap(str(s), w)) or str(s)


def _page(title: str, subtitle: str = "") -> Figure:
    fig = plt.figure(figsize=A4, facecolor="white")
    fig.text(0.07, 0.955, title, fontsize=17, fontweight="bold", color=INK, va="center")
    if subtitle:
        fig.text(0.07, 0.928, subtitle, fontsize=9.5, color=INK2, va="center")
    return fig


def _style(ax, grid_axis="y"):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#bbbbbb")
        ax.spines[s].set_linewidth(0.6)
    ax.tick_params(colors=INK2, labelsize=8, width=0.5, length=3)
    ax.grid(axis=grid_axis, color=GRID, linewidth=0.5)
    ax.set_axisbelow(True)
    ax.xaxis.label.set_color(INK2)
    ax.yaxis.label.set_color(INK2)
    ax.xaxis.label.set_size(8.5)
    ax.yaxis.label.set_size(8.5)


def _ax_title(ax, text, pad=10):
    ax.set_title(text, loc="left", fontsize=10.5, color=INK, fontweight="bold", pad=pad)


def _legend(ax, **kw):
    ax.legend(frameon=False, fontsize=8, labelcolor=INK2, **kw)


def _table(fig, rect, header, rows, col_w=None, fs=8.5, align=None):
    """Tableau texte simple dans le rectangle `rect` (fraction de figure)."""
    ax = fig.add_axes(tuple(rect))
    ax.axis("off")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    nc = len(header)
    col_w = col_w or [1 / nc] * nc
    xs = np.concatenate([[0], np.cumsum(col_w)])
    align = align or ["left"] + ["right"] * (nc - 1)
    hl = max(str(c).count("\n") + 1 for c in header)
    nl = [max(str(c).count("\n") + 1 for c in r) for r in rows]
    units = (hl + 0.6) + sum(n + 0.45 for n in nl)
    u = min(1.0 / units, 0.0175 / rect[3])
    state = {"y": 1.0}

    def put(row, bold):
        for j, c in enumerate(row):
            x = xs[j] + 0.005 if align[j] == "left" else xs[j + 1] - 0.005
            ax.text(x, state["y"], str(c), ha=align[j], va="top", fontsize=fs, color=INK,
                    fontweight="bold" if bold else "normal", linespacing=1.15)

    put(header, True)
    state["y"] -= (hl + 0.3) * u
    ax.plot([0, 1], [state["y"] + 0.1 * u] * 2, color="#999999", lw=0.7)
    state["y"] -= 0.3 * u
    for r, n in zip(rows, nl):
        put(r, False)
        state["y"] -= (n + 0.45) * u
        ax.plot([0, 1], [state["y"] + 0.2 * u] * 2, color=GRID, lw=0.4)
    return ax


def _fmt(x, d=1):
    return f"{x:.{d}f}".replace(".", ",")


def _pct(x, d=1):
    return _fmt(100 * x, d) + " %"


# ------------------------------------------------------------------------------------------------
def _page_summary(run: RunData, st: stats.Stats) -> Figure:
    cfg, k, res = run.cfg, st["kpi"], run.result
    try:
        date = datetime.fromisoformat(run.started).strftime("%d.%m.%Y %H:%M")
    except ValueError:
        date = run.started or "—"
    fig = _page(cfg.title or "Répartition de blocs", f"Rapport de synthèse — optimisation du {date}")

    blocs = "\n".join(cfg.bloc_title(t) for t in range(cfg.n_blocs))
    if run.priorities.students:
        prio = f"{len(run.priorities.students)} (rang garanti ≤ {run.priorities.guarantee_rank})"
    else:
        prio = "aucun"
    rows = [["Étudiants", str(run.n)], ["Groupes", f"{len(cfg.groups)} (capacité totale {sum(cfg.capacities)})"],
            ["Blocs", blocs], ["Préférences par étudiant", str(cfg.n_prefs)],
            ["Fonction de coût", cfg.cost_function], ["Étudiants prioritaires", prio],
            ["Fichier source", Path(run.source_file).name if run.source_file else "—"]]
    nb = cfg.n_blocs
    h1 = 0.19 + 0.012 * max(nb - 1, 0)
    fig.text(0.07, 0.895, "Paramètres", fontsize=12, fontweight="bold", color=INK)
    _table(fig, [0.07, 0.88 - h1, 0.86, h1], ["Paramètre", "Valeur"], rows, [0.35, 0.65], align=["left", "left"])

    srows = [["Statut", res.status],
             ["Valeur de l'objectif", _fmt(res.objective, 2) if res.objective is not None else "—"],
             ["Temps de calcul", _fmt(res.runtime, 2) + " s"], ["Variables", f"{res.n_variables:,}".replace(",", " ")],
             ["Contraintes", f"{res.n_constraints:,}".replace(",", " ")]]
    if res.gap is not None:
        srows.append(["Écart d'optimalité (gap)", _pct(res.gap, 2)])
    ytop = 0.88 - h1 - 0.04
    fig.text(0.07, ytop, "Solveur", fontsize=12, fontweight="bold", color=INK)
    _table(fig, [0.07, ytop - 0.03 - 0.12, 0.86, 0.12], ["Information", "Valeur"], srows, [0.35, 0.65],
           align=["left", "left"])

    ytop = ytop - 0.03 - 0.12 - 0.04
    fig.text(0.07, ytop, "Indicateurs clés", fontsize=12, fontweight="bold", color=INK)
    kp = [("Premier choix", k["pct_top1"] * 100), (f"Top {k['top3']}", k["pct_top3"] * 100),
          (f"Top {k['top5']}", k["pct_top5"] * 100)]
    ax = fig.add_axes((0.2, ytop - 0.03 - 0.14, 0.68, 0.14))
    ax.barh(range(3), [v for _, v in kp], color=BLUE, height=0.45)
    ax.barh(range(3), [100 - v for _, v in kp], left=[v for _, v in kp], color="#eeeeee", height=0.45)
    for i, (_, v) in enumerate(kp):
        ax.text(101, i, _fmt(v) + " %", va="center", fontsize=9, color=INK)
    ax.set_yticks(range(3), [a for a, _ in kp])
    ax.set_xlim(0, 112)
    ax.invert_yaxis()
    ax.set_xticks([0, 25, 50, 75, 100])
    _style(ax, "x")
    ax.set_xlabel("Part des affectations (%)")
    krows = [["Rang moyen", _fmt(k["mean_rank"], 2)], ["Pire rang obtenu", str(k["worst_rank"])],
             ["Score de satisfaction moyen (0–100)", _fmt(k["mean_score"], 1)],
             ["Affectations (étudiants × blocs)", str(k["n_assignments"])]]
    _table(fig, [0.07, 0.06, 0.86, 0.1], ["Indicateur", "Valeur"], krows, [0.65, 0.35])
    return fig


def _page_ranks(run: RunData, st: stats.Stats) -> Figure:
    d = st["dist"]
    N = run.cfg.n_prefs
    fig = _page("Distribution des rangs", "Rang du choix obtenu (1 = premier choix), toutes affectations")
    prio = "Prioritaires" in st["priority"] and "Autres étudiants" in st["priority"]
    ax = fig.add_axes((0.1, 0.60 if prio else 0.50, 0.85, 0.28 if prio else 0.36))
    ranks = d["rang"].to_numpy()
    ax.bar(ranks, d["tous"], color=BLUE, width=0.6)
    if N <= 12:
        for r, v in zip(ranks, d["tous"]):
            ax.text(r, v, str(v), ha="center", va="bottom", fontsize=8, color=INK)
    ax.set_xticks(ranks)
    ax.set_xlabel("Rang du choix obtenu")
    ax.set_ylabel("Nombre d'affectations")
    ax.margins(y=0.12)
    _style(ax)
    _ax_title(ax, "Affectations par rang")
    tot = max(int(d["tous"].sum()), 1)
    if prio:
        ax2 = fig.add_axes((0.1, 0.31, 0.85, 0.20))
        w = 0.38
        for off, col, lab, lbl in ((-w / 2, ORANGE, "prioritaires", "Prioritaires"),
                                   (w / 2, BLUE, "autres", "Autres étudiants")):
            tt = max(int(d[lab].sum()), 1)
            ax2.bar(ranks + off, 100 * d[lab] / tt, width=w, color=col, label=lbl)
        ax2.set_xticks(ranks)
        ax2.set_xlabel("Rang du choix obtenu")
        ax2.set_ylabel("Part des affectations (%)")
        _style(ax2)
        _legend(ax2)
        _ax_title(ax2, "Prioritaires et autres étudiants (en %)")
        tab_rect = [0.07, 0.06, 0.86, 0.17]
    else:
        tab_rect = [0.07, 0.12, 0.86, 0.25]
    cum = 0
    rows = []
    for r, v in zip(ranks, d["tous"]):
        cum += v
        rows.append([str(r), str(v), _pct(v / tot), _pct(cum / tot)])
    rows = rows[:10]
    _table(fig, tab_rect, ["Rang", "Affectations", "Part", "Part cumulée"], rows, [0.2, 0.27, 0.25, 0.28],
           fs=8 if len(rows) > 6 else 8.5)
    return fig


def _page_groups(run: RunData, st: stats.Stats) -> Figure:
    g = st["groups"].copy()
    T = run.cfg.n_blocs
    fig = _page("Groupes : remplissage et rangs", "Remplissage par bloc (affectés / capacité) et rang moyen obtenu")
    blocc = [f"bloc_{t + 1}" for t in range(T)]
    g["max"] = g[blocc].max(axis=1) / g["capacite"]
    g["mean"] = g[blocc].mean(axis=1) / g["capacite"]
    g = g.sort_values("mean", ascending=False).reset_index(drop=True)
    n = len(g)
    y = np.arange(n)
    ax = fig.add_axes((0.34, 0.50, 0.6, 0.35))
    h = 0.38
    ax.barh(y - h / 2, 100 * g["max"], height=h, color=BLUE, label="Remplissage maximal (sur les blocs)")
    ax.barh(y + h / 2, 100 * g["mean"], height=h, color=ORANGE, label="Remplissage moyen")
    ax.set_yticks(y, [_wrap(x) for x in g["groupe"]], fontsize=7.5)
    ax.invert_yaxis()
    ax.set_xlim(0, 105)
    ax.set_xlabel("Remplissage (% de la capacité)")
    _style(ax, "x")
    _legend(ax, loc="lower center", bbox_to_anchor=(0.45, 1.0), ncol=2)
    _ax_title(ax, "Remplissage par groupe", pad=24)
    g2 = g.sort_values("rang_moyen", ascending=False).reset_index(drop=True)
    ax2 = fig.add_axes((0.34, 0.095, 0.6, 0.275))
    ax2.barh(np.arange(n), g2["rang_moyen"], height=0.5, color=BLUE)
    mr = st["kpi"]["mean_rank"]
    ax2.axvline(mr, color=ORANGE, lw=1, ls="--", label=f"Rang moyen global ({_fmt(mr, 2)})")
    ax2.set_yticks(np.arange(n), [_wrap(x) for x in g2["groupe"]], fontsize=7.5)
    ax2.invert_yaxis()
    if n <= 12:
        for i, v in enumerate(g2["rang_moyen"]):
            ax2.text(v, i, " " + _fmt(v, 2), va="center", fontsize=7.5, color=INK)
    ax2.set_xlim(left=1)
    ax2.set_xlabel("Rang moyen obtenu (1 = meilleur)")
    _style(ax2, "x")
    _legend(ax2, loc="lower center", bbox_to_anchor=(0.5, 1.0))
    _ax_title(ax2, "Rang moyen par groupe", pad=24)
    return fig


def _page_prefs(run: RunData, st: stats.Stats) -> Figure:
    g = st["groups"].sort_values("premiers_choix_demandes", ascending=False).reset_index(drop=True)
    n = len(g)
    fig = _page("Préférences des étudiants", "Demande en premier choix face à la capacité, et popularité des groupes")
    ax = fig.add_axes((0.34, 0.50, 0.6, 0.35))
    y = np.arange(n)
    h = 0.38
    ax.barh(y - h / 2, g["premiers_choix_demandes"], height=h, color=BLUE, label="Premiers choix demandés")
    ax.barh(y + h / 2, g["capacite"], height=h, color=ORANGE, label="Capacité (par bloc)")
    ax.set_yticks(y, [_wrap(x) for x in g["groupe"]], fontsize=7.5)
    ax.invert_yaxis()
    ax.set_xlabel("Nombre d'étudiants / de places")
    _style(ax, "x")
    _legend(ax, loc="lower center", bbox_to_anchor=(0.45, 1.0), ncol=2)
    _ax_title(ax, "Premier choix : demande et capacité", pad=24)
    p = st["groups"].sort_values("popularite", ascending=False).reset_index(drop=True)
    ax2 = fig.add_axes((0.34, 0.095, 0.6, 0.275))
    ax2.barh(np.arange(n), p["popularite"], height=0.5, color=BLUE)
    if n <= 12:
        for i, v in enumerate(p["popularite"]):
            ax2.text(v, i, " " + _fmt(v, 1), va="center", fontsize=7.5, color=INK)
    ax2.set_yticks(np.arange(n), [_wrap(x) for x in p["groupe"]], fontsize=7.5)
    ax2.invert_yaxis()
    ax2.set_xlim(0, max(float(p["popularite"].max()) * 1.15, 1))
    ax2.set_xlabel("Score de popularité (0–100)")
    _style(ax2, "x")
    _ax_title(ax2, "Popularité (points pondérés par le rang des vœux)")
    return fig


def _page_blocs(run: RunData, st: stats.Stats) -> Figure:
    cfg = run.cfg
    T = cfg.n_blocs
    g = st["groups"]
    n = len(g)
    fig = _page("Affectations par bloc", "Nombre d'étudiants par groupe et par bloc (couleur : taux de remplissage)")
    M = np.array([[g[f"bloc_{t + 1}"][i] for t in range(T)] for i in range(n)], dtype=float)
    cap = np.array(g["capacite"], dtype=float)
    fill = M / cap[:, None]
    ax = fig.add_axes((0.34, 0.10, 0.6, 0.70))
    cmap = LinearSegmentedColormap.from_list("b", ["#ffffff", BLUE])
    ax.imshow(fill, cmap=cmap, vmin=0, vmax=1, aspect="auto")
    for i in range(n):
        for t in range(T):
            ax.text(t, i, f"{int(M[i, t])}/{int(cap[i])}", ha="center", va="center", fontsize=8,
                    color="white" if fill[i, t] > 0.6 else INK)
    ax.set_xticks(range(T), [_wrap(cfg.bloc_title(t), 14) for t in range(T)], fontsize=8, color=INK2)
    ax.xaxis.tick_top()
    ax.set_yticks(range(n), [_wrap(x) for x in g["groupe"]], fontsize=7.5)
    ax.tick_params(colors=INK2, length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_xticks(np.arange(-.5, T, 1), minor=True)
    ax.set_yticks(np.arange(-.5, n, 1), minor=True)
    ax.grid(which="minor", color="white", lw=1.5)
    ax.tick_params(which="minor", length=0)
    fig.text(0.34, 0.07, "Cellule : affectés / capacité du groupe pour ce bloc.", fontsize=8, color=INK2)
    return fig


def _page_table(run: RunData, st: stats.Stats) -> Figure:
    g = st["groups"]
    fig = _page("Détail par groupe", "Capacité par bloc, affectations totales et premiers choix")
    rows = []
    for _, r in g.iterrows():
        rows.append([_wrap(r["groupe"], 30), str(int(r["capacite"])), str(int(r["affectes_total"])),
                     _pct(r["remplissage"], 0), _fmt(r["rang_moyen"], 2) if int(r["affectes_total"]) else "—",
                     str(int(r["premiers_choix_demandes"])), str(int(r["premiers_choix_obtenus"]))])
    _table(fig, [0.07, 0.08, 0.86, 0.82], ["Groupe", "Capacité", "Affectés", "Remplissage", "Rang moyen",
                                           "1ers choix\ndemandés", "1ers choix\nobtenus"], rows,
           [0.33, 0.1, 0.1, 0.13, 0.12, 0.11, 0.11], fs=8)
    return fig


def _build_figures(run: RunData) -> list[Figure]:
    st = stats.compute(run)
    figs = [_page_summary(run, st), _page_ranks(run, st), _page_groups(run, st), _page_prefs(run, st)]
    if run.cfg.n_blocs > 1:
        figs.append(_page_blocs(run, st))
    figs.append(_page_table(run, st))
    n = len(figs)
    for i, f in enumerate(figs, 1):
        f.text(0.5, 0.025, FOOTER.format(i=i, n=n), ha="center", fontsize=8, color=INK2)
    return figs


def build_pdf(run: RunData, path: str | Path) -> None:
    """Écrit le rapport PDF de synthèse (français, A4 portrait) pour une optimisation."""
    figs = _build_figures(run)
    try:
        with PdfPages(str(path), metadata={"Title": run.cfg.title or "Répartition de blocs"}) as pdf:
            for f in figs:
                pdf.savefig(f)
    finally:
        for f in figs:
            plt.close(f)
