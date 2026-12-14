# PROGRESS — Répartition de blocs (application Windows / macOS)

> Fichier de suivi : mis à jour à chaque étape. Si la session s'arrête, reprendre à « Prochaine étape ».

## Objectif

Application de bureau (Python + PySide6) pour répartir des étudiants dans des groupes à partir de leurs
préférences classées. Usage principal : une affectation par étudiant ; la répartition sur plusieurs blocs reste
disponible dans les options avancées.

Parcours : Accueil (nouvelle répartition, dernière configuration, préréglages, archive ZIP, guide) → Configuration
(groupes et places ; options avancées repliées) → Données étudiantes (fichier Excel/CSV validé) → Répartition
(étudiants prioritaires facultatifs, lancement, Excel / PDF / ZIP de reproductibilité).

## Décisions

| Sujet | Décision |
|---|---|
| Interface | PySide6 (Qt), application locale, une seule personne à la fois ; le moins d'options possible à l'écran |
| Optimisation | Modèle exact en nombres entiers, résolu par HiGHS (`highspy`) |
| Plusieurs blocs | Masqué par défaut (option avancée) ; le code reste général et testé |
| Identité des étudiants | Numéro d'étudiant (colonne « Numéro d'étudiant », « ID », « Matricule »…), sinon Nom + Prénom ; jamais l'e-mail |
| Priorités | Garantie seulement (rang garanti ≤ K, contrainte dure) ; plus de poids. Le solveur garde un paramètre `weights` non exposé |
| Doublons de choix dans le fichier | Rejetés par défaut ; bouton « Ignorer les choix en double » sur le bandeau d'erreur |
| Reproductibilité | Départage déterministe (hachage identifiant/groupe/bloc) : même affectation à chaque relance |
| Formulaire Google | Retiré (jamais testé dans Google) |
| Fonction de coût par défaut | « Rang au carré » (aussi : « Rang », « Exponentielle ») |
| Configuration | Vierge au démarrage ; bouton « Exemple » ; dernière configuration mémorisée ; préréglages nommés |
| Contraintes individuelles Imposé/Interdit | Hors périmètre pour l'instant |
| Intégration continue | Pull request : pyright + pytest sur Ubuntu seulement ; `main` et tags : vérifications + construction Windows/macOS |
| Langue | Français |
| Données | Aucune donnée réelle dans le dépôt (voir `.gitignore`) ; données de test synthétiques |

## Validation de référence

Sur les vraies données du projet (251 étudiants, 12 groupes, 1 bloc, 8 préférences) le solveur trouve
exactement l'optimum du classeur Excel (coût 348 avec la fonction « Rang »). Avec le départage : 251 × 1 en 0,4 s ;
400 étudiants × 4 blocs en 1 s (5 s si les places sont très serrées).

## État d'avancement

