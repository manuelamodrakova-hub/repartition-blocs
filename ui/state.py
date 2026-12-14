"""État partagé entre les pages, mémorisation de la dernière configuration, préréglages, ressources."""
from __future__ import annotations

import os
import re
import shutil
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


def resource_path(relative: str) -> Path:
    """Fichier livré avec l'application (ex. le guide) : dossier du projet, ou dossier temporaire de PyInstaller."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / relative


# --- dernière configuration -------------------------------------------------------------------------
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


# --- préréglages (configurations nommées, listées sur l'écran d'accueil) ----------------------------
def presets_dir() -> Path:
    d = appdata_dir() / "presets"
    d.mkdir(parents=True, exist_ok=True)
    return d


def preset_name(name: str) -> str:
    """Nom de préréglage utilisable comme nom de fichier (lève `ValueError` s'il est vide)."""
    clean = re.sub(r"[^\w\- .()]", "_", name, flags=re.UNICODE).strip(" .")
    if not clean:
        raise ValueError("Le nom du préréglage est vide.")
    return clean[:80]


def preset_path(name: str) -> Path:
    return presets_dir() / f"{preset_name(name)}.json"


def list_presets() -> list[str]:
    """Noms des préréglages enregistrés, par ordre alphabétique. Un fichier déposé à la main dont le nom ne
    survivrait pas à `preset_name` (« a+b », « .caché ») est ignoré : il serait listé sans pouvoir être ouvert
    ni supprimé."""
    stems = (p.stem for p in presets_dir().glob("*.json"))
    return sorted((s for s in stems if s and preset_name(s) == s), key=str.casefold)


def save_preset(name: str, cfg: Config) -> str:
    """Enregistre la configuration sous ce nom ; retourne le nom effectivement utilisé."""
    p = preset_path(name)
    cfg.save(p)
    return p.stem


def load_preset(name: str) -> Config:
    """Lève `OSError` ou `ValueError` (voir `Config.load`)."""
    cfg = Config.load(preset_path(name))
    errs = cfg.validate()
    if errs:
        raise ValueError("Préréglage invalide : " + " ".join(errs))
    return cfg


def delete_preset(name: str) -> None:
    preset_path(name).unlink(missing_ok=True)


# --- archive rouverte ---------------------------------------------------------------------------
def clear_archive_dir() -> None:
    """Supprime la copie du fichier source d'une archive rouverte (données d'étudiants dans le profil utilisateur) :
    à chaque ouverture, au retour à l'accueil et à la fermeture de l'application."""
    d = appdata_dir() / "archive_ouverte"
    if d.is_symlink():
        raise OSError(f"{d} est un lien : refusé.")
    if d.exists():
        shutil.rmtree(d, ignore_errors=True)


def archive_dir() -> Path:
    """Dossier où est extrait le fichier source d'une archive rouverte (vidé à chaque ouverture)."""
    clear_archive_dir()
    d = appdata_dir() / "archive_ouverte"
    d.mkdir(parents=True, exist_ok=True)
    return d


@dataclass
class AppState:
    cfg: Config = field(default_factory=Config)      # vierge au démarrage
    priorities: Priorities = field(default_factory=Priorities)
    source_path: str = ""
    tolerate_duplicates: bool = False
    validation: ValidationResult | None = None
    run: RunData | None = None
    notice: str = ""                 # avertissement non bloquant à afficher (ex. mémorisation impossible)

    def reset_all(self) -> None:
        """Retour à l'état initial : configuration vierge et aucune donnée."""
        self.cfg = Config()
        self.reset_data()

    def reset_data(self) -> None:
        self.source_path = ""
        self.tolerate_duplicates = False
        self.validation = None
        self.run = None
        self.priorities = Priorities()
        self.notice = ""
