"""Paramètres de l'optimisation (onglets General / Personalisation) et des priorités."""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from datetime import date
from pathlib import Path

from .solver import COST_FUNCTIONS

MAX_BLOCS = 12
MAX_PREFS = 20


@dataclass
class Group:
    name: str
    capacity: int


def _default_groups() -> list[Group]:
    base = [("Locomoteur", 15), ("Dermatologie", 9), ("Réhabilitation et réhabilitation gériatrique", 15),
            ("Gynécologie", 8), ("Chirurgie", 45), ("Médecine interne", 39), ("Neurologie", 15),
            ("ORL", 15), ("Pédiatrie", 30), ("Psychiatrie", 30), ("Unisanté", 15),
            ("Urgences/Radiologie", 30)]
    return [Group(n, c) for n, c in base]


@dataclass
class Config:
    title: str = "Répartition de blocs"
    n_blocs: int = 1                       # « Numero de Blocs »
    n_prefs: int = 8                       # nombre de préférences par étudiant
    groups: list[Group] = field(default_factory=list)       # vide par défaut (voir Config.example)
    bloc_labels: list[str] = field(default_factory=list)       # Personalisation
    bloc_starts: list[str] = field(default_factory=list)       # ISO yyyy-mm-dd ou ""
    bloc_ends: list[str] = field(default_factory=list)
    cost_function: str = "Rang au carré"   # Personalisation > Avancé
    time_limit: int = 120                  # secondes

    @classmethod
    def example(cls) -> "Config":
        """Configuration d'exemple (12 groupes, 1 bloc, 8 préférences)."""
        return cls(groups=_default_groups())

    # -- helpers -------------------------------------------------------------------------
    def bloc_label(self, t: int) -> str:
        if t < len(self.bloc_labels) and self.bloc_labels[t].strip():
            return self.bloc_labels[t].strip()
        return f"Bloc {t + 1}"

    def bloc_dates(self, t: int) -> str:
        s = self.bloc_starts[t] if t < len(self.bloc_starts) else ""
        e = self.bloc_ends[t] if t < len(self.bloc_ends) else ""
        fmt = lambda x: date.fromisoformat(x).strftime("%d.%m.%Y") if x else ""
        if s and e:
            return f"{fmt(s)} – {fmt(e)}"
        return fmt(s) or fmt(e)

    def bloc_title(self, t: int) -> str:
        d = self.bloc_dates(t)
        return f"{self.bloc_label(t)} ({d})" if d else self.bloc_label(t)

    @property
    def group_names(self) -> list[str]:
        return [g.name for g in self.groups]

    @property
    def capacities(self) -> list[int]:
        return [g.capacity for g in self.groups]

    def validate(self) -> list[str]:
        """Liste de messages d'erreur (vide si la configuration est valide)."""
        errs = []
        names = [g.name.strip() for g in self.groups]
        if not self.groups:
            errs.append("Ajoutez au moins un groupe.")
        if any(not n for n in names):
            errs.append("Tous les groupes doivent avoir un nom.")
        low = [n.casefold() for n in names if n]
        dup = sorted({n for n in low if low.count(n) > 1})
        if dup:
            errs.append("Noms de groupes en double : " + ", ".join(dup) + ".")
        if any(g.capacity < 1 for g in self.groups):
            errs.append("Chaque groupe doit avoir une capacité d'au moins 1.")
        if not (1 <= self.n_blocs <= MAX_BLOCS):
            errs.append(f"Le nombre de blocs doit être compris entre 1 et {MAX_BLOCS}.")
        if not (1 <= self.n_prefs <= MAX_PREFS):
            errs.append(f"Le nombre de préférences doit être compris entre 1 et {MAX_PREFS}.")
        if self.n_prefs > len(self.groups):
            errs.append(f"Le nombre de préférences ({self.n_prefs}) ne peut pas dépasser le nombre de "
                        f"groupes ({len(self.groups)}).")
        if self.n_blocs > len(self.groups):
            errs.append("Il faut au moins autant de groupes que de blocs.")
        for t in range(self.n_blocs):
            s = self.bloc_starts[t] if t < len(self.bloc_starts) else ""
            e = self.bloc_ends[t] if t < len(self.bloc_ends) else ""
            try:
                for d in (s, e):
                    if d:
                        date.fromisoformat(d)
            except ValueError:
                errs.append(f"{self.bloc_label(t)} : date invalide (format attendu : AAAA-MM-JJ).")
                continue
            if s and e and e < s:
                errs.append(f"{self.bloc_label(t)} : la date de fin précède la date de début.")
        if self.cost_function not in COST_FUNCTIONS:
            errs.append("Fonction de coût inconnue.")
        return errs

    # -- (dé)sérialisation ----------------------------------------------------------------
    def to_dict(self) -> dict:
        d = asdict(self)
        d["groups"] = [asdict(g) for g in self.groups]
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Config":
        """Construit une configuration à partir d'un dictionnaire (JSON).

        Les clés inconnues sont ignorées (compatibilité entre versions) ; une valeur du mauvais type
        lève `ValueError` avec le nom du champ, plutôt que de produire une configuration incohérente.
        """
        if not isinstance(d, dict):
            raise ValueError("Configuration invalide : un objet JSON est attendu.")
        cfg = cls()
        try:
            cfg.groups = [Group(str(g["name"]), int(g["capacity"])) for g in d.get("groups", [])]
        except (KeyError, TypeError, ValueError) as e:
            raise ValueError("Configuration invalide : chaque groupe doit avoir un nom (« name ») et une "
                             "capacité entière (« capacity »).") from e
        for key, kind in (("title", str), ("cost_function", str), ("n_blocs", int), ("n_prefs", int),
                          ("time_limit", int)):
            if key in d:
                if isinstance(d[key], bool) or not isinstance(d[key], (str, int, float)):
                    raise ValueError(f"Configuration invalide : champ « {key} ».")
                try:
                    setattr(cfg, key, kind(d[key]))
                except ValueError as e:
                    raise ValueError(f"Configuration invalide : champ « {key} ».") from e
        for key in ("bloc_labels", "bloc_starts", "bloc_ends"):
            if key in d:
                if not isinstance(d[key], list):
                    raise ValueError(f"Configuration invalide : champ « {key} » (liste attendue).")
                setattr(cfg, key, ["" if v is None else str(v) for v in d[key]])
        return cfg

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "Config":
        """Lit un fichier JSON ; lève `OSError` (fichier illisible) ou `ValueError` (contenu invalide)."""
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except UnicodeDecodeError as e:
            raise ValueError("Configuration invalide : le fichier n'est pas un texte UTF-8.") from e
        except json.JSONDecodeError as e:
            raise ValueError(f"Configuration invalide : JSON illisible (ligne {e.lineno}).") from e
        return cls.from_dict(data)


