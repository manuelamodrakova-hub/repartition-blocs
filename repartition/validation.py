"""Lecture et validation du fichier Excel/CSV des préférences étudiantes."""
from __future__ import annotations

import difflib
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import pandas as pd

from .config import Config

CHOICE_PATTERNS = [
    re.compile(r"(?:^|[\s\[(])(\d+)\s*(?:er|re|e|ème|eme|nd|st|rd|th)?\s*(?:choix|choice|pr[eé]f\w*)\b", re.I),
    re.compile(r"(?:choix|choice|pr[eé]f[a-zé]*|wish|option|rang|rank)[\W_]*(\d+)\W*$", re.I),
    re.compile(r"^\s*(\d+)\s*$"),
]
TIME_WORDS = ("horodateur", "timestamp", "heure de fin", "completion time", "end time",
              "heure de début", "start time", "date de réponse")
# Colonne du numéro d'étudiant : en-têtes exacts (normalisés) ou formes composées « numéro d'étudiant »,
# « n° étudiant », « id étudiant », « student id », « student number »...
ID_EXACT = {"id", "code", "identifiant", "matricule", "immatriculation", "sciper"}
ID_RE = re.compile(r"\b(?:n[o°]?|num(?:ero)?|id(?:entifiant)?|code|matricule)\W{0,3}(?:d\W{0,2})?"
                   r"(?:etudiant|student|immatriculation)|\bstudent\W*(?:id|number|no)\b")
ID_HEADER = "Numéro d'étudiant"      # en-tête du modèle Excel


def norm(s) -> str:
    """Normalisation pour comparer des noms : espaces, casse, accents."""
    s = unicodedata.normalize("NFKD", str(s if s is not None else ""))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).strip().casefold()


def clean(s) -> str:
    if s is None or (isinstance(s, float) and pd.isna(s)):
        return ""
    return re.sub(r"\s+", " ", str(s)).strip()


Severity = Literal["Erreur", "Avertissement"]


@dataclass
class Issue:
    severity: Severity
    row: int | None        # numéro de ligne dans le fichier (1 = en-tête)
    column: str
    message: str
    code: str = ""         # famille du problème (ex. « doublon ») pour les actions de l'interface

DUPLICATE_CHOICE = "doublon"


@dataclass
class Student:
    id: str
    info: dict[str, str]           # colonnes d'identité (numéro, Nom, Prénom, e-mail...)
    prefs: list[str]               # noms de groupes canoniques (chaîne vide si manquant)
    name: str = ""                 # « Nom Prénom » si le fichier le donne : affichage seulement

    @property
    def label(self) -> str:
        """Texte affiché pour l'étudiant : son nom, suivi de l'identifiant s'il en diffère."""
        if self.name and self.name != self.id:
            return f"{self.name} ({self.id})"
        return self.id


@dataclass
class ValidationResult:
    path: str = ""
    sheet: str = ""
    issues: list[Issue] = field(default_factory=list)
    students: list[Student] = field(default_factory=list)
    id_strategies: list[str] = field(default_factory=list)
    id_strategy: str = ""
    choice_columns: list[str] = field(default_factory=list)
    n_rows: int = 0
    raw: pd.DataFrame | None = None

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "Erreur"]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if i.severity != "Erreur"]

    @property
    def ok(self) -> bool:
        return not self.errors and bool(self.students)


# ------------------------------------------------------------------------------------------
def read_table(path: str | Path) -> tuple[pd.DataFrame, str]:
    """Lit la première feuille (ou le CSV). La première ligne est la ligne d'en-tête, les données commencent
    à la deuxième ; les lignes entièrement vides sont ignorées par `validate`."""
    p = Path(path)
    if p.suffix.lower() in (".csv", ".txt"):
        raw = pd.read_csv(p, header=None, dtype=object, sep=None, engine="python", encoding="utf-8-sig")
        sheet = ""
    else:
        xls = pd.ExcelFile(p)
        sheet = xls.sheet_names[0]
        raw = xls.parse(sheet, header=None, dtype=object)
        assert isinstance(raw, pd.DataFrame)                # une seule feuille demandée
    if raw.empty:
        raise ValueError("Le fichier est vide.")
    header = [clean(v) or f"Colonne {i + 1}" for i, v in enumerate(raw.iloc[0].tolist())]
    df = raw.iloc[1:].copy()
    df.columns = header
    df["__row__"] = df.index + 1            # numéro de ligne dans le fichier d'origine (1-based)
    df = df.reset_index(drop=True)
    return df, sheet


