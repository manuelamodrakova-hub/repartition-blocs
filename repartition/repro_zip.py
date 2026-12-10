"""Archive de reproductibilité : tout ce qu'il faut pour revoir et relancer la répartition."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from . import __version__, solver
from .export_excel import build_excel
from .pipeline import RunData

REPRODUCE_PY = '''\
"""Relance l'optimisation à partir des fichiers de cette archive et compare avec le résultat d'origine.

Usage :   python code/reproduce.py          (depuis la racine de l'archive)
Dépendances : numpy, scipy (voir code/requirements.txt). Code de sortie 0 = résultat identique.
"""
import csv
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):          # accents corrects dans la console Windows
    sys.stdout.reconfigure(encoding="utf-8")
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import solver  # noqa: E402  (copie exacte du solveur utilisé)

cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
groups = [g["name"] for g in cfg["config"]["groups"]]
caps = [g["capacity"] for g in cfg["config"]["groups"]]
n_prefs = cfg["config"]["n_prefs"]

ids, prefs = [], []
with open(ROOT / "input" / "preferences_normalisees.csv", encoding="utf-8", newline="") as f:
    for row in csv.DictReader(f):
        ids.append(row["id"])
        prefs.append([row[f"choix_{k}"] for k in range(1, n_prefs + 1)])
weights = [float(cfg["priorities"]["weights"].get(i, 1.0)) for i in ids]

guaranteed = [k for k, i in enumerate(ids) if i in cfg["priorities"]["weights"]]
res = solver.solve(groups, caps, cfg["config"]["n_blocs"], prefs, weights,
                   cfg["config"]["cost_function"], cfg["config"]["time_limit"], log=print,
                   guaranteed=guaranteed,
                   guarantee_rank=cfg["priorities"].get("guarantee_rank", 0))
expected = cfg["result"]["objective"]
print(f"Objectif recalculé : {res.objective}   |   objectif d'origine : {expected}")
if not res.ok:
    print("ÉCHEC : le problème n'a pas de solution.")
    sys.exit(2)
out = ROOT / "output" / "affectations_reproduites.csv"
with open(out, "w", encoding="utf-8", newline="") as f:
    w = csv.writer(f)
    w.writerow(["id", "bloc", "groupe", "rang"])
    for i, sid in enumerate(ids):
        for t, g in enumerate(res.assignment[i]):
            w.writerow([sid, t + 1, groups[g], res.rank[i][t]])
if expected is not None and abs(res.objective - expected) < 1e-6:
    print("OK : même valeur optimale que lors de la répartition d'origine.")
    print("(Plusieurs répartitions peuvent avoir le même coût optimal : seule la valeur de l'objectif est garantie.)")
    sys.exit(0)
print("DIFFÉRENCE : la valeur de l'objectif n'est pas identique.")
sys.exit(1)
'''


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _csv_bytes(header: list[str], rows: list[list]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    w.writerows(rows)
    return buf.getvalue().encode("utf-8")


def build_zip(run: RunData, path: str | Path, extra: dict[str, bytes | str | Path] | None = None) -> list[str]:
    """Écrit l'archive ; `extra` : nom dans l'archive -> contenu/chemin (ex. le PDF). Retourne la liste des fichiers."""
    cfg, N = run.cfg, run.cfg.n_prefs
    files: dict[str, bytes] = {}

    # --- entrées ---------------------------------------------------------------------------------
    src = Path(run.source_file) if run.source_file else None
    if src and src.exists():
        files[f"input/{src.name}"] = src.read_bytes()
    info_cols: list[str] = []
    for s in run.students:
        for k in s.info:
            if k not in info_cols:
                info_cols.append(k)
    files["input/preferences_normalisees.csv"] = _csv_bytes(
        ["id"] + [f"info_{c}" for c in info_cols] + [f"choix_{k}" for k in range(1, N + 1)],
        [[s.id] + [s.info.get(c, "") for c in info_cols] + list(s.prefs) for s in run.students])
    files["input/priorites.csv"] = _csv_bytes(
        ["id", "poids"], [[k, v] for k, v in run.priorities.weights.items()])

    # --- configuration + résultat résumé ---------------------------------------------------------
    res = run.result
    meta = {
        "application": "Répartition de blocs", "version": __version__,
        "solver_version": solver.SOLVER_VERSION, "started": run.started,
        "created": datetime.now().isoformat(timespec="seconds"),
        "environment": run.environment, "source_file": src.name if src else "",
        "config": cfg.to_dict(), "priorities": run.priorities.to_dict(),
        "n_students": run.n,
        "result": {"status": res.status, "objective": res.objective, "best_bound": res.best_bound,
                   "gap": res.gap, "runtime_seconds": res.runtime, "n_variables": res.n_variables,
                   "n_constraints": res.n_constraints},
    }
    files["config.json"] = json.dumps(meta, ensure_ascii=False, indent=2).encode("utf-8")

    # --- sorties ---------------------------------------------------------------------------------
    lt = run.long_table()
    info_cols_lt = [c for c in lt.columns if c.startswith("info_")]
    files["output/affectations.csv"] = _csv_bytes(
        ["id", "bloc", "groupe", "rang", "prioritaire", "poids"],
        [[r.id, r.bloc, r.groupe, r.rang, int(r.prioritaire), r.poids] for r in lt.itertuples()])
    with tempfile.TemporaryDirectory() as td:
        xl = Path(td) / "repartition.xlsx"
        build_excel(run, xl)
        files["output/repartition.xlsx"] = xl.read_bytes()
    files["output/journal_execution.txt"] = ("\n".join(run.log) + "\n").encode("utf-8")

    # --- code de reproduction --------------------------------------------------------------------
    files["code/solver.py"] = Path(solver.__file__).read_bytes()
    files["code/reproduce.py"] = REPRODUCE_PY.encode("utf-8")
    env = run.environment
    files["code/requirements.txt"] = (
        f"numpy=={env.get('numpy', '')}\nscipy=={env.get('scipy', '')}\n").encode("utf-8")

    for name, content in (extra or {}).items():
        files[name] = Path(content).read_bytes() if isinstance(content, Path) else (
            content.encode("utf-8") if isinstance(content, str) else content)

    files["README_REPRODUCTIBILITE.md"] = _readme(meta, run, sorted(files)).encode("utf-8")
    checks = "".join(f"{_sha256(b)}  {n}\n" for n, b in sorted(files.items()))
    files["checksums.sha256"] = checks.encode("utf-8")

    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in sorted(files.items()):
            z.writestr(name, data)
    return sorted(files)


def _readme(meta: dict, run: RunData, names: list[str]) -> str:
    r = meta["result"]
    lines = [
        "# Archive de reproductibilité — répartition de blocs", "",
        f"- Application : {meta['application']} v{meta['version']} (solveur v{meta['solver_version']})",
        f"- Répartition lancée le : {meta['started']}",
        f"- Étudiants : {meta['n_students']} — groupes : {len(run.cfg.groups)} — blocs : {run.cfg.n_blocs} "
        f"— préférences : {run.cfg.n_prefs}",
        f"- Fonction de coût : {run.cfg.cost_function} — étudiants prioritaires : {len(run.priorities.weights)}",
        f"- Résultat : {r['status']} — objectif = {r['objective']} — durée = {r['runtime_seconds']:.2f} s", "",
        "## Contenu", "",
    ]
    lines += [f"- `{n}`" for n in names] + ["- `checksums.sha256` (empreintes SHA-256 de tous les fichiers)", "",
        "## Relancer le calcul", "",
        "```", "python -m pip install -r code/requirements.txt", "python code/reproduce.py", "```", "",
        "Le script relit `config.json` et `input/preferences_normalisees.csv`, relance `code/solver.py` "
        "(copie exacte du solveur utilisé) et vérifie que la valeur optimale de l'objectif est identique. "
        "Plusieurs répartitions peuvent avoir le même coût optimal : c'est la valeur de l'objectif, "
        "pas forcément l'affectation de chaque étudiant, qui est garantie.", "",
        "## Données personnelles", "",
        "Cette archive contient les préférences et les noms des étudiants : ne la partagez qu'avec les "
        "personnes autorisées.", ""]
    return "\n".join(lines)
