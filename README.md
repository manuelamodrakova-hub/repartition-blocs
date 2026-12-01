# Répartition de blocs

Application Windows (Python + PySide6) qui répartit des étudiants dans des groupes, sur un ou plusieurs
blocs, à partir de leurs préférences classées. Optimisation exacte (HiGHS).

> Travail en cours — voir [PROGRESS.md](PROGRESS.md).

## Installation (développement)

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest
```

`requirements.lock.txt` contient la liste complète des versions utilisées.

## Données personnelles

Ce dépôt ne contient aucune donnée réelle. Les fichiers Excel/CSV/ZIP/PDF sont ignorés par git
(voir `.gitignore`) ; les jeux de test sont synthétiques.
