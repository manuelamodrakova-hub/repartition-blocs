"""Lecture et validation du fichier Excel/CSV des préférences étudiantes."""
from __future__ import annotations

import difflib
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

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


@dataclass
class Issue:
    severity: str          # "Erreur" | "Avertissement"
    row: int | None        # numéro de ligne dans le fichier (1 = en-tête)
    column: str
    message: str


@dataclass
class Student:
    id: str
    info: dict[str, str]           # colonnes d'identité (Nom, Prénom, e-mail...)
    prefs: list[str]               # noms de groupes canoniques (chaîne vide si manquant)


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


def detect_identity(columns: list[str]) -> dict[str, str]:
    """Colonnes d'identité détectées : id, nom, prenom, email, time."""
    out = {}
    cols = [c for c in columns if c != "__row__"]
    if (c := _find(cols, "id", "code", "identifiant", "matricule", "numero etudiant", exact=True)):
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


def validate(path: str | Path, cfg: Config, id_strategy: str | None = None,
             tolerate_duplicates: bool = False) -> ValidationResult:
    res = ValidationResult(path=str(path))
    try:
        df, sheet = read_table(path)
    except Exception as e:                                       # fichier illisible
        res.issues.append(Issue("Erreur", None, "", f"Impossible de lire le fichier : {e}"))
        return res
    res.sheet, res.raw = sheet, df
    res.n_rows = len(df)
    N = cfg.n_prefs
    columns = [c for c in df.columns if c != "__row__"]

    # --- colonnes de choix -----------------------------------------------------------------
    found: dict[int, str] = {}
    for c in columns:
        k = choice_number(c)
        if k and k not in found:
            found[k] = c
    missing = [k for k in range(1, N + 1) if k not in found]
    extra = sorted(k for k in found if k > N)
    if missing:
        res.issues.append(Issue("Erreur", 1, "", (
            f"Nombre de préférences incorrect : {N} colonnes « Choix 1 » … « Choix {N} » sont attendues, "
            f"{len([k for k in found if k <= N])} trouvée(s). Manquante(s) : "
            + ", ".join(f"Choix {k}" for k in missing) + ".")))
    if extra:
        res.issues.append(Issue("Avertissement", 1, "", (
            f"Colonnes en trop ignorées (le nombre de préférences configuré est {N}) : "
            + ", ".join(found[k] for k in extra) + ".")))
    res.choice_columns = [found[k] for k in range(1, N + 1) if k in found]

    # --- identification des étudiants -----------------------------------------------------
    ident = detect_identity(columns)
    strategies: dict[str, list[str]] = {}
    if "id" in ident:
        strategies[f"Colonne « {ident['id']} »"] = [ident["id"]]
    if "nom" in ident and "prenom" in ident:
        strategies[f"« {ident['nom']} » + « {ident['prenom']} »"] = [ident["nom"], ident["prenom"]]
    if "email" in ident:
        strategies[f"Colonne « {ident['email']} »"] = [ident["email"]]
    if not strategies:
        others = [c for c in columns if c not in found.values()]
        if others:
            strategies[f"Colonne « {others[0]} »"] = [others[0]]
    res.id_strategies = list(strategies)
    if not strategies:
        res.issues.append(Issue("Erreur", 1, "", "Aucune colonne d'identification des étudiants détectée "
                                                 "(attendu : ID/Code, Nom + Prénom ou e-mail)."))
        return res
    chosen = id_strategy if id_strategy in strategies else res.id_strategies[0]
    res.id_strategy = chosen
    id_cols = strategies[chosen]
    info_cols = [ident[k] for k in ("id", "nom", "prenom", "email") if k in ident]
    time_col = ident.get("time")
    if missing:
        return res

    # --- lignes -------------------------------------------------------------------------
    canon = {norm(n): n for n in cfg.group_names}
    names_norm = list(canon)
    students: dict[str, tuple[Student, object, int]] = {}
    dup_ids: dict[str, list[int]] = {}
    n_empty = 0
    for _, row in df.iterrows():
        rown = int(row["__row__"])
        if all(not clean(row[c]) for c in columns):
            n_empty += 1
            continue
        sid = " ".join(clean(row[c]) for c in id_cols).strip()
        if not sid:
            res.issues.append(Issue("Erreur", rown, ", ".join(id_cols), "Identifiant étudiant manquant."))
            continue
        prefs, row_ok, seen = [], True, {}
        for k in range(1, N + 1):
            col = found[k]
            raw = clean(row[col])
            if not raw:
                res.issues.append(Issue("Erreur", rown, col, f"Choix manquant ({sid})."))
                row_ok = False
                prefs.append("")
                continue
            name = canon.get(norm(raw))
            if name is None:
                sug = difflib.get_close_matches(norm(raw), names_norm, n=1, cutoff=0.6)
                hint = f" Vouliez-vous dire « {canon[sug[0]]} » ?" if sug else ""
                res.issues.append(Issue("Erreur", rown, col, f"Groupe inconnu « {raw} » ({sid}).{hint}"))
                row_ok = False
                prefs.append("")
                continue
            if name in seen:
                sev = "Avertissement" if tolerate_duplicates else "Erreur"
                note = " Le doublon sera ignoré." if tolerate_duplicates else ""
                res.issues.append(Issue(sev, rown, col, f"Doublon : « {name} » déjà choisi en "
                                                        f"Choix {seen[name]} ({sid}).{note}"))
                if not tolerate_duplicates:
                    row_ok = False
                prefs.append("" if tolerate_duplicates else name)
                continue
            seen[name] = k
            prefs.append(name)
        if not row_ok:
            continue
        stu = Student(sid, {c: clean(row[c]) for c in info_cols}, prefs)
        stamp = pd.to_datetime(row[time_col], errors="coerce", dayfirst=True) if time_col else None
        if sid in students:
            dup_ids.setdefault(sid, [students[sid][2]]).append(rown)
            if time_col and stamp is not None and not pd.isna(stamp) and \
                    (students[sid][1] is None or pd.isna(students[sid][1]) or stamp >= students[sid][1]):
                students[sid] = (stu, stamp, rown)
            elif not time_col:
                continue
        else:
            students[sid] = (stu, stamp, rown)
    for sid, rows in dup_ids.items():
        if time_col:
            res.issues.append(Issue("Avertissement", rows[-1], ", ".join(id_cols), (
                f"Étudiant « {sid} » présent {len(rows)} fois (lignes {', '.join(map(str, rows))}) : "
                f"la dernière réponse (selon « {time_col} ») est conservée.")))
        else:
            res.issues.append(Issue("Erreur", rows[-1], ", ".join(id_cols), (
                f"Étudiant « {sid} » présent {len(rows)} fois (lignes {', '.join(map(str, rows))}) et aucune "
                f"colonne horodatage pour choisir la réponse à conserver.")))
    res.students = [s for s, _, _ in students.values()]
    if not res.students and not res.errors:
        res.issues.append(Issue("Erreur", None, "", "Aucun étudiant trouvé dans le fichier."))

    # --- contrôles globaux -----------------------------------------------------------------
    if res.students:
        cap = sum(cfg.capacities)
        if cap < len(res.students):
            res.issues.append(Issue("Erreur", None, "", (
                f"Capacité totale insuffisante : {cap} places par bloc pour {len(res.students)} étudiants "
                f"(chaque étudiant doit avoir une place à chaque bloc). Corrigez les capacités dans l'étape "
                f"« Configuration ».")))
        few = [s.id for s in res.students if len({p for p in s.prefs if p}) < cfg.n_blocs]
        if few:
            res.issues.append(Issue("Erreur", None, "", (
                f"{len(few)} étudiant(s) ont moins de {cfg.n_blocs} choix valides distincts "
                f"(ex. {', '.join(few[:3])}).")))
    return res


def write_template(path: str | Path, cfg: Config) -> None:
    """Modèle Excel à remplir (Nom, Prénom, Choix 1..N) + feuille listant les groupes autorisés."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Préférences"
    ws.append(["Nom", "Prénom"] + [f"Choix {k}" for k in range(1, cfg.n_prefs + 1)])
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="EAF1FB")
    ws.append(["Dupont", "Marie"] + cfg.group_names[:cfg.n_prefs])
    for i, w in enumerate([18, 18] + [28] * cfg.n_prefs, 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = w
    wg = wb.create_sheet("Groupes autorisés")
    wg.append(["Groupe", "Capacité"])
    for g in cfg.groups:
        wg.append([g.name, g.capacity])
    wg.column_dimensions["A"].width = 50
    wb.save(path)
