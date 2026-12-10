"""État partagé entre les pages + mémorisation de la dernière configuration."""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

from repartition.config import Config, Priorities
from repartition.pipeline import RunData
from repartition.validation import ValidationResult


def appdata_dir() -> Path:
    override = os.environ.get("REPARTITION_APPDATA")
    if override:
        base = Path(override)
    elif sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home())) / "RepartitionBlocs"
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support" / "RepartitionBlocs"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "RepartitionBlocs"
    base.mkdir(parents=True, exist_ok=True)
    return base


def last_config_path() -> Path:
    return appdata_dir() / "last_config.json"


def load_last_config() -> Config:
    """Dernière configuration mémorisée.

    Lève `FileNotFoundError` s'il n'y en a pas, `OSError` si le fichier est illisible et `ValueError`
    si son contenu n'est pas une configuration valide : l'appelant décide quoi afficher.
    """
    cfg = Config.load(last_config_path())
    errs = cfg.validate()
    if errs:
        raise ValueError("Dernière configuration invalide : " + " ".join(errs))
    return cfg


def save_last_config(cfg: Config) -> str:
    """Mémorise la configuration ; retourne un message d'erreur (chaîne vide si tout va bien)."""
    try:
        cfg.save(last_config_path())
    except OSError as e:
        return f"La configuration n'a pas pu être mémorisée ({e})."
    return ""


@dataclass
class AppState:
    cfg: Config = field(default_factory=Config)      # vierge au démarrage
    priorities: Priorities = field(default_factory=Priorities)
    source_path: str = ""
    tolerate_duplicates: bool = False
    id_strategy: str = ""
    validation: ValidationResult | None = None
    run: RunData | None = None
    notice: str = ""                 # avertissement non bloquant à afficher (ex. mémorisation impossible)

    def reset_all(self) -> None:
        """Retour à l'état initial : configuration vierge et aucune donnée."""
        self.cfg = Config()
        self.tolerate_duplicates = False
        self.id_strategy = ""
        self.priorities = Priorities()
        self.reset_data()

    def reset_data(self) -> None:
        self.source_path = ""
        self.validation = None
        self.run = None
        self.priorities = Priorities(default_weight=self.priorities.default_weight)
