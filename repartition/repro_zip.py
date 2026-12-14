"""Archive de reproductibilité : tout ce qu'il faut pour revoir, relancer et rouvrir une répartition."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import __version__, solver
from .config import Config, Priorities
from .export_excel import build_excel
from .pipeline import RunData

NORMALISED_CSV = "input/preferences_normalisees.csv"
CSV_FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")     # un tableur y verrait une formule (injection CSV)
MAX_ENTRIES = 1000                    # une archive produite ici en compte une quinzaine
MAX_CONFIG_BYTES = 2 * 1024 ** 2
MAX_SOURCE_BYTES = 50 * 1024 ** 2
_RESERVED = {"con", "prn", "aux", "nul"} | {f"com{i}" for i in range(1, 10)} | {f"lpt{i}" for i in range(1, 10)}

REPRODUCE_PY = '''\
"""Relance l'optimisation à partir des fichiers de cette archive et compare avec le résultat d'origine.

Usage :   python code/reproduce.py          (depuis la racine de l'archive)
Dépendances : numpy, highspy (voir code/requirements.txt).
Codes de sortie : 0 = même coût et même affectation ; 3 = même coût, affectation différente ;
                  1 = coût différent ; 2 = aucune solution.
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

FORMULA_STARTS = ("=", "+", "-", "@", "\\t", "\\r")


def unprotect(s):
    """Les CSV de l'archive préfixent d'une apostrophe tout champ qu'un tableur lirait comme une formule."""
    return s[1:] if s[:1] == "'" and s[1:2] in FORMULA_STARTS else s


def protect(s):
    s = str(s)
    return "'" + s if s[:1] in FORMULA_STARTS else s


cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
groups = [g["name"] for g in cfg["config"]["groups"]]
caps = [g["capacity"] for g in cfg["config"]["groups"]]
n_prefs = cfg["config"]["n_prefs"]

ids, prefs = [], []
with open(ROOT / "input" / "preferences_normalisees.csv", encoding="utf-8", newline="") as f:
    for row in csv.DictReader(f):
        ids.append(unprotect(row["id"]))
        prefs.append([unprotect(row[f"choix_{k}"]) for k in range(1, n_prefs + 1)])
priority = set(cfg["priorities"].get("students", []))
guaranteed = [k for k, i in enumerate(ids) if i in priority]
res = solver.solve(groups, caps, cfg["config"]["n_blocs"], prefs, None,
                   cfg["config"]["cost_function"], cfg["config"]["time_limit"], log=print,
                   guaranteed=guaranteed,
                   guarantee_rank=cfg["priorities"].get("guarantee_rank", 1) if guaranteed else 0,
                   student_keys=ids)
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
            w.writerow([protect(sid), t + 1, protect(groups[g]), res.rank[i][t]])
if expected is None or abs(res.objective - expected) >= 1e-6:
    print("DIFFÉRENCE : la valeur de l'objectif n'est pas identique.")
    sys.exit(1)
print("OK : même valeur optimale que lors de la répartition d'origine.")
original = {}
with open(ROOT / "output" / "affectations.csv", encoding="utf-8", newline="") as f:
    for row in csv.DictReader(f):
        original[(unprotect(row["id"]), int(row["bloc"]))] = unprotect(row["groupe"])
diff = sum(1 for i, sid in enumerate(ids) for t, g in enumerate(res.assignment[i])
           if original.get((sid, t + 1)) != groups[g])
if diff == 0:
    print("OK : affectation identique, étudiant par étudiant.")
    sys.exit(0)
print(f"ATTENTION : {diff} affectation(s) diffèrent de l'original (même coût optimal). Causes possibles : "
      "départage non prouvé lors du calcul d'origine (limite de temps) ou version différente du solveur HiGHS.")
sys.exit(3)
'''


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _csv_field(v) -> str:
    """Un champ qui commence par =, +, -, @, tabulation ou retour chariot serait exécuté comme une formule par un
    tableur ouvrant le CSV (un étudiant peut taper n'importe quoi dans le formulaire) : il est préfixé d'une
    apostrophe, que `reproduce.py` retire (`unprotect`) avant de relancer le calcul."""
    s = str(v)
    return "'" + s if s[:1] in CSV_FORMULA_STARTS else s


def _csv_bytes(header: list[str], rows: list[list]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    w.writerows([_csv_field(v) for v in row] for row in rows)
    return buf.getvalue().encode("utf-8")


def build_zip(run: RunData, path: str | Path, extra: dict[str, bytes | str | Path] | None = None) -> list[str]:
    """Écrit l'archive ; `extra` : nom dans l'archive -> contenu/chemin (ex. le PDF). Retourne la liste des fichiers."""
    cfg, N = run.cfg, run.cfg.n_prefs
    files: dict[str, bytes] = {}

    # --- entrées ---------------------------------------------------------------------------------
    src = Path(run.source_file) if run.source_file else None
    if src and src.exists():
        files[f"input/{src.name}"] = src.read_bytes()
    info_cols = run.info_columns
    files[NORMALISED_CSV] = _csv_bytes(
        ["id"] + [f"info_{c}" for c in info_cols] + [f"choix_{k}" for k in range(1, N + 1)],
        [[s.id] + [s.info.get(c, "") for c in info_cols] + list(s.prefs) for s in run.students])
    files["input/priorites.csv"] = _csv_bytes(["id"], [[sid] for sid in run.priorities.students])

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
                   "n_constraints": res.n_constraints, "tie_break": res.tie_break},
    }
    files["config.json"] = json.dumps(meta, ensure_ascii=False, indent=2).encode("utf-8")

    # --- sorties ---------------------------------------------------------------------------------
    lt = run.long_table()
    files["output/affectations.csv"] = _csv_bytes(
        ["id", "bloc", "groupe", "rang", "prioritaire"],
        [[r[0], int(r[1]), r[2], int(r[3]), int(r[4])]
         for r in lt[["id", "bloc", "groupe", "rang", "prioritaire"]].itertuples(index=False)])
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
        f"numpy=={env.get('numpy', '')}\nhighspy=={env.get('highspy', '')}\n").encode("utf-8")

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
    reproducible = r.get("tie_break") == "Optimal"
    lines = [
        "# Archive de reproductibilité — répartition de blocs", "",
        f"- Application : {meta['application']} v{meta['version']} (solveur v{meta['solver_version']})",
        f"- Répartition lancée le : {meta['started']}",
        f"- Étudiants : {meta['n_students']} — groupes : {len(run.cfg.groups)} — blocs : {run.cfg.n_blocs} "
        f"— préférences : {run.cfg.n_prefs}",
        f"- Fonction de coût : {run.cfg.cost_function} — étudiants prioritaires : {len(run.priorities.students)}"
        + (f" (rang garanti ≤ {run.priorities.guarantee_rank})" if run.priorities.students else ""),
        f"- Résultat : {r['status']} — objectif = {r['objective']} — durée = {r['runtime_seconds']:.2f} s",
        f"- Départage déterministe : {r.get('tie_break') or 'désactivé'}", "",
        "## Contenu", "",
    ]
    lines += [f"- `{n}`" for n in names] + ["- `checksums.sha256` (empreintes SHA-256 de tous les fichiers)", "",
        "## Relancer le calcul", "",
        "```", "python -m pip install -r code/requirements.txt", "python code/reproduce.py", "```", "",
        "Le script relit `config.json` et `input/preferences_normalisees.csv`, relance `code/solver.py` "
        "(copie exacte du solveur utilisé), vérifie que la valeur optimale de l'objectif est identique, puis "
        "compare l'affectation obtenue à `output/affectations.csv`.",
        ("Le départage déterministe a été prouvé optimal lors du calcul d'origine : la même affectation, étudiant "
         "par étudiant, est attendue (avec la même version de HiGHS)." if reproducible else
         "Le départage déterministe n'a pas été prouvé optimal lors du calcul d'origine : seule la valeur de "
         "l'objectif est garantie identique."), "",
        "## Rouvrir dans l'application", "",
        "Sur l'écran d'accueil, « Ouvrir une archive ZIP… » recharge la configuration, les priorités et le "
        "fichier source de cette archive.", "",
        "## Données personnelles et confiance", "",
        "Cette archive contient le fichier source tel qu'il a été déposé (toutes ses colonnes, feuilles et "
        "propriétés du document), les préférences et les noms des étudiants : ne la partagez qu'avec les "
        "personnes autorisées.", "",
        "`code/reproduce.py` est un script Python : ne l'exécutez que si l'archive vient d'une personne de "
        "confiance. L'application elle-même n'exécute jamais le contenu d'une archive. Dans les CSV, un champ "
        "qui commence par `=`, `+`, `-` ou `@` est précédé d'une apostrophe pour qu'un tableur ne le prenne pas "
        "pour une formule.", ""]
    return "\n".join(lines)


# ------------------------------------------------------------------------------------------------
@dataclass
class Archive:
    """Ce que l'application recharge depuis une archive : configuration, priorités et fichier source."""
    cfg: Config
    priorities: Priorities
    source_name: str            # nom du fichier source (ou du CSV normalisé s'il manque) : un nom nu, jamais un chemin
    source_bytes: bytes
    started: str = ""


def _is_bare_name(name: str) -> bool:
    """Vrai si `name` est un simple nom de fichier : ni séparateur, ni « .. », ni chemin absolu, ni « : » (lecteur
    ou flux NTFS), ni nom de périphérique Windows (CON, AUX, COM1…). Le nom vient de l'archive elle-même et sert à
    écrire le fichier source dans un dossier de l'application ; il ne doit jamais pouvoir en sortir."""
    if name in ("", ".", "..") or any(c in name for c in "/\\:") or Path(name).name != name:
        return False
    return name.split(".")[0].casefold() not in _RESERVED


def _read(z: zipfile.ZipFile, name: str, limit: int) -> bytes:
    """Lit une entrée après avoir vérifié sa taille annoncée (`zipfile` ne rend jamais plus que cette taille) :
    une archive minuscule ne doit pas pouvoir remplir la mémoire ou le disque."""
    size = z.getinfo(name).file_size
    if size > limit:
        raise ValueError(f"Archive invalide : « {name} » trop volumineux ({size // 1024 ** 2} Mo, "
                         f"maximum {limit // 1024 ** 2} Mo).")
    return z.read(name)


def load_zip(path: str | Path) -> Archive:
    """Lit une archive produite par `build_zip`. Lève `ValueError` si elle est incomplète ou invalide."""
    try:
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
            if len(names) > MAX_ENTRIES:
                raise ValueError(f"Archive invalide : plus de {MAX_ENTRIES} fichiers.")
            if "config.json" not in names:
                raise ValueError("Ce fichier n'est pas une archive de répartition (config.json absent).")
            meta = json.loads(_read(z, "config.json", MAX_CONFIG_BYTES).decode("utf-8"))
            if not isinstance(meta, dict) or "config" not in meta:
                raise ValueError("Archive invalide : config.json n'a pas le format attendu.")
            cfg = Config.from_dict(meta["config"])
            prio = Priorities.from_dict(meta.get("priorities", {}))
            src = str(meta.get("source_file") or "")
            if src and not _is_bare_name(src):
                raise ValueError("Archive invalide : nom du fichier source non autorisé.")
            if src and f"input/{src}" in names:
                source_name, data = src, _read(z, f"input/{src}", MAX_SOURCE_BYTES)
            elif NORMALISED_CSV in names:
                source_name, data = Path(NORMALISED_CSV).name, _read(z, NORMALISED_CSV, MAX_SOURCE_BYTES)
            else:
                raise ValueError("Archive invalide : aucun fichier de préférences.")
    except zipfile.BadZipFile as e:
        raise ValueError("Ce fichier n'est pas une archive ZIP lisible.") from e
    except (KeyError, UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ValueError(f"Archive invalide : {e}") from e
    except RecursionError as e:
        raise ValueError("Archive invalide : config.json trop imbriqué.") from e
    return Archive(cfg, prio, source_name, data, str(meta.get("started", "")))
