# Documentation fonctionnelle — Répartition de blocs (v0.3.0)

Référence complète des fonctionnalités, des formats de fichiers et de l'architecture. Autres documents :

- [GUIDE_UTILISATEUR.md](GUIDE_UTILISATEUR.md) — mode d'emploi pas à pas (aussi affiché dans l'application ; version
  PDF : [GUIDE_UTILISATEUR.pdf](GUIDE_UTILISATEUR.pdf), produite par `build_guide_pdf.py`) ;
- [ALGORITHME.md](ALGORITHME.md) — le modèle d'optimisation expliqué ;
- [../README.md](../README.md) — installation, construction des paquets Windows / macOS.

## 1. Vue d'ensemble

**But** : répartir des étudiants dans des groupes (stages, disciplines, ateliers…) en tenant compte de leurs
préférences classées et des places de chaque groupe. Usage principal : une seule affectation par étudiant ; la
répartition sur plusieurs *blocs* (un groupe différent par période) reste disponible dans les options avancées.

**Nature** : application de bureau (Python 3.12 + PySide6/Qt), fonctionnant entièrement en local, un utilisateur à la
fois. Interface en français. Windows testé ; macOS préparé mais jamais lancé sur un vrai Mac.

**Principe** : modèle d'optimisation exact (programmation linéaire en nombres entiers, solveur HiGHS) —
la solution est optimale ou le programme explique pourquoi elle n'existe pas. Parmi les solutions de même coût, la même
est toujours retenue (départage déterministe) : le résultat est reproductible.

**Origine** : reprise du classeur Excel `repartition-de-groupes.xlsx` et de sa macro VBA `Repartition.bas` (même
modèle). Sur les données réelles (251 étudiants, 12 groupes, 1 bloc, 8 préférences), le résultat égale l'optimum du
classeur (coût 348 avec la fonction « Rang »).

```
Accueil ─► Configuration ─► Données étudiantes ─► Répartition (priorités facultatives) ─► Excel / PDF / ZIP
```

## 2. Fonctionnalités par module

### 2.1 Écran d'accueil (`ui/page_start.py`, `ui/state.py`)

- **Nouvelle répartition** (configuration vierge), **Reprendre la dernière configuration** (mémorisée automatiquement
  à chaque passage à l'étape Données), **Ouvrir une archive ZIP…** (voir §2.7), liste des **préréglages** (utiliser /
  supprimer), **Guide d'utilisation** (le fichier `docs/GUIDE_UTILISATEUR.md`, livré avec l'application, affiché dans
  une fenêtre).
- Préréglages : fichiers JSON nommés dans `presets/` du dossier de données de l'application (Windows
  `%APPDATA%\RepartitionBlocs`, macOS `~/Library/Application Support/RepartitionBlocs`, Linux
  `~/.config/RepartitionBlocs` ; remplaçable par la variable d'environnement `REPARTITION_APPDATA`). Nom nettoyé pour
  servir de nom de fichier.

### 2.2 Configuration (`repartition/config.py`, `ui/page_config.py`)

| Paramètre | Valeurs | Défaut |
|---|---|---|
| Titre | texte libre | « Répartition de blocs » |
| Nombre de préférences par étudiant | 1 à 20 | 8 |
| Groupes | nom unique + places ≥ 1 | vide (« Exemple » : 12 groupes) |
| *Avancé* — fonction de coût | `Rang`, `Rang au carré`, `Exponentielle` | `Rang au carré` |
| *Avancé* — limite de temps du solveur | 5 à 3 600 s | 120 s |
| *Avancé* — plusieurs blocs | case à cocher ; nombre de blocs 2 à 12 ; libellé et dates par bloc facultatifs | un seul bloc |

Les options avancées sont repliées par défaut et s'ouvrent automatiquement si la configuration chargée s'en écarte.
En mode un seul bloc, rien de ce qui concerne les blocs n'est affiché ; le code et les exports restent généraux
(`Config.n_blocs`).

**Règles de validation** (`Config.validate`) : au moins un groupe ; noms non vides et uniques (insensible à la casse) ;
places ≥ 1 ; préférences ≤ nombre de groupes ; blocs ≤ groupes ; date de fin ≥ date de début ; fonction de coût connue.
Les messages s'affichent dans l'interface et bloquent *Continuer*.

