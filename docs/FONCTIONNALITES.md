# Documentation fonctionnelle — Répartition de blocs (v0.1.0)

Référence complète des fonctionnalités, des formats de fichiers et de l'architecture. Autres documents :

- [GUIDE_UTILISATEUR.md](GUIDE_UTILISATEUR.md) — mode d'emploi pas à pas ;
- [ALGORITHME.md](ALGORITHME.md) — le modèle d'optimisation expliqué ;
- [../README.md](../README.md) — installation, construction des paquets Windows / macOS.

## 1. Vue d'ensemble

**But** : répartir des étudiants dans des groupes (stages, disciplines, ateliers…) sur un ou plusieurs *blocs*,
en tenant compte de leurs préférences classées et de la capacité de chaque groupe.

**Nature** : application de bureau (Python 3.12 + PySide6/Qt), fonctionnant entièrement en local, un utilisateur à la
fois. Interface en français. Windows testé ; macOS préparé mais jamais lancé sur un vrai Mac.

**Principe** : modèle d'optimisation exact (programmation linéaire en nombres entiers, solveur HiGHS) —
la solution est optimale ou le programme explique pourquoi elle n'existe pas.

**Origine** : reprise du classeur Excel `repartition-de-groupes.xlsx` et de sa macro VBA `Repartition.bas` (même
modèle). Sur les données réelles (251 étudiants, 12 groupes, 1 bloc, 8 préférences), le résultat égale l'optimum du
classeur (coût 348 avec la fonction « Rang »).

```
Configuration ─► Choix ─► (Formulaire Google) ─► Données ─► Priorités ─► Répartition ─► Excel / PDF / ZIP
```

## 2. Fonctionnalités par module

### 2.1 Configuration (`repartition/config.py`, `ui/page_config.py`)

| Paramètre | Valeurs | Défaut |
|---|---|---|
| Titre | texte libre | « Répartition de blocs » |
| Nombre de blocs | 1 à 12 | 1 |
| Nombre de préférences par étudiant | 1 à 20 | 8 |
| Groupes | nom unique + capacité ≥ 1 (places **par bloc**) | vide (« Exemple » : 12 groupes) |
| Libellé / date de début / date de fin par bloc | facultatif ; libellé par défaut « Bloc n » | vide |
| Fonction de coût | `Rang`, `Rang au carré`, `Exponentielle` | `Rang au carré` |
| Limite de temps du solveur | 5 à 3 600 s | 120 s |

**Règles de validation** (`Config.validate`) : au moins un groupe ; noms non vides et uniques (insensible à la casse) ;
capacités ≥ 1 ; préférences ≤ nombre de groupes ; blocs ≤ groupes ; date de fin ≥ date de début ;
fonction de coût connue. Les messages d'erreur s'affichent dans l'interface et bloquent le bouton *Continuer*.

**Persistance** : enregistrement/chargement en JSON ; la dernière configuration valide est mémorisée dans
`last_config.json` (Windows `%APPDATA%\RepartitionBlocs`, macOS `~/Library/Application Support/RepartitionBlocs`,
Linux `~/.config/RepartitionBlocs` ; remplaçable par la variable d'environnement `REPARTITION_APPDATA`).

Interface : mode « Un seul bloc » (masque tout ce qui concerne plusieurs blocs) ou « Plusieurs blocs » ; onglets
*General* et *Personalisation* ; boutons *Charger une configuration…*, *Enregistrer la configuration…*, *Exemple*,
*Tout effacer*.

### 2.2 Générateur de formulaire Google (`repartition/forms_gen.py`, `ui/page_form.py`)

- Produit un **script Google Apps Script** (`formulaire_google.gs`) et un **guide** d'utilisation.
- Le formulaire est une **grille** : lignes = « Choix 1 … Choix N », colonnes = groupes, avec
  `requireLimitOneResponsePerColumn` → impossible de choisir deux fois le même groupe. Titre et description générés
  à partir de la configuration ; collecte de l'e-mail ; une réponse par utilisateur ; connexion requise si le
  compte le permet (Workspace), sinon simple avertissement dans le journal du script.
- Valeurs insérées dans le script échappées (guillemets, apostrophes, antislashs, retours à la ligne, séparateurs
  Unicode U+2028/2029).
- Boutons : *Enregistrer le script et le guide…*, *Copier le script*, *Ouvrir script.google.com*.
- **Limite** : jamais exécuté dans Google (voir §6).

### 2.3 Lecture et validation des données (`repartition/validation.py`, `ui/page_data.py`)

**Formats** : `.xlsx` (première feuille contenant des colonnes de choix, sinon la première), `.csv`/`.txt`
(séparateur détecté, UTF-8 avec ou sans BOM). Pas de `.xls`.

**Détection automatique**

- *Ligne d'en-tête* : parmi les 10 premières lignes, celle qui contient le plus de colonnes de choix.
- *Colonnes de choix* : « Choix 1 », « 1er choix », « 2ème choix », « Choice 3 », « Préférence 4 », « Rang 5 »,
  « Choix 1 [Groupe] », ou simple numéro.
- *Identité* : les étudiants sont identifiés **uniquement par leur numéro d'étudiant** (colonne obligatoire :
  `Numéro d'étudiant`, `N° étudiant`, `ID`, `Matricule`, `Student ID`…). `Nom` + `Prénom` (ou `last name` +
  `first name`) et `e-mail` ne servent qu'à l'affichage (« Nom Prénom (numéro) ») ; l'horodatage (`Horodateur`,
  `Timestamp`, `Heure de fin`…) départage les réponses multiples. Priorités, résultats et exports sont indexés par
  le numéro.