def choice_number(header) -> int | None:
    """Numéro k si l'en-tête désigne la colonne « Choix k » (« Choix 3 », « 3e choix », « Préférence 3 », « 3 »...)."""
    h = clean(header)
    if not h:
        return None
    for pat in CHOICE_PATTERNS:
        m = pat.search(h)
        if m:
            return int(m.group(1))
    return None


def _find(columns: list[str], *keys: str, exact: bool = False) -> str | None:
    for c in columns:
        n = norm(c)
        if any((n == k) if exact else (k in n) for k in keys):
            return c
    return None


def is_id_header(header: str) -> bool:
    """Vrai si l'en-tête désigne un numéro d'étudiant (« Numéro d'étudiant », « ID », « Matricule »...)."""
    n = norm(header)
    return n in ID_EXACT or bool(ID_RE.search(n))


def detect_identity(columns: list[str]) -> dict[str, str]:
    """Colonnes d'identité détectées : id, nom, prenom, email, time."""
    out = {}
    cols = [c for c in columns if c != "__row__"]
    if (c := next((x for x in cols if is_id_header(x)), None)):
        out["id"] = c
    if (c := _find(cols, "nom", "last name", "surname", "family name", exact=True)) or \
       (c := next((x for x in cols if norm(x) == "nom de famille"), None)):
        out["nom"] = c
    if (c := _find(cols, "prenom", "first name", "given name", exact=True)):
        out["prenom"] = c
    if (c := _find(cols, "e-mail", "email", "mail")):
        out["email"] = c
    if (c := _find(cols, *TIME_WORDS)):
        out["time"] = c
    return out


def find_choice_columns(columns: list[str], n_prefs: int) -> tuple[dict[int, str], list[Issue]]:
    """Colonnes « Choix k » (k -> en-tête) et problèmes : colonnes manquantes ou en double (erreur), en trop."""
    found: dict[int, str] = {}
    twice: dict[int, list[str]] = {}            # k -> en-têtes qui désignent tous le choix k
    for c in columns:
        k = choice_number(c)
        if not k:
            continue
        if k in found:
            twice.setdefault(k, [found[k]]).append(c)
        else:
            found[k] = c
    issues = []
    for k in sorted(k for k in twice if k <= n_prefs):
        issues.append(Issue("Erreur", 1, "", (
            f"Plusieurs colonnes désignent le choix {k} : " + ", ".join(f"« {c} »" for c in twice[k])
            + ". Gardez une seule colonne par choix.")))
    missing = [k for k in range(1, n_prefs + 1) if k not in found]
    extra = sorted(k for k in found if k > n_prefs)
    if missing and not found:
        issues.append(Issue("Erreur", 1, "", (
            f"Aucune colonne « Choix 1 » … « Choix {n_prefs} » sur la première ligne du fichier. La première ligne "
            f"doit contenir les en-têtes des colonnes et les réponses commencer à la deuxième ligne.")))
    elif missing:
        issues.append(Issue("Erreur", 1, "", (
            f"Nombre de préférences incorrect : {n_prefs} colonnes « Choix 1 » … « Choix {n_prefs} » sont "
            f"attendues, {len([k for k in found if k <= n_prefs])} trouvée(s). Manquante(s) : "
            + ", ".join(f"Choix {k}" for k in missing) + ".")))
    if extra:
        issues.append(Issue("Avertissement", 1, "", (
            f"Colonnes en trop ignorées (le nombre de préférences configuré est {n_prefs}) : "
            + ", ".join(found[k] for k in extra) + ".")))
    return found, issues


def id_strategies(ident: dict[str, str]) -> dict[str, list[str]]:
    """Façons d'identifier un étudiant : libellé affiché -> colonnes à concaténer, par ordre de préférence.

    Le numéro d'étudiant d'abord, sinon Nom + Prénom. L'adresse e-mail n'identifie jamais un étudiant.
    """
    out: dict[str, list[str]] = {}
    if "id" in ident:
        out[f"Colonne « {ident['id']} »"] = [ident["id"]]
    if "nom" in ident and "prenom" in ident:
        out[f"« {ident['nom']} » + « {ident['prenom']} »"] = [ident["nom"], ident["prenom"]]
    return out