- [x] Environnement Python (uv) + dépôt git
- [x] Cœur : configuration, solveur, tests
- [x] Cœur : validation du fichier d'entrée
- [x] Cœur : pipeline + statistiques
- [x] Exports : Excel, PDF, ZIP de reproductibilité (écriture et relecture)
- [x] Interface : accueil, Configuration, Données, Répartition
- [x] Empaquetage `.exe` / `.app` (PyInstaller, GitHub Actions)
- [x] Documentation (README, guide affiché dans l'application, fonctionnalités, algorithme)
- [x] Vérification des types (pyright)

## Journal

- Dépôt créé ; environnement `.venv` créé par `uv sync` (dépendances dans `pyproject.toml`, versions figées dans `uv.lock`).
- Config + solveur MILP + 23 tests (pytest) : OK.
- Validation du fichier d'entrée (Excel/CSV, en-têtes Google Forms, doublons, capacité) + 24 tests : OK.
- Pipeline (journal, environnement) + statistiques + 5 tests : 52 tests au total, tous verts.
- Export Excel (2 feuilles), archive ZIP de reproductibilité (`reproduce.py` testé : rejoue le solveur et compare l'objectif), générateur de formulaire Google (script Apps Script + guide) : 61 tests verts.
- Rapport PDF (5-6 pages A4 : synthèse, distribution des rangs, groupes, préférences, blocs, tableau par groupe), vérifié visuellement : 65 tests verts.
- Interface PySide6 complète (assistant en 5 étapes, calcul dans un thread, 3 téléchargements) + 9 tests de parcours hors écran : 74 tests verts.
- `--selftest` + `RepartitionBlocs.spec` : paquet PyInstaller construit (`dist/RepartitionBlocs`, ~310 Mo), auto-test OK **dans l'exécutable** (solveur, Excel, PDF, ZIP) et fenêtre lancée et réactive. 75 tests verts. Captures d'écran vérifiées avec la vraie plateforme Windows.
- **PySide6 6.12.1 ne se charge pas sur cette machine** (DLL manquante) : version épinglée à 6.8.3. Le mode « offscreen » de Qt n'a pas de polices : pour des captures lisibles, utiliser la plateforme Windows (fenêtre déplacée hors écran).
- Distribution macOS préparée : `RepartitionBlocs.spec` (BUNDLE), `.github/workflows/build.yml` (Windows + macOS arm64) ; chemins de configuration multiplateformes. Dépôt privé `manuelamodrakova-hub/repartition-blocs` (anciennement `Corkman99/repartition-blocs`) ; **CI verte (run 46823668998)** : tests + build + auto-test du paquet sur Windows et macOS (Apple Silicon). Le `.app` n'a toutefois **pas été lancé sur un vrai Mac** (seul l'auto-test sans interface a tourné sur le runner).
- 2026-12-13 : **simplification de l'interface** (branche `feat/simplify-ui`). Écran d'accueil (nouvelle répartition, dernière configuration, préréglages, ouverture d'une archive ZIP, guide intégré) ; page Choix et formulaire Google retirés ; parcours en 3 étapes ; options avancées repliées (fonction de coût, limite de temps, plusieurs blocs) ; identification par numéro d'étudiant (plus d'e-mail) ; priorités = garantie seulement, section repliée de la page Répartition, liste triée par nom avec résolution nom/numéro ; bouton « Ignorer les choix en double » ; solveur v1.4 avec départage déterministe (`reproduce.py` compare aussi l'affectation) ; pyright en mode basic ; workflow : vérifications sur Ubuntu pour les pull requests, construction sur `main` et tags seulement. Identification par le nom avertie ; garantie impossible signalée dans le panneau des priorités avant le calcul. 147 tests verts, 0 erreur pyright. Version 0.3.0.

- 2026-12-13 : lecture du fichier simplifiée — **la première ligne est l'en-tête, la première feuille est lue**, plus de détection de la ligne d'en-tête (elle prenait une ligne de réponses pour l'en-tête dès que les choix étaient des numéros de groupe : constaté sur un vrai export, 211 réponses, 15 choix, codes 1–42). Un titre au-dessus des en-têtes est refusé avec un message explicite. Documenté dans le guide.

- 2026-12-14 : dépôt rendu public ; le workflow publie une Release « latest » à chaque push sur `main` (liens de téléchargement stables, accessibles sans compte GitHub). Les artefacts Actions, eux, exigent toujours un compte.

- 2026-12-14 : **durcissement des entrées** (branche `fix/input-hardening`), suite à une revue externe. Archive ZIP : le nom du fichier source lu dans `config.json` doit être un nom nu (plus de `../`, de chemin absolu ni de séparateur), sinon l'archive est refusée — il était réécrit tel quel sous le dossier de l'application. Validation : deux colonnes désignant le même choix k sont une erreur (la seconde était ignorée en silence) ; un étudiant en double dont un horodatage est vide ou illisible est une erreur (le message affirmait à tort que la dernière réponse était gardée). Interface : « Recommencer » efface aussi l'avertissement mémorisé et le résultat affiché sur la page Répartition ; un fichier au format refusé laisse le fichier précédent chargé et le dit ; un résultat dont la configuration ou les étudiants ont changé depuis le calcul n'est plus affiché ni téléchargeable (comparaison des entrées à l'arrivée sur la page, un aller-retour sans modification le conserve). Non retenu de la revue : découper `validation.py`/`solver.py` (le solveur doit rester autonome pour l'archive) et un « mode strict » des en-têtes (option de plus pour un gain faible). Tests ajoutés pour chaque cas.

- 2026-12-14 : **corrections de la revue de sécurité** (branche `fix/security-review`, voir `docs/REVUE_SECURITE.md`). CSV de l'archive : champs commençant par `=`, `+`, `-`, `@` préfixés d'une apostrophe (injection de formules), retirée par `reproduce.py`. Solveur v1.5 : marge du départage plafonnée à 0,5 (une marge relative dépassait 1 pour un objectif ≥ 10⁶ et laissait passer une affectation de coût C*+1 étiquetée optimale), objectif recalculé sur l'affectation retournée. JSON (archive, préréglage, dernière configuration) : entiers bornés et finis, au plus 500 groupes, capacité ≤ 10⁶, limite de temps validée, dates normalisées, `RecursionError`/`OverflowError` convertis, boucle de `validate()` bornée, page Configuration jamais plus de 12 blocs de widgets ; archive : au plus 1000 entrées, config 2 Mo, source 50 Mo, noms de périphérique Windows et « : » refusés. Noms de groupes dédoublonnés avec la même normalisation que les réponses (accents, espaces). Caractères de contrôle retirés à la lecture ; mathtext de matplotlib désactivé ; chaînes externes échappées dans les bannières en texte riche ; départage non prouvé signalé dans la bannière ; copie du fichier d'une archive supprimée au retour à l'accueil et à la fermeture ; préréglages déposés à la main avec un nom non conforme ignorés. README de l'archive : fichier source embarqué tel quel, `reproduce.py` à n'exécuter qu'en confiance.

## Prochaine étape

Version 0.3 (Windows testé hors écran ; macOS préparé mais non testé). Pistes (voir README « Limites connues ») :
1. Cliquer dans l'application empaquetée (dialogues de fichiers, préréglages, archive) : le parcours n'a été testé qu'hors écran.
2. Contraintes individuelles Imposé / Interdit (existaient dans le classeur Excel).
3. Alléger encore le paquet (~175 Mo) et/ou le signer ; éventuellement un installateur.
4. Tester sur les vraies données avec l'exécutable (le dépôt n'en contient aucune).
5. Points de la revue de sécurité du 2026-12-14 (`docs/REVUE_SECURITE.md`) restant après la branche `fix/security-review` : la chaîne de publication (PR séparée) et les points « divers » (validation dans le fil de l'interface, API du solveur hors interface).

## Notes

- Le dépôt ne doit jamais contenir de noms d'étudiants (voir `.gitignore`).
- Thème clair forcé (`setColorScheme(Light)`) : sinon le mode sombre de Windows rend les barres de défilement noires.
- Fichiers de départ hors dépôt : classeur Excel `repartition-de-groupes.xlsx` et macro `Repartition.bas`
  (un dossier au-dessus) ; l'application reprend le même modèle.
- 2026-12-10 : solveur v1.1 — groupe hors préférences toujours possible (dernier recours, nombre minimisé, rang N+1 ; pas d'option), rang garanti des prioritaires (contrainte dure, diagnostic si infaisable). Résolution par étapes (A hors liste, B coût). Minimax essayé puis retiré (trop lent à 400 étudiants × 4 blocs). Documentation réécrite en LaTeX avec pseudo-code (ALGORITHME.md).
- Le départage ajoute une résolution MILP avec une ligne « coût ≤ C* » (qui casse l'unimodularité) : c'est elle qui coûte le plus (0,07 → 0,37 s à 251 × 1). Poids de départage dans [1, 4096] : des collisions sont possibles mais sans effet pratique.
