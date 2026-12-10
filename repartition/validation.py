"""Lecture et validation du fichier Excel/CSV des préférences étudiantes."""
from __future__ import annotations

import difflib
import hashlib
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Literal

import pandas as pd

from .config import Config

CHOICE_PATTERNS = [
    re.compile(r"(?:^|[\s\[(])(\d+)\s*(?:er|re|e|ème|eme|nd|st|rd|th)?\s*(?:choix|choice|pr[eé]f\w*)\b", re.I),
    re.compile(r"(?:choix|choice|pr[eé]f\w*|wish|option|rang|rank)\W*(\d+)\W*$", re.I),
    re.compile(r"^\s*(\d+)\s*$"),
]
TIME_WORDS = ("horodateur", "timestamp", "heure de fin", "completion time", "end time",
              "heure de début", "start time", "date de réponse")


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


@dataclass
class Student:
    id: str                        # numéro d'étudiant : le seul identifiant utilisé par l'application
    info: dict[str, str]           # autres colonnes d'identité (Nom, Prénom, e-mail...)
    prefs: list[str]               # noms de groupes canoniques (chaîne vide si manquant)
    name: str = ""                 # « Nom Prénom » : pour l'affichage uniquement

    @property
    def label(self) -> str:
        """Texte affiché : le nom, suivi du numéro qui identifie réellement l'étudiant."""
        return f"{self.name} ({self.id})" if self.name else self.id


@dataclass
class ValidationResult:
    path: str = ""
    sheet: str = ""
    issues: list[Issue] = field(default_factory=list)
    students: list[Student] = field(default_factory=list)
    id_column: str = ""            # colonne du numéro d'étudiant ("" si les numéros sont générés)
    generated_ids: bool = False    # pas de colonne de numéro : numéros à 8 chiffres générés par l'application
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
    """Lit la 1re feuille (ou le CSV). Détecte la ligne d'en-tête parmi les 10 premières lignes."""
    p = Path(path)
    if p.suffix.lower() in (".csv", ".txt"):
        raw = pd.read_csv(p, header=None, dtype=object, sep=None, engine="python", encoding="utf-8-sig")
        sheet = ""
    else:
        xls = pd.ExcelFile(p)
        # première feuille contenant des colonnes de choix, sinon la première feuille
        sheet = xls.sheet_names[0]
        for sn in xls.sheet_names:
            probe = xls.parse(sn, header=None, dtype=object, nrows=12)
            if any(choice_number(v) for v in probe.fillna("").astype(str).values.ravel()):
                sheet = sn
                break
        raw = xls.parse(sheet, header=None, dtype=object)
    if raw.empty:
        raise ValueError("Le fichier est vide.")
    best, best_n = 0, -1
    for r in range(min(10, len(raw))):
        n = sum(1 for v in raw.iloc[r].tolist() if choice_number(v))
        if n > best_n:
            best, best_n = r, n
    header = [clean(v) or f"Colonne {i + 1}" for i, v in enumerate(raw.iloc[best].tolist())]
    df = raw.iloc[best + 1:].copy()
    df.columns = header
    df["__row__"] = df.index + 1            # numéro de ligne dans le fichier d'origine (1-based)
    df = df.reset_index(drop=True)
    return df, sheet


def choice_number(header) -> int | None:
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


ID_EXACT = {"id", "code", "identifiant", "matricule", "numero", "no", "n"}
ID_WORDS = {"numero", "num", "no", "n", "id", "code", "identifiant", "number"}
ID_OWNERS = {"etudiant", "etudiante", "etudiants", "student", "matricule", "immatriculation"}
ID_HEADER = "Numéro d'étudiant"     # en-tête utilisé dans le modèle et le formulaire


def is_id_header(header: str) -> bool:
    """Vrai pour « Numéro d'étudiant », « N° étudiant », « ID », « Matricule », « Student ID »..."""
    words = re.sub(r"[^a-z0-9]+", " ", norm(header)).split()
    if " ".join(words) in ID_EXACT or "matricule" in words or "immatriculation" in words:
        return True
    return bool(ID_WORDS & set(words)) and bool(ID_OWNERS & set(words))


