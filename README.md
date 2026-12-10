# Répartition de blocs

Application Windows (Python + PySide6) qui répartit des étudiants dans des groupes, sur un ou plusieurs
**blocs**, à partir de leurs préférences classées. L'optimisation est **exacte** (programmation linéaire en
nombres entiers, solveur HiGHS) : la solution trouvée est optimale, ou le programme dit pourquoi elle
n'existe pas.

> Suivi du développement : [PROGRESS.md](PROGRESS.md).
>
> Documentation : [guide d'utilisation](docs/GUIDE_UTILISATEUR.md) · [fonctionnalités](docs/FONCTIONNALITES.md) ·
> [algorithme](docs/ALGORITHME.md).

## Utilisation (assistant en 5 étapes)

1. **Configuration** — onglet *General* : nombre de blocs, nombre de préférences, noms et capacités des
   groupes. Onglet *Personalisation* : titre, libellé et dates des blocs, fonction de coût
   (`Rang`, `Rang au carré`, `Exponentielle`), limite de temps du solveur. La configuration peut être
   enregistrée/chargée (JSON) et la dernière est mémorisée.
2. **Choix** — *Continuer vers Données Étudiantes* ou *Générer formulaire*.
   - **Formulaire Google** : l'application produit un script Google Apps Script (`formulaire_google.gs`) et un
     guide. Le formulaire est une grille (lignes = Choix 1…N, colonnes = groupes, *une réponse par colonne*) :
     un étudiant ne peut pas choisir deux fois le même groupe. Voir « Limites » ci-dessous.
3. **Données étudiantes** — déposez le fichier `.xlsx`/`.csv` (export du formulaire ou modèle fourni). Il est
   validé : nombre de colonnes de préférences, groupes reconnus (avec suggestion en cas de faute de frappe),
   doublons de choix, étudiants présents plusieurs fois (la dernière réponse est gardée si une colonne
   d'horodatage existe), capacité totale suffisante. En cas d'échec, chaque problème est listé avec sa ligne
   et sa colonne ; on dépose un nouveau fichier.
4. **Priorités** — facultatif. Liste vide par défaut, poids par défaut 3 : le coût des choix d'un étudiant
   prioritaire est multiplié par son poids. Un **rang garanti** facultatif transforme cette préférence en
   contrainte stricte (chaque prioritaire obtient un choix de rang ≤ K, ou le calcul signale l'impossibilité).
5. **Répartition** — bouton *Repartition* ; journal d'exécution (taille du modèle, statut, objectif, durée).
   Ensuite trois téléchargements :
   - **Excel** : feuille *Vue étudiants* et feuille *Vue groupes-blocs* ;
   - **PDF** : statistiques et graphiques essentiels ;
   - **ZIP de reproductibilité** : configuration, fichier source, préférences normalisées, priorités,
     résultats, journal, copie du solveur et script `reproduce.py` qui rejoue le calcul et compare la
     valeur de l'objectif.

## Modèle d'optimisation

Variables binaires $x_{p,t}\in\{0,1\}$ : l'option $p=(i,k,g)$ (étudiant $i$, rang $k$, groupe $g$) est suivie au bloc $t$.

- minimiser $\sum_{p,t} w_{i_p}\,c(k_p)\,x_{p,t}$, avec $w_i$ le poids de l'étudiant et $c$ la fonction de coût ;
- un seul groupe par étudiant et par bloc : $\sum_{p\in\mathcal P_i}x_{p,t}=1$ ;
- jamais deux fois le même groupe pour un étudiant : $\sum_t x_{p,t}\le 1$ ;
- capacité de chaque groupe respectée à chaque bloc : $\sum_{p:\,g_p=g}x_{p,t}\le C_g$.

Résolution par étapes successives (voir [ALGORITHME.md](docs/ALGORITHME.md)) :

- **groupe hors préférences** : toujours possible, **en dernier recours** et en nombre minimal (compté comme rang $N+1$) ;
- **garantie des prioritaires** (option) : contrainte dure « rang $\le K$ » (sinon, simple pondération).

C'est le modèle du classeur Excel d'origine ; sur les données réelles du projet (251 étudiants, 12 groupes,
1 bloc, 8 préférences) il retrouve exactement l'optimum du classeur. 400 étudiants × 4 blocs se résolvent en
moins d'une seconde (quelques secondes si les capacités sont très serrées). Plusieurs répartitions peuvent partager le même coût optimal.

## Installation pour développer

Le projet utilise [uv](https://docs.astral.sh/uv/), qui installe lui-même la bonne version de Python (3.12) et
exactement les dépendances de `uv.lock`. Aucun autre Python (ni Anaconda) n'est nécessaire.

```powershell
winget install astral-sh.uv            # une seule fois (macOS : brew install uv)
uv sync                                # crée .venv avec Python 3.12 et les dépendances figées
uv run pytest                          # tests (hors écran, données synthétiques)
uv run python app.py                   # lance l'application
```

Les dépendances sont déclarées dans `pyproject.toml` ; après toute modification, `uv lock` met à jour `uv.lock`
(à versionner). PySide6 est épinglé à **6.8.3**.

## Construire et publier l'application

Les paquets sont construits **par GitHub Actions** (`.github/workflows/build.yml`), jamais sur un poste de travail :
l'environnement est neuf et identique à chaque fois. À chaque push sur `main` et à chaque pull request, le
workflow lance les tests, construit les paquets Windows et macOS (Apple Silicon), exécute l'auto-test de chaque
paquet et les dépose comme artefacts (onglet *Actions* du dépôt).

Pour publier une version :

1. mettre à jour `__version__` dans `repartition/__init__.py` et `version` dans `pyproject.toml` ;
2. créer et pousser un tag : `git tag v0.2.0 && git push origin v0.2.0` ;
3. le workflow crée la *Release* GitHub correspondante avec `RepartitionBlocs-windows.zip` et
   `RepartitionBlocs-macos-arm64.zip`.

Windows : décompresser le dossier et lancer `RepartitionBlocs.exe` (aucune installation ni droit administrateur).
Contrôle d'un paquet sans interface : `RepartitionBlocs.exe --selftest=resultat.txt`.
L'exécutable n'est pas signé : Windows SmartScreen peut afficher un avertissement au premier lancement.

Pour essayer une construction en local (facultatif) : `uv run pyinstaller RepartitionBlocs.spec --noconfirm --clean`.
Une application Mac (`.app`) ne peut pas être construite depuis Windows.

Premier lancement sur Mac : l'application n'est ni signée ni « notarisée » par Apple, donc Gatekeeper la
bloque. Faire **clic droit sur l'application > Ouvrir > Ouvrir**, ou, dans le Terminal :
`xattr -dr com.apple.quarantine RepartitionBlocs.app`. La configuration est mémorisée dans
`~/Library/Application Support/RepartitionBlocs`. Le paquet Apple Silicon ne fonctionne pas sur un Mac Intel
(il faudrait un second paquet construit sur Intel).

> État : la configuration macOS (spec PyInstaller, script, workflow) est écrite mais **n'a jamais été
> exécutée sur un Mac** ; le code est multiplateforme mais seule la version Windows a été testée.

## Structure

```
app.py                  point d'entrée (et --selftest)
repartition/            logique métier, sans interface
  config.py             Config / Group / Priorities (validation, JSON)
  solver.py             modèle MILP (autonome : copié dans l'archive de reproductibilité)
  validation.py         lecture et validation du fichier d'entrée
  pipeline.py           exécution + journal + environnement
  stats.py              statistiques
  export_excel.py       Excel à deux feuilles
  report_pdf.py         rapport PDF
  repro_zip.py          archive de reproductibilité
  forms_gen.py          script Google Apps Script + guide
  selftest.py           auto-test
ui/                     interface PySide6 (une page par étape)
tests/                  pytest, données synthétiques uniquement
```

## Données personnelles

Ce dépôt ne contient **aucune donnée réelle** : les fichiers Excel/CSV/ZIP/PDF sont ignorés par git
(`.gitignore`) et les tests utilisent des données synthétiques. Les fichiers produits par l'application
(Excel de répartition, ZIP) contiennent les noms et préférences des étudiants : à manipuler avec précaution.
Tout se calcule en local ; rien n'est envoyé sur Internet.

## Limites connues

- **Script Google Apps Script non testé dans Google** : il a été écrit d'après la référence de l'API
  (grille avec `requireLimitOneResponsePerColumn`, `setRequireLogin`) mais jamais exécuté. À vérifier lors de la
  première utilisation (essayer de choisir deux fois le même groupe). `setRequireLogin` demande un compte
  Google Workspace.
- Les contraintes individuelles du classeur Excel (*Imposé* / *Interdit*) ne sont pas reprises.
- Les remarques libres du formulaire (raisons impérieuses, préférence de dates A/B/C) ne sont pas lues par le
  modèle.
- Un étudiant suit un groupe différent à chaque bloc ; il faut donc au moins autant de groupes que de blocs.
- Un étudiant peut être placé hors de ses préférences (en dernier recours, nombre minimal) : ce groupe est choisi sans
  préférence de sa part.
- Les priorités sont des **poids** (préférence forte) sauf si un rang garanti est fixé ; une garantie peut être
  infaisable si trop de prioritaires veulent le même groupe.
- Les fichiers `.xls` (ancien format) ne sont pas lus : enregistrer en `.xlsx`.
