# PROGRESS — Répartition de blocs (application Windows)

> Fichier de suivi : mis à jour à chaque étape. Si la session s'arrête, reprendre à « Prochaine étape ».

## Objectif

Application de bureau Windows (Python + PySide6) pour répartir des étudiants dans des groupes sur un ou
plusieurs blocs, à partir de leurs préférences classées.

Parcours : Configuration (General / Personalisation) → Générer formulaire (Google Forms, Apps Script)
**ou** Données étudiantes (upload Excel validé) → Priorités → Répartition → téléchargements
(Excel de répartition, PDF de statistiques, ZIP de reproductibilité).

## Décisions

| Sujet | Décision |
|---|---|
| Interface | PySide6 (Qt), application locale, une seule personne à la fois |
| Optimisation | Modèle exact en nombres entiers, résolu par HiGHS (`scipy.optimize.milp`) |
| Formulaire | Google Forms : script Apps Script généré (grille « une réponse par colonne » = pas de doublon) |
| Identité dans les résultats | Noms réels dans l'Excel final |
| Doublons de choix dans le fichier | Rejetés par défaut, case « tolérer » (le doublon est ignoré) |
| Fonction de coût par défaut | « Rang au carré » (aussi : « Rang », « Exponentielle ») |
| Configuration | Groupes d'exemple préremplis, dernière configuration mémorisée |
| Contraintes individuelles Imposé/Interdit | Hors périmètre pour l'instant |
| Langue | Français |
| Données | Aucune donnée réelle dans le dépôt (voir `.gitignore`) ; données de test synthétiques |

## Validation de référence

Sur les vraies données du projet (251 étudiants, 12 groupes, 1 bloc, 8 préférences) le solveur trouve
exactement l'optimum du classeur Excel (coût 348 avec la fonction « Rang »). 400 étudiants × 4 blocs
se résolvent en moins d'une seconde.

## État d'avancement

- [x] Environnement Python + dépôt git
- [x] Cœur : configuration, solveur, tests
- [x] Cœur : validation du fichier d'entrée
- [x] Cœur : pipeline + statistiques
- [x] Exports : Excel, PDF, ZIP de reproductibilité
- [x] Générateur de formulaire Google (Apps Script + guide)
- [ ] Interface : pages Configuration, Choix, Formulaire
- [ ] Interface : Données, Priorités, Répartition
- [ ] Empaquetage `.exe` (PyInstaller)
- [ ] Documentation (README)

## Journal

- Dépôt créé ; environnement `.venv` (voir `requirements.txt`, versions complètes dans `requirements.lock.txt`).
- Config + solveur MILP + 23 tests (pytest) : OK.
- Validation du fichier d'entrée (Excel/CSV, en-têtes Google Forms, doublons, capacité) + 24 tests : OK.
- Pipeline (journal, environnement) + statistiques + 5 tests : 52 tests au total, tous verts.
- Export Excel (2 feuilles), archive ZIP de reproductibilité (`reproduce.py` testé : rejoue le solveur et compare l'objectif), générateur de formulaire Google (script Apps Script + guide ; **script jamais exécuté dans Google, à vérifier au premier usage**) : 61 tests verts.
- Rapport PDF (5-6 pages A4 : synthèse, distribution des rangs, groupes, préférences, blocs, tableau par groupe), vérifié visuellement : 65 tests verts.

## Prochaine étape

Interface PySide6 : `ui/` contient déjà state, style, widgets, page Configuration ; reste Choix, Formulaire, Données, Priorités, Répartition, fenêtre principale, `app.py`, tests offscreen.

## Notes

- Le dépôt ne doit jamais contenir de noms d'étudiants (voir `.gitignore`).
- Fichiers de départ hors dépôt : classeur Excel `repartition-de-groupes.xlsx` et macro `Repartition.bas`
  (un dossier au-dessus) ; l'application reprend le même modèle.
