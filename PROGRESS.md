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
exactement l'optimum du classeur Excel (coût 348 avec la fonction « Rang »). 400 étudiants × 4 blocs se résolvent en
quelques secondes (jusqu'à une minute environ si les capacités sont très serrées).

## État d'avancement

- [x] Environnement Python + dépôt git
- [x] Cœur : configuration, solveur, tests
- [x] Cœur : validation du fichier d'entrée
- [x] Cœur : pipeline + statistiques
- [x] Exports : Excel, PDF, ZIP de reproductibilité
- [x] Générateur de formulaire Google (Apps Script + guide)
- [x] Interface : pages Configuration, Choix, Formulaire
- [x] Interface : Données, Priorités, Répartition
- [x] Empaquetage `.exe` (PyInstaller)
- [x] Documentation (README)

## Journal

- Dépôt créé ; environnement `.venv` (voir `requirements.txt`, versions complètes dans `requirements.lock.txt`).
- Config + solveur MILP + 23 tests (pytest) : OK.
- Validation du fichier d'entrée (Excel/CSV, en-têtes Google Forms, doublons, capacité) + 24 tests : OK.
- Pipeline (journal, environnement) + statistiques + 5 tests : 52 tests au total, tous verts.
- Export Excel (2 feuilles), archive ZIP de reproductibilité (`reproduce.py` testé : rejoue le solveur et compare l'objectif), générateur de formulaire Google (script Apps Script + guide ; **script jamais exécuté dans Google, à vérifier au premier usage**) : 61 tests verts.
- Rapport PDF (5-6 pages A4 : synthèse, distribution des rangs, groupes, préférences, blocs, tableau par groupe), vérifié visuellement : 65 tests verts.
- Interface PySide6 complète (assistant en 5 étapes, calcul dans un thread, 3 téléchargements) + 9 tests de parcours hors écran : 74 tests verts.
- `--selftest` + `RepartitionBlocs.spec` : paquet PyInstaller construit (`dist/RepartitionBlocs`, ~310 Mo), auto-test OK **dans l'exécutable** (solveur, Excel, PDF, ZIP) et fenêtre lancée et réactive. 75 tests verts. Captures d'écran vérifiées avec la vraie plateforme Windows.
- **PySide6 6.12.1 ne se charge pas sur cette machine** (DLL manquante) : version épinglée à 6.8.3. Le mode « offscreen » de Qt n'a pas de polices : pour des captures lisibles, utiliser la plateforme Windows (fenêtre déplacée hors écran).
- Distribution macOS préparée : `build_mac.sh`, `RepartitionBlocs.spec` (BUNDLE), `.github/workflows/build.yml` (Windows + macOS arm64) ; chemins de configuration multiplateformes. Dépôt privé `Corkman99/repartition-blocs` ; **CI verte (run 46823668998)** : tests + build + auto-test du paquet sur Windows et macOS (Apple Silicon). Le `.app` n'a toutefois **pas été lancé sur un vrai Mac** (seul l'auto-test sans interface a tourné sur le runner).

## Prochaine étape

Version 0.1 complète (Windows testé ; macOS préparé mais non testé). Pistes (voir README « Limites connues ») :
1. **Tester le script Google Apps Script dans Google** (jamais exécuté) et ajuster si besoin.
2. Contraintes individuelles Imposé / Interdit (existaient dans le classeur Excel).
3. Alléger encore le paquet (~265 Mo après retrait des fichiers Qt inutilisés ; piste principale : remplacer scipy
   par `highspy`) et/ou le signer ; éventuellement un installateur.
4. Lire les remarques libres / préférences de dates A-B-C du formulaire.
5. Tester sur les vraies données avec l'exécutable (le dépôt n'en contient aucune).

## Notes

- Le dépôt ne doit jamais contenir de noms d'étudiants (voir `.gitignore`).
- Thème clair forcé (`setColorScheme(Light)`) : sinon le mode sombre de Windows rend les barres de défilement noires.
- Fichiers de départ hors dépôt : classeur Excel `repartition-de-groupes.xlsx` et macro `Repartition.bas`
  (un dossier au-dessus) ; l'application reprend le même modèle.
- 2026-12-10 : solveur v1.1 — groupe hors préférences toujours possible (dernier recours, nombre minimisé, rang N+1 ; pas d'option), rang garanti des prioritaires (contrainte dure, diagnostic si infaisable). Résolution par étapes (A hors liste, B coût). Minimax essayé puis retiré (trop lent à 400 étudiants × 4 blocs). Options exposées dans l'interface et l'archive de reproductibilité. Documentation réécrite en LaTeX avec pseudo-code (ALGORITHME.md). 86 tests.