**Persistance** : `last_config.json` (dernière configuration) et préréglages (§2.1) en JSON ; un fichier illisible ou
d'un mauvais type est refusé avec le nom du champ fautif. Bouton *Enregistrer comme préréglage…* sur la page.

### 2.3 Lecture et validation des données (`repartition/validation.py`, `ui/page_data.py`)

**Formats** : `.xlsx` (**première feuille** seulement), `.csv`/`.txt` (séparateur détecté, UTF-8 avec ou sans BOM).
Pas de `.xls`. **La première ligne est la ligne d'en-tête**, les données commencent à la deuxième ; aucune détection
de la ligne d'en-tête n'est tentée (un titre ou une ligne vide au-dessus des en-têtes est refusé avec un message
explicite). Les réponses sont comparées aux noms de groupes configurés : des numéros de groupes conviennent si les
groupes sont nommés ainsi.

**Détection automatique des colonnes**

- *Colonnes de choix* : « Choix 1 », « 1er choix », « 2ème choix », « Choice 3 », « Préférence 4 », « Rang 5 »,
  « Choix 1 [Groupe] », « choix_1 », ou simple numéro.
- *Identité* : **numéro d'étudiant** (`Numéro d'étudiant`, `N° étudiant`, `ID étudiant`, `Student ID`, `ID`, `Code`,
  `Matricule`, `Identifiant`, `Immatriculation`, `SCIPER`…), sinon **`Nom` + `Prénom`** (ou `last name` + `first name`).
  L'adresse e-mail est reconnue pour être recopiée dans les exports mais **n'identifie jamais** un étudiant.
  L'identification par le nom est signalée par un avertissement (deux homonymes seraient confondus).
  Horodatage : `Horodateur`, `Timestamp`, `Heure de fin`…
- *Noms de groupes* : comparés **sans tenir compte de la casse, des accents et des espaces multiples** ; suggestion
  « Vouliez-vous dire … ? » (proximité ≥ 0,6) en cas de faute.

Chaque étudiant (`Student`) a un identifiant (`id`, le numéro ou « Nom Prénom »), un nom d'affichage (`name`), un libellé
(`label` : « Nom Prénom (numéro) ») et ses colonnes d'identité (`info`).

**Contrôles** (chacun avec n° de ligne, colonne, message) :

| Contrôle | Gravité |
|---|---|
| Fichier illisible ou vide / aucun étudiant | Erreur |
| Colonnes « Choix 1…N » manquantes | Erreur |
| Colonnes de choix au-delà de N | Avertissement (ignorées) |
| Aucune colonne d'identification | Erreur |
| Identifiant vide | Erreur (ligne ignorée, nom indiqué) |
| Choix vide | Erreur |
| Groupe inconnu | Erreur (+ suggestion) |
| Choix en double dans une ligne | Erreur ; le bouton *Ignorer les choix en double* les transforme en avertissements (le choix répété est laissé vide) |
| Étudiant présent plusieurs fois | Avertissement si l'horodatage est lisible sur chacune de ses lignes (dernière réponse gardée) ; Erreur sinon (pas de colonne, ou date vide/illisible) |
| Deux colonnes pour le même choix k | Erreur (ex. « Choix 1 » et « 1er choix ») |
| Caractères de contrôle dans une cellule | Retirés à la lecture (ils feraient échouer l'export Excel) |
| Places totales < nombre d'étudiants | Erreur |
| Lignes entièrement vides | Ignorées silencieusement |

Le **modèle Excel** téléchargeable contient les en-têtes `Numéro d'étudiant`, `Nom`, `Prénom`, `Choix 1…N`, une ligne
d'exemple, et une feuille « Groupes autorisés » (nom + places).

### 2.4 Étudiants prioritaires (`repartition/config.py::Priorities`, `ui/priorities_panel.py`)