- *Noms de groupes* : comparés **sans tenir compte de la casse, des accents et des espaces multiples** ; suggestion
  « Vouliez-vous dire … ? » (proximité ≥ 0,6) en cas de faute.

**Contrôles** (chacun avec n° de ligne, colonne, message) :

| Contrôle | Gravité |
|---|---|
| Fichier illisible ou vide / aucun étudiant | Erreur |
| Colonnes « Choix 1…N » manquantes | Erreur |
| Colonnes de choix au-delà de N | Avertissement (ignorées) |
| Aucune colonne de numéro d'étudiant, mais Nom / Prénom présents | Avertissement : un numéro à 8 chiffres est généré par étudiant, à partir du nom (stable d'un chargement à l'autre) ; même nom = même étudiant |
| Numéros générés : noms très proches (« Dupont Marie » / « Dupond Marie ») | Avertissement (réponse corrigée possible) ; comptés comme deux étudiants |
| Ni numéro d'étudiant ni nom | Erreur |
| Numéro d'étudiant vide | Erreur (ligne ignorée) |
| Numéro d'étudiant au mauvais format | Erreur, si une règle est définie dans `check_student_id` (`repartition/validation.py`) ; aucune règle par défaut |
| Choix vide | Erreur |
| Groupe inconnu | Erreur (+ suggestion) |
| Doublon de choix dans une ligne | Erreur, ou Avertissement si « tolérer » est coché (doublon ignoré) |
| Même numéro d'étudiant sur plusieurs lignes (y compris avec un nom orthographié différemment) | Un seul étudiant : avertissement si horodatage (dernière réponse gardée, noms différents signalés) ; Erreur sinon |
| Homonymes : même nom, numéros différents | Étudiants distincts ; avertissement d'information |
| Capacité totale < nombre d'étudiants | Erreur |
| Lignes entièrement vides | Ignorées silencieusement |

Le **modèle Excel** téléchargeable contient les en-têtes `Nom`, `Prénom`, `Choix 1…N`, une ligne d'exemple, et une
feuille « Groupes autorisés » (nom + capacité).

### 2.4 Priorités (`repartition/config.py::Priorities`, `ui/page_priorities.py`)

- Liste **vide par défaut**. Chaque étudiant prioritaire a un **poids** (1 à 100 ; défaut 3).
- Ajout par recherche avec complétion (sous-chaîne, insensible à la casse) ou *Coller une liste…* (un numéro d'étudiant
  par ligne ; un nom est accepté s'il n'est porté que par un étudiant). Poids individuels modifiables ; *Appliquer à toute la liste*, *Retirer la sélection*, *Vider la liste*.
- Effet : le coût de tous les choix de l'étudiant est multiplié par son poids (voir [ALGORITHME.md §5.1](ALGORITHME.md)).
- **Rang garanti** (facultatif, 0 = aucune garantie) : contrainte stricte « chaque prioritaire obtient, à chaque bloc,
  un choix de rang ≤ K » ($K\ge$ nombre de blocs). Si c'est impossible, le calcul s'arrête sur *Infaisable* et nomme les
  groupes surdemandés (voir [ALGORITHME.md §5.2](ALGORITHME.md)).

### 2.5 Optimisation (`repartition/solver.py`, `repartition/pipeline.py`)

- Résolution du MILP décrit dans [ALGORITHME.md](ALGORITHME.md) ; exécution dans un **thread séparé** (l'interface
  reste réactive, barre de progression indéterminée).
