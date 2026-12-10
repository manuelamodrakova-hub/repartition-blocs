"""Paramètres de l'optimisation (onglets General / Personalisation) et des priorités."""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from datetime import date
from pathlib import Path

from .solver import COST_FUNCTIONS

MAX_BLOCS = 12
MAX_PREFS = 20
DEFAULT_PRIORITY_WEIGHT = 3.0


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
        d = dict(d)
        d["groups"] = [Group(**g) for g in d.get("groups", [])]
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in d.items() if k in known})

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "Config":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


@dataclass
class Priorities:
    """Étudiants prioritaires : identifiant -> poids (le coût de leurs choix est multiplié par ce poids)."""
    default_weight: float = DEFAULT_PRIORITY_WEIGHT
    weights: dict[str, float] = field(default_factory=dict)      # vide par défaut
    # Garantie (contrainte dure) : chaque prioritaire obtient, à chaque bloc, un choix de rang <= guarantee_rank.
    # 0 = pas de garantie (simple pondération).
    guarantee_rank: int = 0

    def validate(self, cfg: "Config") -> list[str]:
        errs = []
        if self.guarantee_rank < 0:
            errs.append("Le rang garanti ne peut pas être négatif.")
        elif self.guarantee_rank:
            if self.guarantee_rank > cfg.n_prefs:
                errs.append(f"Le rang garanti ({self.guarantee_rank}) dépasse le nombre de préférences "
                            f"({cfg.n_prefs}).")
            if self.guarantee_rank < cfg.n_blocs:
                errs.append(f"Le rang garanti ({self.guarantee_rank}) doit être au moins égal au nombre de "
                            f"blocs ({cfg.n_blocs}) : un groupe différent est suivi à chaque bloc.")
        return errs

    def to_dict(self) -> dict:
        return {"default_weight": self.default_weight, "weights": self.weights,
                "guarantee_rank": self.guarantee_rank}

    @classmethod
    def from_dict(cls, d: dict) -> "Priorities":
        return cls(float(d.get("default_weight", DEFAULT_PRIORITY_WEIGHT)), dict(d.get("weights", {})),
                   int(d.get("guarantee_rank", 0)))