- Section repliée de la page Répartition, **vide par défaut**.
- Une priorité est une **garantie** (contrainte stricte), pas un poids : chaque étudiant de la liste obtient, à chaque
  bloc, un choix de rang ≤ **rang garanti** (1 par défaut = premier choix ; au moins le nombre de blocs ; au plus le
  nombre de préférences). Si c'est impossible, le calcul s'arrête sur *Infaisable* et nomme les groupes surdemandés
  (voir [ALGORITHME.md §5](ALGORITHME.md)). Le panneau le signale **avant** le lancement : à chaque modification de la
  liste ou du rang, `pipeline.check_guarantee` résout le problème restreint aux prioritaires (condition nécessaire,
  quelques millisecondes) et affiche le motif si la garantie n'est pas tenable.
- Ajout par recherche (liste triée par nom, complétion par sous-chaîne, insensible à la casse et aux accents) ou
  *Coller une liste…* (numéro ou « Nom Prénom », un par ligne). Un texte ambigu ou inconnu est refusé avec un message.
  *Retirer la sélection*, *Vider la liste*.
- Les identifiants sont ceux du fichier ; une archive rouverte restaure la liste.

### 2.5 Optimisation (`repartition/solver.py`, `repartition/pipeline.py`)

- Résolution du MILP décrit dans [ALGORITHME.md](ALGORITHME.md) ; exécution dans un **thread séparé** (l'interface
  reste réactive, barre de progression indéterminée). Un bouton **Annuler** interrompt le calcul en cours (arrêt en
  moins d'une seconde, aucun résultat conservé) ; fermer la fenêtre pendant un calcul l'annule après confirmation.
- Prétraitements : nettoyage des préférences (vides, inconnues, doublons ignorés avec conservation du rang
  d'origine) ; contrôles de faisabilité immédiats.
- **Résolution par étapes** (voir [ALGORITHME.md §6](ALGORITHME.md), avec pseudo-code) : (1) modèle « choix listés
  seulement » ; s'il est infaisable, et seulement alors, (2) modèle élargi aux groupes **hors préférences** (rang
  $N+1$) : (A) minimiser leur nombre, (B) minimiser le coût ; puis (3) **départage déterministe** : à coût optimal figé,
  minimiser un critère secondaire fixé par hachage (identifiant de l'étudiant, groupe, bloc). La même affectation est
  ainsi retenue à chaque relance, quel que soit l'ordre des lignes.
- Le solveur accepte aussi un poids par étudiant (`weights`) : conservé pour d'éventuels usages futurs, il n'est pas
  exposé dans l'application.
- Résultat (`SolveResult`) : statut, objectif, borne, écart (*gap*), durée, nombre de variables/contraintes,
  `assignment[étudiant][bloc]` (indice du groupe) et `rank[étudiant][bloc]` (rang du choix obtenu ; $N+1$ = hors
  préférences), `n_off_list`, `off_list` (étudiant, bloc), `worst_rank`, `stages`, `tie_break` (« Optimal »,
  « Non prouvé », « Ignoré »).
- **Journal d'exécution** horodaté (taille du modèle, statut, objectif, durée, prioritaires, départage) et
  **description de l'environnement** (versions de Python, numpy, highspy, pandas, du solveur, plateforme).
- Performances indicatives (tout le monde placé dans ses choix, départage compris) : 251 étudiants × 1 bloc en
  0,4 s ; 400 étudiants × 4 blocs en 1 s (5 s si les places sont très serrées).

### 2.6 Statistiques (`repartition/stats.py`)

- **Indicateurs globaux** : nombre d'étudiants, de blocs, d'affectations ; rang moyen et pire rang ; score moyen
  (0–100) ; nombre d'affectations hors préférences ; % de 1er choix, Top 3 et Top 5 ; objectif, statut, écart, durée.
- **Distribution des rangs** : pour tous, prioritaires, autres (colonne supplémentaire $N+1$ = hors préférences,
  présente seulement si au moins une affectation en relève).
- **Prioritaires vs autres** : effectif, rang moyen, % 1er choix, % Top 3.
- **Par groupe** : places, effectif par bloc, total, taux de remplissage, rang moyen, 1ers choix demandés et
  obtenus, nombre de citations, popularité, demande par place.
- **Par étudiant** : rang moyen, score, pire rang.

### 2.7 Exports et archive

| Export | Module | Contenu |
|---|---|---|
| **Excel** | `export_excel.py` | Feuille *Vue étudiants* (identifiant, colonnes d'identité, groupe et rang (par bloc), rang moyen, indicateur « Prioritaire » ; prioritaires surlignés ; filtres, volet figé). Feuille *Vue groupes-blocs* (un tableau par bloc : colonnes = groupes, lignes places / affectés / identifiants). |
| **PDF** | `report_pdf.py` | A4 portrait, 5 pages (6 avec plusieurs blocs) : synthèse ; distribution des rangs et prioritaires ; remplissage et rang moyen par groupe ; demande en 1er choix vs places et popularité ; répartition par bloc *(si T > 1)* ; tableau récapitulatif par groupe. Graphiques matplotlib, pied de page numéroté. |
| **ZIP de reproductibilité** | `repro_zip.py` | Voir ci-dessous. |

Les classeurs Excel produits (répartition, modèle) ne contiennent **aucune formule** : un nom d'étudiant ou de groupe
commençant par « = » est écrit comme texte et n'est pas exécuté à l'ouverture. Les fichiers CSV de l'archive ZIP gardent
les valeurs brutes (ils sont relus par `reproduce.py`) : ouvrez-les avec prudence dans un tableur.

**Contenu du ZIP**

```
input/<fichier source d'origine>
input/preferences_normalisees.csv     id, infos d'identité, choix_1..choix_N (noms canoniques)
input/priorites.csv                   id des étudiants prioritaires
config.json                           application, versions, environnement, configuration, priorités, résumé du résultat
output/affectations.csv               id, bloc, groupe, rang, prioritaire
output/repartition.xlsx               l'Excel ci-dessus
output/journal_execution.txt
output/statistiques_et_resultats.pdf  (ajouté par l'interface)
code/solver.py                        copie exacte du solveur
code/reproduce.py                     relance le calcul et compare objectif et affectation
code/requirements.txt                 numpy, highspy aux versions utilisées
README_REPRODUCTIBILITE.md
checksums.sha256                      SHA-256 de chaque fichier
```

`python code/reproduce.py` recalcule la répartition à partir des fichiers de l'archive, écrit
`output/affectations_reproduites.csv` et compare : code de sortie 0 si l'objectif **et** l'affectation sont identiques,
3 si seul l'objectif l'est (départage non prouvé à l'origine, ou autre version de HiGHS), 1 si l'objectif diffère, 2 s'il
n'y a pas de solution.

**Ouvrir une archive** (`repro_zip.load_zip`) : relit `config.json` (configuration, priorités) et le fichier source
(`input/<source>`, sinon `input/preferences_normalisees.csv`, lisible par la validation), extrait dans
`archive_ouverte/` du dossier de données, puis reprend le parcours à l'étape Configuration. Les anciennes archives
(priorités avec poids) sont acceptées : les poids sont ignorés.

### 2.8 Auto-test et ligne de commande (`app.py`, `repartition/selftest.py`)

- `python app.py` : lance l'interface.
- `RepartitionBlocs.exe --selftest[=fichier.txt]` : exécute, **sans interface**, un calcul et les trois exports sur
  des données synthétiques ; affiche (ou écrit dans le fichier) `SELFTEST OK (v…) : …` ; code de sortie 0/1.
  Sert à contrôler un paquet construit.

## 3. Parcours dans l'interface (`ui/`)

| Page | Fichier | Rôle |
|---|---|---|
| Accueil | `page_start.py` | Nouvelle répartition, dernière configuration, préréglages, archive, guide. |
| Configuration | `page_config.py` | Groupes et places, préférences ; options avancées repliées. |
| Données | `page_data.py` | Zone de dépôt / *Parcourir…*, modèle Excel, validation, bouton doublons, aperçu. |
| Répartition | `page_run.py` + `priorities_panel.py` | Résumé, section prioritaires repliée, lancement, journal, indicateurs, enregistrements, *Nouvelle répartition*. |

Autres composants : `main_window.py` (barre d'étapes masquée sur l'accueil, navigation, démarrages), `state.py` (état
partagé, mémorisation, préréglages, ressources), `widgets.py` (barre d'étapes, zone de dépôt, bandeaux, section
repliable, page type), `style.py` (feuille de style ; thème clair forcé).

« Nouvelle répartition » et « Tout effacer » remettent l'état à zéro (données, validation, résultat, priorités).

## 4. Architecture

```
app.py                  point d'entrée (+ --selftest)
repartition/            logique métier, sans dépendance à l'interface
  config.py             Config / Group / Priorities, validation, JSON
  solver.py             modèle MILP (autonome : numpy + highspy), départage déterministe
  validation.py         lecture + validation Excel/CSV, modèle Excel
  pipeline.py           orchestration, journal, RunData (vues « longue » et « par étudiant »)
  stats.py              statistiques
  export_excel.py       Excel
  report_pdf.py         PDF
  repro_zip.py          archive de reproductibilité (écriture et lecture)
  selftest.py           auto-test
ui/                     interface PySide6 (accueil + une page par étape)
tests/                  pytest, données synthétiques
```

Flux de données : `validation.validate()` → `list[Student]` → `pipeline.run(cfg, students, priorities)` →
`RunData` → `stats.compute()` / `build_excel()` / `build_pdf()` / `build_zip()` ; `repro_zip.load_zip()` fait le chemin
inverse jusqu'au fichier source.

**Dépendances** : PySide6 6.8.3 (épinglé), numpy, highspy (solveur HiGHS), pandas, openpyxl, matplotlib. Versions exactes
dans `uv.lock` (Python 3.12 et dépendances installés par `uv sync`). Paquets Windows et macOS : PyInstaller
(`RepartitionBlocs.spec`), construits et testés par le workflow GitHub Actions `.github/workflows/build.yml` à chaque
push sur `main` ; un tag `vX.Y.Z` crée une Release. Sur une pull request, le workflow se limite aux vérifications
(pyright, tests) sur Ubuntu.

**Qualité** : 147 tests pytest sur données synthétiques (configuration, solveur dont hors liste, garantie et départage,
validation, pipeline/statistiques, exports, archive, parcours de l'interface hors écran, annulation) : `uv run pytest`.
Vérification statique des types par pyright (mode basic, `app.py`, `repartition/`, `ui/`) : `uv run pyright`. Les deux
sont exécutés par le workflow.

## 5. Confidentialité

- Calcul **100 % local** ; aucune donnée n'est envoyée sur Internet.
- Les exports (Excel, ZIP) contiennent noms et préférences : à protéger.
- Le dépôt ne contient aucune donnée réelle (`.gitignore` exclut Excel/CSV/ZIP/PDF) ; les tests sont synthétiques.
- Entre deux lancements, seules la configuration et les préréglages sont mémorisés — pas les étudiants (hormis le
  fichier d'une archive rouverte, dans `archive_ouverte/`, remplacé à chaque ouverture).

## 6. Limites connues et pistes

| Limite | Détail |
|---|---|
| Pas de contraintes individuelles | « Imposé » / « Interdit » du classeur Excel d'origine non repris ; utiliser le rang garanti des priorités. |
| Garantie parfois infaisable | Si trop de prioritaires visent le même groupe, la garantie ne peut pas être tenue : le calcul le signale. |
| Hors préférences à l'aveugle | Un étudiant placé hors de ses choix l'est sans préférence propre (seuls places et coût des autres comptent). |
| Blocs interchangeables | Pas de préférence de dates ni de sous-groupes. |
| Reproductibilité sous conditions | L'affectation est identique d'une relance à l'autre tant que le départage est prouvé optimal (statut dans le journal et l'archive) et que la version de HiGHS est la même ; en cas de limite de temps atteinte, seul le coût est garanti. Voir [ALGORITHME.md §8](ALGORITHME.md). |
| Pas d'effectif minimum | Seules des places maximales existent. |
| `.xls` non lu | Enregistrer en `.xlsx`. |
| macOS non testé sur machine réelle | Seul l'auto-test sans interface a tourné en intégration continue. |
| Paquets non signés | SmartScreen (Windows) / Gatekeeper (macOS) avertissent au premier lancement. |
| Paquet volumineux | ~175 Mo, dont PySide6 ~45 Mo, numpy ~45 Mo, matplotlib et PIL ~25 Mo, pandas ~20 Mo, highspy ~10 Mo. |

Pistes : contraintes Imposé/Interdit, effectifs minimaux, garantie « au mieux » des prioritaires (optimisation
lexicographique), allègement/signature du paquet. Voir aussi [../PROGRESS.md](../PROGRESS.md).