- Prétraitements : nettoyage des préférences (vides, inconnues, doublons ignorés avec conservation du rang
  d'origine) ; contrôles de faisabilité immédiats.
- **Résolution en deux phases** (voir [ALGORITHME.md §6](ALGORITHME.md), avec pseudo-code) : d'abord le modèle « choix
  listés seulement » ; s'il est infaisable, et seulement alors, le modèle élargi aux groupes **hors préférences**
  (rang $N+1$) : (A) minimiser leur nombre, (B) minimiser le coût pondéré.
- Résultat (`SolveResult`) : statut, objectif, borne, écart (*gap*), durée, nombre de variables/contraintes,
  `assignment[étudiant][bloc]` (indice du groupe) et `rank[étudiant][bloc]` (rang du choix obtenu ; $N+1$ = hors
  préférences), `n_off_list`, `off_list` (étudiant, bloc), `worst_rank`, `stages`.
- **Journal d'exécution** horodaté (taille du modèle, statut, objectif, durée, nombre de prioritaires) et
  **description de l'environnement** (versions de Python, numpy, scipy, pandas, du solveur, plateforme).
- Performances indicatives (tout le monde placé dans ses choix) : 251 étudiants × 1 bloc et 400 étudiants × 4 blocs
  en moins d'une seconde ; quelques secondes si les capacités sont très serrées.

### 2.6 Statistiques (`repartition/stats.py`)

- **Indicateurs globaux** : nombre d'étudiants, de blocs, d'affectations ; rang moyen et pire rang ; score moyen
  (0–100) ; nombre d'affectations hors préférences ; % de 1er choix, Top 3 et Top 5 ; objectif, statut, écart, durée.
- **Distribution des rangs** : pour tous, prioritaires, autres (colonne supplémentaire $N+1$ = hors préférences,
  présente seulement si au moins une affectation en relève).
- **Prioritaires vs autres** : effectif, rang moyen, % 1er choix, % Top 3.
- **Par groupe** : capacité, effectif par bloc, total, taux de remplissage, rang moyen, 1ers choix demandés et
  obtenus, nombre de citations, popularité, demande par place.
- **Par étudiant** : rang moyen, score, pire rang.

### 2.7 Exports

| Export | Module | Contenu |
|---|---|---|
| **Excel** | `export_excel.py` | Feuille *Vue étudiants* (identité, par bloc le groupe et le rang, rang moyen, indicateur « Prioritaire » ; prioritaires surlignés ; filtres, volet figé). Feuille *Vue groupes-blocs* (un tableau par bloc : colonnes = groupes, lignes capacité / affectés / identifiants). |
| **PDF** | `report_pdf.py` | A4 portrait, 5 pages (6 avec plusieurs blocs) : synthèse ; distribution des rangs et prioritaires ; remplissage et rang moyen par groupe ; demande en 1er choix vs capacité et popularité ; répartition par bloc *(si T > 1)* ; tableau récapitulatif par groupe. Graphiques matplotlib, pied de page numéroté. |
| **ZIP de reproductibilité** | `repro_zip.py` | Voir ci-dessous. |

**Contenu du ZIP**

```
input/<fichier source d'origine>
input/preferences_normalisees.csv     id, infos d'identité, choix_1..choix_N (noms canoniques)
input/priorites.csv                   id, poids
config.json                           application, versions, environnement, configuration, priorités, résumé du résultat
output/affectations.csv               id, bloc, groupe, rang, prioritaire, poids
output/repartition.xlsx               l'Excel ci-dessus
output/journal_execution.txt
output/statistiques_et_resultats.pdf  (ajouté par l'interface)
code/solver.py                        copie exacte du solveur
code/reproduce.py                     relance le calcul et compare l'objectif
code/requirements.txt                 numpy, scipy aux versions utilisées
README_REPRODUCTIBILITE.md
checksums.sha256                      SHA-256 de chaque fichier
```

`python code/reproduce.py` recalcule la répartition à partir des fichiers de l'archive, écrit
`output/affectations_reproduites.csv` et signale si l'objectif est identique (code de sortie 0 si oui, 2 s'il n'y a
pas de solution). Comme plusieurs affectations peuvent avoir le même coût optimal, c'est **la valeur de l'objectif**
qui est vérifiée.

### 2.8 Auto-test et ligne de commande (`app.py`, `repartition/selftest.py`)

- `python app.py` : lance l'interface.
- `RepartitionBlocs.exe --selftest[=fichier.txt]` : exécute, **sans interface**, un calcul et les trois exports sur
  des données synthétiques ; affiche (ou écrit dans le fichier) `SELFTEST OK (v0.1.0) : …` ; code de sortie 0/1.
  Sert à contrôler un paquet construit.

## 3. Parcours dans l'interface (`ui/`)

| Page | Fichier | Rôle |
|---|---|---|
| Configuration | `page_config.py` | Onglets *General* / *Personalisation*. |
| Choix | `page_choice.py` | Aiguillage : *Continuer vers Données Étudiantes* ou *Générer formulaire*. |
| Formulaire | `page_form.py` | Script Apps Script + guide intégré. |
| Données | `page_data.py` | Zone de dépôt / *Parcourir…*, modèle Excel, validation, aperçu. |
| Priorités | `page_priorities.py` | Gestion des poids. |
| Répartition | `page_run.py` | Lancement, journal, indicateurs, téléchargements, *Nouvelle répartition*. |