def parse_prefs(values: list[str], columns: list[str], canon: dict[str, str], sid: str, rown: int,
                tolerate_duplicates: bool) -> tuple[list[str], list[Issue]]:
    """Choix d'une ligne -> noms de groupes canoniques (« "" » si inutilisable) et problèmes rencontrés.

    `values[k-1]` est le texte de la colonne `columns[k-1]` ; `canon` associe un nom normalisé au nom
    du groupe configuré.
    """
    prefs: list[str] = []
    issues: list[Issue] = []
    seen: dict[str, int] = {}
    for k, (raw, col) in enumerate(zip(values, columns), start=1):
        if not raw:
            issues.append(Issue("Erreur", rown, col, f"Choix manquant ({sid})."))
            prefs.append("")
            continue
        name = canon.get(norm(raw))
        if name is None:
            sug = difflib.get_close_matches(norm(raw), list(canon), n=1, cutoff=0.6)
            hint = f" Vouliez-vous dire « {canon[sug[0]]} » ?" if sug else ""
            issues.append(Issue("Erreur", rown, col, f"Groupe inconnu « {raw} » ({sid}).{hint}"))
            prefs.append("")
            continue
        if name in seen:
            sev: Severity = "Avertissement" if tolerate_duplicates else "Erreur"
            note = " Le doublon sera ignoré." if tolerate_duplicates else ""
            issues.append(Issue(sev, rown, col, f"Doublon : « {name} » déjà choisi en "
                                                f"Choix {seen[name]} ({sid}).{note}", DUPLICATE_CHOICE))
            prefs.append("" if tolerate_duplicates else name)
            continue
        seen[name] = k
        prefs.append(name)
    return prefs, issues


@dataclass
class _Answer:
    """Une ligne valide du fichier : l'étudiant, l'horodatage de sa réponse (pd.NaT si absent) et son numéro de ligne."""
    student: Student
    stamp: Any
    row: int


def keep_one_answer_per_student(answers: list[_Answer], time_col: str | None,
                                id_cols: list[str]) -> tuple[list[Student], list[Issue]]:
    """Un étudiant présent plusieurs fois : la dernière réponse selon l'horodatage, à condition qu'il soit lisible
    sur chacune de ses lignes ; sans colonne d'horodatage, ou si l'un de ses horodatages est vide ou illisible,
    une erreur (la règle n'est jamais devinée). Un étudiant présent une seule fois n'a pas besoin d'horodatage."""
    kept: dict[str, _Answer] = {}
    rows: dict[str, list[int]] = {}
    unreadable: dict[str, list[int]] = {}       # lignes dont l'horodatage est vide ou illisible
    for a in answers:
        sid = a.student.id
        rows.setdefault(sid, []).append(a.row)
        if time_col and pd.isna(a.stamp):
            unreadable.setdefault(sid, []).append(a.row)
        prev = kept.get(sid)
        if prev is None:
            kept[sid] = a
        elif time_col and not pd.isna(a.stamp) and (pd.isna(prev.stamp) or a.stamp >= prev.stamp):
            kept[sid] = a
    issues = []
    for sid, rws in rows.items():
        if len(rws) < 2:
            continue
        where = f"Étudiant « {sid} » présent {len(rws)} fois (lignes {', '.join(map(str, rws))})"
        if not time_col:
            issues.append(Issue("Erreur", rws[-1], ", ".join(id_cols),
                                f"{where} et aucune colonne horodatage pour choisir la réponse à conserver."))
        elif sid in unreadable:
            bad = unreadable[sid]
            issues.append(Issue("Erreur", bad[-1], time_col, (
                f"{where} : horodatage vide ou illisible {'à la ligne' if len(bad) == 1 else 'aux lignes'} "
                f"{', '.join(map(str, bad))}, impossible de choisir la réponse à conserver. Corrigez la date ou "
                f"supprimez les lignes en trop.")))
        else:
            issues.append(Issue("Avertissement", rws[-1], ", ".join(id_cols),
                                f"{where} : la dernière réponse (selon « {time_col} ») est conservée."))
    return [a.student for a in kept.values()], issues