def clean_id(value) -> str:
    """Numéro d'étudiant tel que comparé : sans espaces ; un nombre lu comme 123.0 redevient « 123 »."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return re.sub(r"\s+", "", clean(value))


def check_student_id(sid: str) -> str | None:
    r"""Règle de format du numéro d'étudiant propre à l'établissement : À ADAPTER.

    Reçoit le numéro déjà nettoyé (texte, sans espaces) ; retourne None s'il est acceptable, sinon
    une courte phrase expliquant le format attendu (elle est affichée à l'organisateur, avec la ligne).
    Par défaut tout numéro non vide est accepté. Exemple pour « exactement 8 chiffres » :

        if not re.fullmatch(r"\d{8}", sid):
            return "8 chiffres attendus"
    """
    return None


def generated_id(key: str, taken: dict[str, str]) -> str:
    """Numéro à 8 chiffres pour un étudiant sans numéro, unique dans `taken` (nom normalisé -> numéro).

    Le numéro est pseudo-aléatoire mais tiré du nom (empreinte SHA-256) : le même fichier redonne les
    mêmes numéros à chaque validation, sinon les priorités enregistrées par numéro seraient perdues dès
    qu'on recharge le fichier. C'est le seul endroit où le nom sert à identifier un étudiant.
    """
    k = norm(key)
    if k not in taken:
        used = set(taken.values())
        n = int(hashlib.sha256(k.encode("utf-8")).hexdigest(), 16) % 90_000_000
        while str(10_000_000 + n) in used:                   # collision : numéro suivant
            n = (n + 1) % 90_000_000
        taken[k] = str(10_000_000 + n)
    return taken[k]


def similar_name_notices(students: list[Student], threshold: float = 0.86) -> list[Issue]:
    """Signale les noms presque identiques : peut-être un même étudiant qui a répondu deux fois en
    corrigeant l'orthographe de son nom (l'ordre des mots est ignoré : « Julie Martin » = « Martin Julie »)."""
    keyed = []
    for s in students:
        if s.name:
            key = " ".join(sorted(norm(s.name).split()))
            letters = 0                                      # ensemble des caractères, replié sur 64 bits
            for c in key:
                letters |= 1 << (ord(c) % 64)
            keyed.append((key, letters, s))
    out = []
    for i, (a, la, sa) in enumerate(keyed):
        for b, lb, sb in keyed[i + 1:]:
            # filtre rapide : deux noms proches ont presque les mêmes caractères et la même longueur
            if (la ^ lb).bit_count() > 4 or abs(len(a) - len(b)) > 3:
                continue
            if difflib.SequenceMatcher(None, a, b).ratio() >= threshold:
                out.append(Issue("Avertissement", None, "", (
                    f"Noms très proches : « {sa.name} » et « {sb.name} ». Ils sont comptés comme deux étudiants ; "
                    f"s'il s'agit de la même personne qui a corrigé son nom, supprimez la réponse en trop.")))
    return out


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
    """Colonnes « Choix k » (k -> en-tête) et problèmes : colonnes manquantes (erreur) ou en trop."""
    found: dict[int, str] = {}
    for c in columns:
        k = choice_number(c)
        if k and k not in found:
            found[k] = c
    issues = []
    missing = [k for k in range(1, n_prefs + 1) if k not in found]
    extra = sorted(k for k in found if k > n_prefs)
    if missing:
        issues.append(Issue("Erreur", 1, "", (
            f"Nombre de préférences incorrect : {n_prefs} colonnes « Choix 1 » … « Choix {n_prefs} » sont "
            f"attendues, {len([k for k in found if k <= n_prefs])} trouvée(s). Manquante(s) : "
            + ", ".join(f"Choix {k}" for k in missing) + ".")))
    if extra:
        issues.append(Issue("Avertissement", 1, "", (
            f"Colonnes en trop ignorées (le nombre de préférences configuré est {n_prefs}) : "
            + ", ".join(found[k] for k in extra) + ".")))
    return found, issues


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
                                                f"Choix {seen[name]} ({sid}).{note}"))
            prefs.append("" if tolerate_duplicates else name)
            continue
        seen[name] = k
        prefs.append(name)
    return prefs, issues


@dataclass
class _Answer:
    """Une ligne valide du fichier : l'étudiant, l'horodatage de sa réponse et son numéro de ligne."""
    student: Student
    stamp: object
    row: int


def keep_one_answer_per_student(answers: list[_Answer], time_col: str | None,
                                id_col: str, by_name: bool = False) -> tuple[list[Student], list[Issue]]:
    """Un même numéro d'étudiant sur plusieurs lignes : c'est le même étudiant qui a répondu plusieurs fois.

    La réponse la plus récente est gardée si un horodatage existe (avertissement), sinon c'est une
    erreur. Le nom ne compte pas : un étudiant qui corrige l'orthographe de son nom reste le même.
    """
    by_id: dict[str, list[_Answer]] = {}
    for a in answers:
        by_id.setdefault(a.student.id, []).append(a)
    students, issues = [], []
    for sid, group in by_id.items():
        kept = group[0]
        if len(group) > 1:
            rows = [a.row for a in group]
            who = f"Étudiant « {group[0].student.name or sid} »" if by_name else f"Numéro d'étudiant « {sid} »"
            where = f"{who} présent {len(group)} fois (lignes {', '.join(map(str, rows))})"
            names = list({norm(a.student.name): a.student.name for a in group if a.student.name}.values())
            names_note = (f" Noms saisis : {' / '.join(names)} ; si ce sont deux personnes, l'une d'elles s'est "
                          f"trompée de numéro.") if len(names) > 1 else ""
            if time_col:
                for a in group[1:]:
                    if not pd.isna(a.stamp) and (pd.isna(kept.stamp) or a.stamp >= kept.stamp):
                        kept = a
                issues.append(Issue("Avertissement", rows[-1], id_col, (
                    f"{where} : la dernière réponse (selon « {time_col} ») est conservée.{names_note}")))
            else:
                issues.append(Issue("Erreur", rows[-1], id_col, (
                    f"{where} et aucune colonne horodatage pour choisir la réponse à conserver.{names_note}")))
        students.append(kept.student)
    return students, issues


def homonym_notices(students: list[Student]) -> list[Issue]:
    """Signale les étudiants distincts (numéros différents) qui portent le même nom."""
    by_name: dict[str, list[Student]] = {}
    for s in students:
        if s.name:
            by_name.setdefault(norm(s.name), []).append(s)
    return [Issue("Avertissement", None, "", (
        f"Homonymes : « {group[0].name} » correspond à {len(group)} numéros d'étudiant "
        f"({', '.join(s.id for s in group)}). Ce sont des étudiants distincts ; ils sont distingués par leur "
        f"numéro partout dans l'application et les exports."))
        for group in by_name.values() if len(group) > 1]


def validate(path: str | Path, cfg: Config, tolerate_duplicates: bool = False) -> ValidationResult:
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
    found, issues = find_choice_columns(columns, N)
    res.issues += issues
    res.choice_columns = [found[k] for k in range(1, N + 1) if k in found]
    ident = detect_identity(columns)
    name_cols = [ident[k] for k in ("nom", "prenom") if k in ident]
    id_col = res.id_column = ident.get("id", "")
    # sans colonne de numéro, un numéro est généré à partir du nom (à défaut : de l'e-mail)
    key_cols = name_cols or ([ident["email"]] if "email" in ident else [])
    if not id_col and not key_cols:
        res.issues.append(Issue("Erreur", 1, "", (
            f"Impossible d'identifier les étudiants : ni colonne « {ID_HEADER} » (aussi reconnus : « N° étudiant », "
            f"« ID », « Matricule », « Student ID »), ni colonnes « Nom » / « Prénom ».")))
        return res
    res.generated_ids = not id_col
    if len(res.choice_columns) < N:                              # colonnes manquantes : inutile de lire les lignes
        return res
    key_col = ", ".join(key_cols)
    generated: dict[str, str] = {}
    info_cols = [ident[k] for k in ("nom", "prenom", "email") if k in ident]
    time_col = ident.get("time")

    # --- lignes -------------------------------------------------------------------------
    canon = {norm(n): n for n in cfg.group_names}
    answers: list[_Answer] = []
    for record in df.to_dict("records"):
        rown = int(record["__row__"])
        if all(not clean(record[c]) for c in columns):           # ligne entièrement vide
            continue
        name = " ".join(filter(None, (clean(record[c]) for c in name_cols)))
        if res.generated_ids:
            key = " ".join(filter(None, (clean(record[c]) for c in key_cols)))
            if not key:
                res.issues.append(Issue("Erreur", rown, key_col, "Nom de l'étudiant manquant."))
                continue
            sid, who = generated_id(key, generated), key
        else:
            sid = who = clean_id(record[id_col])
            if not sid:
                res.issues.append(Issue("Erreur", rown, id_col,
                                        f"Numéro d'étudiant manquant{f' ({name})' if name else ''}."))
                continue
            if (problem := check_student_id(sid)):
                res.issues.append(Issue("Erreur", rown, id_col, (
                    f"Numéro d'étudiant « {sid} » invalide{f' ({name})' if name else ''} : {problem}.")))
                continue
        prefs, issues = parse_prefs([clean(record[c]) for c in res.choice_columns], res.choice_columns, canon,
                                    who, rown, tolerate_duplicates)
        res.issues += issues
        if any(i.severity == "Erreur" for i in issues):
            continue
        stamp = pd.to_datetime(record[time_col], errors="coerce", dayfirst=True) if time_col else pd.NaT
        answers.append(_Answer(Student(sid, {c: clean(record[c]) for c in info_cols}, prefs, name), stamp, rown))
    res.students, issues = keep_one_answer_per_student(answers, time_col, id_col or key_col, by_name=res.generated_ids)
    res.issues += issues
    if res.generated_ids:
        if res.students:
            res.issues.append(Issue("Avertissement", 1, "", (
                f"Aucune colonne « {ID_HEADER} » : un numéro à 8 chiffres a été généré pour chaque étudiant à partir "
                f"de « {key_col} ». Deux lignes portant le même nom sont donc traitées comme le même étudiant, et "
                f"deux vrais homonymes ne peuvent pas être distingués : ajoutez une colonne de numéros si possible.")))
        res.issues += similar_name_notices(res.students)
    else:
        res.issues += homonym_notices(res.students)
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
    """Modèle Excel à remplir (numéro d'étudiant, Nom, Prénom, Choix 1..N) + feuille des groupes autorisés."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Préférences"
    ws.append([ID_HEADER, "Nom", "Prénom"] + [f"Choix {k}" for k in range(1, cfg.n_prefs + 1)])
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="EAF1FB")
    ws.append(["12345678", "Dupont", "Marie"] + cfg.group_names[:cfg.n_prefs])
    for i, w in enumerate([20, 18, 18] + [28] * cfg.n_prefs, 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = w
    wg = wb.create_sheet("Groupes autorisés")
    wg.append(["Groupe", "Capacité"])
    for g in cfg.groups:
        wg.append([g.name, g.capacity])
    wg.column_dimensions["A"].width = 50
    wb.save(path)
