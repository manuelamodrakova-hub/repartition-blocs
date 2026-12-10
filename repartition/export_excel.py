"""Export Excel de la répartition : une feuille « étudiants », une feuille « groupes / blocs »."""
from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .pipeline import RunData

HEAD_FILL = PatternFill("solid", fgColor="EAF1FB")
BLOC_FILL = PatternFill("solid", fgColor="D6E4F7")
PRIO_FILL = PatternFill("solid", fgColor="FFF2CC")
THIN = Side(style="thin", color="A6A6A6")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def _info_columns(run: RunData) -> list[str]:
    cols: list[str] = []
    for s in run.students:
        for k in s.info:
            if k not in cols:
                cols.append(k)
    return cols


def literal_text(ws) -> None:
    """Force toutes les cellules « formule » en texte.

    openpyxl traite toute chaîne commençant par « = » comme une formule. Les classeurs produits ici ne
    contiennent aucune formule : un nom d'étudiant ou de groupe saisi dans un formulaire ne doit donc
    jamais être exécuté par Excel à l'ouverture.
    """
    for row in ws.iter_rows():
        for c in row:
            if c.data_type == "f":
                c.data_type = "s"


def _autowidth(ws, min_w=8, max_w=48):
    widths: dict[int, int] = {}
    for row in ws.iter_rows():
        for c in row:
            if c.value is not None:
                widths[c.column] = max(widths.get(c.column, 0), len(str(c.value)))
    for col, w in widths.items():
        ws.column_dimensions[get_column_letter(col)].width = max(min_w, min(max_w, w + 2))


def build_excel(run: RunData, path: str | Path) -> None:
    cfg, T = run.cfg, run.cfg.n_blocs
    names = cfg.group_names
    wb = Workbook()

    # ------------------------------------------------------------------ vue étudiants
    ws = wb.active
    ws.title = "Vue étudiants"
    info_cols = _info_columns(run)
    header = ["Étudiant"] + info_cols
    header += ["Prioritaire"]
    for t in range(T):
        header += [cfg.bloc_title(t), f"Rang {cfg.bloc_label(t)}"]
    header += ["Rang moyen"]
    ws.append(header)
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = HEAD_FILL
        c.border = BORDER
        c.alignment = Alignment(wrap_text=True, vertical="center")
    for i, s in enumerate(run.students):
        row = [s.id] + [s.info.get(c, "") for c in info_cols]
        row.append("Oui" if run.is_priority(s) else "")
        ranks = []
        for t in range(T):
            g, r = run.result.assignment[i][t], run.result.rank[i][t]
            row += [names[g], r]
            ranks.append(r)
        row.append(round(sum(ranks) / len(ranks), 2))
        ws.append(row)
        if run.is_priority(s):
            for c in ws[ws.max_row]:
                c.fill = PRIO_FILL
        for c in ws[ws.max_row]:
            c.border = BORDER
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = ws.dimensions
    ws.row_dimensions[1].height = 32
    literal_text(ws)
    _autowidth(ws)

    # ------------------------------------------------------------------ vue groupes / blocs
    wg = wb.create_sheet("Vue groupes-blocs")
    row = 1
    for t in range(T):
        wg.cell(row, 1, cfg.bloc_title(t)).font = Font(bold=True, size=13)
        for j in range(len(names) + 1):
            wg.cell(row, 1 + j).fill = BLOC_FILL
        row += 1
        members = {g: [] for g in range(len(names))}
        for i, s in enumerate(run.students):
            members[run.result.assignment[i][t]].append((s, run.result.rank[i][t]))
        wg.cell(row, 1, "")
        for g, name in enumerate(names):
            c = wg.cell(row, 2 + g, name)
            c.font, c.fill, c.border = Font(bold=True), HEAD_FILL, BORDER
            c.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
        wg.row_dimensions[row].height = 32
        row += 1
        wg.cell(row, 1, "Capacité").font = Font(italic=True)
        for g in range(len(names)):
            wg.cell(row, 2 + g, cfg.capacities[g]).alignment = Alignment(horizontal="center")
        row += 1
        wg.cell(row, 1, "Affectés").font = Font(italic=True)
        for g in range(len(names)):
            c = wg.cell(row, 2 + g, len(members[g]))
            c.alignment = Alignment(horizontal="center")
        row += 1
        tallest = max((len(v) for v in members.values()), default=0)
        for k in range(tallest):
            wg.cell(row + k, 1, k + 1).alignment = Alignment(horizontal="center")
            for g in range(len(names)):
                if k < len(members[g]):
                    s, r = members[g][k]
                    c = wg.cell(row + k, 2 + g, s.id)
                    if run.is_priority(s):
                        c.fill = PRIO_FILL
                    c.border = BORDER
        row += tallest + 2
    wg.column_dimensions["A"].width = 12
    for g in range(len(names)):
        wg.column_dimensions[get_column_letter(2 + g)].width = 26
    wg.freeze_panes = "B1"
    literal_text(wg)
    wb.save(path)