def validate(path: str | Path, cfg: Config, id_strategy: str | None = None,
             tolerate_duplicates: bool = False) -> ValidationResult:
    res = ValidationResult(path=str(path))
    try:
        df, sheet = read_table(path)
    except Exception as e:                                       # fichier illisible, quel qu'en soit le motif
        res.issues.append(Issue("Erreur", None, "", f"Impossible de lire le fichier : {e}"))
        return res
    res.sheet, res.raw, res.n_rows = sheet, df, len(df)
    N = cfg.n_prefs
    columns = [c for c in df.columns if c != "__row__"]

    # --- colonnes de choix et d'identification ---------------------------------------------
    found, header_issues = find_choice_columns(columns, N)
    res.issues += header_issues
    res.choice_columns = [found[k] for k in range(1, N + 1) if k in found]
    ident = detect_identity(columns)
    strategies = id_strategies(ident)
    res.id_strategies = list(strategies)
    if not strategies:
        res.issues.append(Issue("Erreur", 1, "", (
            f"Aucune colonne d'identification des étudiants : ajoutez une colonne « {ID_HEADER} » (ou « ID », "
            f"« Matricule »...), sinon les colonnes « Nom » et « Prénom ».")))
        return res
    res.id_strategy = id_strategy if id_strategy in strategies else res.id_strategies[0]
    if "id" not in ident:
        res.issues.append(Issue("Avertissement", 1, res.id_strategy, (
            f"Aucune colonne de numéro d'étudiant : les étudiants sont identifiés par Nom + Prénom. Deux homonymes "
            f"seraient confondus ; ajoutez une colonne « {ID_HEADER} » si possible.")))
    if len(res.choice_columns) < N or any(i.severity == "Erreur" for i in header_issues):
        return res                                               # colonnes de choix invalides : inutile de lire les lignes
    id_cols = strategies[res.id_strategy]
    name_cols = [ident[k] for k in ("nom", "prenom") if k in ident]
    info_cols = [ident[k] for k in ("id", "nom", "prenom", "email") if k in ident]
    time_col = ident.get("time")

    # --- lignes -------------------------------------------------------------------------
    canon = {norm(n): n for n in cfg.group_names}
    answers: list[_Answer] = []
    for record in df.to_dict("records"):
        rown = int(record["__row__"])
        if all(not clean(record[c]) for c in columns):           # ligne entièrement vide
            continue
        sid = " ".join(clean(record[c]) for c in id_cols).strip()
        name = " ".join(clean(record[c]) for c in name_cols).strip()
        if not sid:
            res.issues.append(Issue("Erreur", rown, ", ".join(id_cols),
                                    f"Identifiant étudiant manquant{f' ({name})' if name else ''}."))
            continue
        prefs, issues = parse_prefs([clean(record[c]) for c in res.choice_columns], res.choice_columns, canon,
                                    name or sid, rown, tolerate_duplicates)
        res.issues += issues
        if any(i.severity == "Erreur" for i in issues):
            continue
        stamp = pd.to_datetime(record[time_col], errors="coerce", dayfirst=True) if time_col else pd.NaT
        answers.append(_Answer(Student(sid, {c: clean(record[c]) for c in info_cols}, prefs, name), stamp, rown))
    res.students, issues = keep_one_answer_per_student(answers, time_col, id_cols)
    res.issues += issues
    if not res.students and not res.errors:
        res.issues.append(Issue("Erreur", None, "", "Aucun étudiant trouvé dans le fichier."))

    # --- contrôles globaux -----------------------------------------------------------------
    cap = sum(cfg.capacities)
    if res.students and cap < len(res.students):
        res.issues.append(Issue("Erreur", None, "", (
            f"Capacité totale insuffisante : {cap} places par bloc pour {len(res.students)} étudiants "
            f"(chaque étudiant doit avoir une place à chaque bloc). Corrigez les capacités dans l'étape "
            f"« Configuration ».")))
    return res


def write_template(path: str | Path, cfg: Config) -> None:
    """Modèle Excel à remplir (Numéro d'étudiant, Nom, Prénom, Choix 1..N) + feuille des groupes autorisés."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    ws = wb.active
    assert ws is not None                        # un classeur neuf a toujours une feuille active
    ws.title = "Préférences"
    ws.append([ID_HEADER, "Nom", "Prénom"] + [f"Choix {k}" for k in range(1, cfg.n_prefs + 1)])
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="EAF1FB")
    ws.append(["12345678", "Dupont", "Marie"] + cfg.group_names[:cfg.n_prefs])
    for i, w in enumerate([20, 18, 18] + [28] * cfg.n_prefs, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    wg = wb.create_sheet("Groupes autorisés")
    wg.append(["Groupe", "Capacité"])
    for g in cfg.groups:
        wg.append([g.name, g.capacity])
    wg.column_dimensions["A"].width = 50
    from .export_excel import literal_text
    for sheet in (ws, wg):
        literal_text(sheet)
    wb.save(path)