Autres composants : `main_window.py` (barre d'étapes, navigation), `state.py` (état partagé et mémorisation),
`widgets.py` (barre d'étapes, zone de dépôt, bandeaux, page type), `style.py` (feuille de style ; thème clair forcé).

« Nouvelle répartition » et « Tout effacer » remettent l'état à zéro (données, validation, résultat, priorités).

## 4. Architecture

```
app.py                  point d'entrée (+ --selftest)
repartition/            logique métier, sans dépendance à l'interface
  config.py             Config / Group / Priorities, validation, JSON
  solver.py             modèle MILP (autonome : numpy + scipy)
  validation.py         lecture + validation Excel/CSV, modèle Excel
  pipeline.py           orchestration, journal, RunData (vues « longue » et « par étudiant »)
  stats.py              statistiques
  export_excel.py       Excel
  report_pdf.py         PDF
  repro_zip.py          archive de reproductibilité
  forms_gen.py          script Google Apps Script + guide
  selftest.py           auto-test
ui/                     interface PySide6 (une page par étape)
tests/                  pytest, données synthétiques
```

Flux de données : `validation.validate()` → `list[Student]` → `pipeline.run(cfg, students, priorities)` →
`RunData` → `stats.compute()` / `build_excel()` / `build_pdf()` / `build_zip()`.

**Dépendances** : PySide6 6.8.3 (épinglé), numpy, scipy (HiGHS), pandas, openpyxl, matplotlib. Versions exactes dans
`requirements.lock.txt`. Paquet Windows : PyInstaller (`RepartitionBlocs.spec`, `build_exe.bat`), ~310 Mo ; macOS :
`build_mac.sh` et workflow GitHub Actions `.github/workflows/build.yml`.

**Qualité** : 86 tests pytest (85 passés, 1 ignoré lors de la dernière exécution) sur données synthétiques :
configuration, solveur (dont hors liste, garantie), validation, pipeline/statistiques, exports (Excel, PDF, ZIP), générateur de formulaire,
parcours de l'interface hors écran. Lancer : `.venv\Scripts\python -m pytest`.

## 5. Confidentialité

- Calcul **100 % local** ; aucune donnée n'est envoyée sur Internet.
- Les exports (Excel, ZIP) contiennent noms et préférences : à protéger.
- Le dépôt ne contient aucune donnée réelle (`.gitignore` exclut Excel/CSV/ZIP/PDF) ; les tests sont synthétiques.
- Seule la configuration (groupes, capacités, titre…) est mémorisée entre deux lancements — pas les étudiants.

## 6. Limites connues et pistes

| Limite | Détail |
|---|---|
| Script Google non testé | Écrit d'après la référence de l'API, jamais exécuté dans Google. À essayer avant diffusion. |
| Pas de contraintes individuelles | « Imposé » / « Interdit » du classeur Excel d'origine non repris ; utiliser le rang garanti des priorités. |
| Garantie parfois infaisable | Si trop de prioritaires visent le même groupe, la garantie ne peut pas être tenue : le calcul le signale. |
| Hors préférences à l'aveugle | Un étudiant placé hors de ses choix l'est sans préférence propre (seuls capacité et coût des autres comptent). |
| Remarques libres ignorées | Raisons impérieuses, préférence de dates A/B/C non lues. |
| Blocs interchangeables | Pas de préférence de dates ni de sous-groupes. |
| Affectation non strictement reproductible | Une relance donne le même coût optimal, mais pas forcément la même affectation : égalités entre solutions de même coût non départagées, ordre du fichier non normalisé, dépendance à la version du solveur. L'archive ZIP conserve l'affectation d'origine. Voir [ALGORITHME.md §8.1](ALGORITHME.md). |
| Pas d'effectif minimum | Seules des capacités maximales existent. |
| `.xls` non lu | Enregistrer en `.xlsx`. |
| macOS non testé sur machine réelle | Seul l'auto-test sans interface a tourné en intégration continue. |
| Paquets non signés | SmartScreen (Windows) / Gatekeeper (macOS) avertissent au premier lancement. |
| Paquet volumineux | ~310 Mo. |

Pistes : reproductibilité exacte de l'affectation (départage déterministe, ordre canonique, vérification dans
`reproduce.py`), contraintes Imposé/Interdit, lecture des remarques, effectifs minimaux, garantie « au mieux » des
prioritaires (optimisation lexicographique), allègement/signature du paquet. Voir aussi [../PROGRESS.md](../PROGRESS.md).
