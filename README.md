# Répartition de blocs

Application de bureau (Python + PySide6, Windows et macOS) qui répartit des étudiants dans des groupes à partir de
leurs préférences classées, en respectant les places de chaque groupe. L'optimisation est **exacte** (programmation
linéaire en nombres entiers, solveur HiGHS) : la solution trouvée est optimale, ou le programme dit pourquoi elle
n'existe pas, et le même résultat est retrouvé à chaque relance.

> Suivi du développement : [PROGRESS.md](PROGRESS.md).
>
> Documentation : [guide d'utilisation](docs/GUIDE_UTILISATEUR.md) ([PDF](docs/GUIDE_UTILISATEUR.pdf)) ·
> [fonctionnalités](docs/FONCTIONNALITES.md) · [algorithme](docs/ALGORITHME.md).
> Le PDF se régénère avec `uv run --with reportlab python docs/build_guide_pdf.py`.

## Utilisation (3 étapes)

L'écran d'accueil propose *Nouvelle répartition*, *Reprendre la dernière configuration*, les *préréglages*
enregistrés, *Ouvrir une archive ZIP…* (reprend une répartition déjà effectuée) et le guide.

1. **Configuration** — titre, nombre de préférences par étudiant, groupes et places. Les *options avancées*
   (repliées) regroupent la fonction de coût (`Rang`, `Rang au carré`, `Exponentielle`), la limite de temps du
   solveur et le mode **plusieurs blocs** (un groupe différent par bloc). La configuration peut être enregistrée
   comme préréglage ; la dernière est mémorisée.
2. **Données étudiantes** — déposez le fichier `.xlsx`/`.csv` (en-têtes sur la première ligne, puis une ligne par
   étudiant : *Numéro d'étudiant*, *Nom*, *Prénom*, *Choix 1 … N* ; modèle fourni). Il est validé : colonnes de préférences, groupes reconnus (avec
   suggestion en cas de faute de frappe), choix en double (un bouton permet de les ignorer), étudiants présents
   plusieurs fois (la dernière réponse est gardée si une colonne d'horodatage existe), places suffisantes. Chaque
   problème est listé avec sa ligne et sa colonne.
3. **Répartition** — facultatif : **étudiants prioritaires**, chacun garanti d'obtenir un choix de rang ≤ K
   (1 = premier choix ; si c'est impossible, le calcul le signale et nomme les groupes surdemandés). Bouton *Lancer
   la répartition* ; journal d'exécution ; puis trois enregistrements :
   - **Excel** : feuille *Vue étudiants* et feuille *Vue groupes-blocs* ;
   - **PDF** : statistiques et graphiques essentiels ;
   - **ZIP de reproductibilité** : configuration, fichier source, préférences normalisées, priorités, résultats,
     journal, copie du solveur et script `reproduce.py` qui rejoue le calcul et compare objectif et affectation.
     L'archive se rouvre depuis l'écran d'accueil.

## Modèle d'optimisation

Variables binaires $x_{p,t}\in\{0,1\}$ : l'option $p=(i,k,g)$ (étudiant $i$, rang $k$, groupe $g$) est suivie au bloc $t$.

- minimiser $\sum_{p,t} c(k_p)\,x_{p,t}$, avec $c$ la fonction de coût ;
- un seul groupe par étudiant et par bloc : $\sum_{p\in\mathcal P_i}x_{p,t}=1$ ;
- jamais deux fois le même groupe pour un étudiant : $\sum_t x_{p,t}\le 1$ ;
- places de chaque groupe respectées à chaque bloc : $\sum_{p:\,g_p=g}x_{p,t}\le C_g$.

Résolution par étapes successives (voir [ALGORITHME.md](docs/ALGORITHME.md)) :

- **groupe hors préférences** : toujours possible, **en dernier recours** et en nombre minimal (compté comme rang $N+1$) ;
- **garantie des prioritaires** : contrainte dure « rang $\le K$ » ;
- **départage déterministe** : parmi les répartitions de coût optimal, toujours la même (indépendante de l'ordre des
  lignes du fichier).

C'est le modèle du classeur Excel d'origine ; sur les données réelles du projet (251 étudiants, 12 groupes,
1 bloc, 8 préférences) il retrouve exactement l'optimum du classeur, en moins d'une demi-seconde. 400 étudiants
× 4 blocs se résolvent en une seconde (quelques secondes si les places sont très serrées).

## Installation pour développer

Le projet utilise [uv](https://docs.astral.sh/uv/), qui installe lui-même la bonne version de Python (3.12) et
exactement les dépendances de `uv.lock`. Aucun autre Python (ni Anaconda) n'est nécessaire.

```powershell
winget install astral-sh.uv            # une seule fois (macOS : brew install uv)
uv sync                                # crée .venv avec Python 3.12 et les dépendances figées
uv run pytest                          # tests (hors écran, données synthétiques)
uv run pyright                         # vérification statique des types
uv run python app.py                   # lance l'application
```

Les dépendances sont déclarées dans `pyproject.toml` ; après toute modification, `uv lock` met à jour `uv.lock`
(à versionner). PySide6 est épinglé à **6.8.3**.

## Télécharger l'application

Dernière version construite depuis `main`, sans compte GitHub :

- Windows : <https://github.com/manuelamodrakova-hub/repartition-blocs/releases/latest/download/RepartitionBlocs-windows.zip>
- macOS (Apple Silicon) : <https://github.com/manuelamodrakova-hub/repartition-blocs/releases/latest/download/RepartitionBlocs-macos-arm64.zip>

Ces adresses ne changent pas : la Release « latest » est remplacée à chaque push sur `main`. Les versions numérotées
(tags `vX.Y.Z`) ont en plus leur propre Release.

## Construire et publier l'application

Les paquets sont construits **par GitHub Actions** (`.github/workflows/build.yml`), jamais sur un poste de travail :
l'environnement est neuf et identique à chaque fois. Sur une pull request, le workflow ne fait que les vérifications
(pyright et tests) sur Ubuntu, le runner le moins cher ; à chaque push sur `main`, il vérifie, construit les paquets
Windows et macOS (Apple Silicon), exécute l'auto-test de chaque paquet et les dépose comme artefacts (onglet
*Actions* du dépôt).

Pour publier une version :

1. mettre à jour `__version__` dans `repartition/__init__.py` et `version` dans `pyproject.toml` ;
2. créer et pousser un tag : `git tag v0.3.0 && git push origin v0.3.0` ;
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

> État : la configuration macOS (spec PyInstaller, workflow) est écrite mais **n'a jamais été exécutée sur un
> Mac** ; le code est multiplateforme mais seule la version Windows a été testée.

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
  repro_zip.py          archive de reproductibilité (écriture et lecture)
  selftest.py           auto-test
ui/                     interface PySide6 (accueil + une page par étape)
tests/                  pytest, données synthétiques uniquement
```

## Données personnelles

Ce dépôt ne contient **aucune donnée réelle** : les fichiers Excel/CSV/ZIP/PDF sont ignorés par git
(`.gitignore`) et les tests utilisent des données synthétiques. Les fichiers produits par l'application
(Excel de répartition, ZIP) contiennent les noms et préférences des étudiants : à manipuler avec précaution.
Tout se calcule en local ; rien n'est envoyé sur Internet.

## Limites connues

- Les contraintes individuelles du classeur Excel (*Imposé* / *Interdit*) ne sont pas reprises.
- Un étudiant suit un groupe différent à chaque bloc ; il faut donc au moins autant de groupes que de blocs.
- Un étudiant peut être placé hors de ses préférences (en dernier recours, nombre minimal) : ce groupe est choisi sans
  préférence de sa part.
- Une garantie de prioritaires peut être infaisable si trop de prioritaires veulent le même groupe.
- La reproductibilité de l'affectation suppose que le départage ait été prouvé optimal (limite de temps non atteinte)
  et la même version de HiGHS ; la valeur optimale du coût, elle, est toujours retrouvée.
- Les fichiers `.xls` (ancien format) ne sont pas lus : enregistrer en `.xlsx`.