@dataclass
class Priorities:
    """Étudiants prioritaires : une garantie, pas un poids.

    Chaque étudiant de la liste obtient, à chaque bloc, un choix de rang <= `guarantee_rank` (contrainte
    dure ; 1 = premier choix). Si c'est impossible, le calcul s'arrête et explique pourquoi. Liste vide par
    défaut : tout le monde est traité de la même façon.
    """
    students: list[str] = field(default_factory=list)      # identifiants des étudiants prioritaires
    guarantee_rank: int = 1

    @property
    def active(self) -> bool:
        return bool(self.students)

    def validate(self, cfg: "Config") -> list[str]:
        if not self.students:
            return []
        errs = []
        if self.guarantee_rank < 1:
            errs.append("Le rang garanti doit être au moins 1 (premier choix).")
        if self.guarantee_rank > cfg.n_prefs:
            errs.append(f"Le rang garanti ({self.guarantee_rank}) dépasse le nombre de préférences ({cfg.n_prefs}).")
        if self.guarantee_rank < cfg.n_blocs:
            errs.append(f"Le rang garanti ({self.guarantee_rank}) doit être au moins égal au nombre de "
                        f"blocs ({cfg.n_blocs}) : un groupe différent est suivi à chaque bloc.")
        return errs

    def to_dict(self) -> dict:
        return {"students": list(self.students), "guarantee_rank": self.guarantee_rank}

    @classmethod
    def from_dict(cls, d: dict) -> "Priorities":
        """Lit un dictionnaire (JSON) ; accepte aussi l'ancien format « weights » (identifiant -> poids)."""
        try:
            if "students" in d:
                students = [str(s) for s in list(d["students"])]
            else:
                students = [str(k) for k in dict(d.get("weights", {}))]
            rank = int(d.get("guarantee_rank", 1))
            return cls(students, rank if rank >= 1 else 1)
        except (AttributeError, TypeError, ValueError) as e:
            raise ValueError("Priorités invalides : liste d'identifiants et rang garanti entier attendus.") from e
