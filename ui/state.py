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


def load_last_config() -> Config:
    p = appdata_dir() / "last_config.json"
    try:
        cfg = Config.load(p)
        if not cfg.validate():
            return cfg
    except Exception:
        pass
    return Config()


def save_last_config(cfg: Config) -> None:
    try:
        cfg.save(appdata_dir() / "last_config.json")
    except OSError:
        pass


@dataclass
class AppState:
    cfg: Config = field(default_factory=Config)      # vierge au démarrage
    priorities: Priorities = field(default_factory=Priorities)
    source_path: str = ""
    tolerate_duplicates: bool = False
    id_strategy: str = ""
    validation: ValidationResult | None = None
    run: RunData | None = None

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
