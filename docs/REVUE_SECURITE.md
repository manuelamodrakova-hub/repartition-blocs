# Revue de sécurité et de robustesse — notes pour la suite

Date : 2026-12-14. État du code : branche `fix/input-hardening` (PR #13), après les corrections de la première revue.

Méthode : une revue externe (sept points, cinq retenus et corrigés dans la PR #13), puis une recherche
adversariale sur quatre surfaces : fichier de préférences et exports, archives ZIP et JSON, solveur et paramètres
numériques, CI et empaquetage. Chaque point ci-dessous a été vérifié soit par lecture du code, soit en exécutant un
script de démonstration, soit par une requête GitHub en lecture seule. Rien n'est critique : l'application est
locale, mono-utilisateur, sans réseau. Les points sont classés par ordre de priorité suggéré, pas par gravité.

## État

Branche `fix/security-review` (sur `fix/input-hardening`) : points 1 à 8 corrigés, ainsi que, dans le point 10, les préréglages, les noms réservés, la bannière « départage non prouvé » et les dates. Restent : le point 9 (chaîne de publication, PR séparée) et, dans le point 10, la validation dans le fil de l'interface, les cas limites de l'API du solveur hors interface et la règle `.gitignore` de `tests/data/`.

## Modèle de menace

- L'utilisateur est de confiance. Les entrées qui ne le sont pas : les **réponses des étudiants** (un texte libre
  tapé dans le formulaire se retrouve dans les exports), un **fichier de préférences** ou une **archive ZIP** ou un
  **préréglage** reçus d'un collègue, et la **chaîne de publication** (dépôt public, Release « latest »).
- PySide6 6.8.3 n'arrête pas le processus sur une exception non rattrapée dans un slot : la trace part sur stderr
  (invisible dans l'exécutable) et l'action échoue en silence. Un « plantage » ci-dessous signifie donc : le clic ne
  fait rien, parfois avec un état à moitié mis à jour, sans message.

## Déjà corrigé (PR #13)

Nom du fichier source d'une archive réécrit tel quel sous le dossier de l'application (traversée de chemin) ; deux
colonnes désignant le même choix k ignorées en silence ; étudiant en double avec horodatage illisible et message
faux ; état résiduel de l'interface après « Recommencer », après un mauvais format, ou après un changement d'entrées.

## À faire, par ordre suggéré

### 1. Injection de formules dans les CSV de l'archive — sécurité, moyen

- Où : `repartition/repro_zip.py`, `_csv_bytes` (csv.writer brut) ; fichiers `input/preferences_normalisees.csv`,
  `input/priorites.csv`, `output/affectations.csv`.
- Quoi : l'export Excel principal passe par `literal_text` et est sûr (vérifié octet par octet, y compris un en-tête
  hostile). Les trois CSV de l'archive, non. Un étudiant dont le nom (ou le numéro) commence par `=`, `+`, `-`, `@`
  ou une tabulation, par exemple `=cmd|' /C calc'!A0` ou `=HYPERLINK(...)`, est écrit tel quel ; un collègue qui
  double-clique le CSV dans Excel exécute la formule (DDE demande confirmation, HYPERLINK non). Sans colonne de
  numéro, l'identifiant lui-même est « Nom Prénom », donc les trois fichiers sont touchés.
- Attention : `reproduce.py` relit les identifiants de ces CSV et le départage hache `student_keys`. Neutraliser
  en préfixant (`'` ou espace) impose de retirer le préfixe dans `REPRODUCE_PY` ; sinon donner aux CSV l'extension
  `.txt` pour qu'Excel ne les ouvre pas automatiquement, et le dire dans le README de l'archive.

### 2. Départage : affectation sous-optimale étiquetée « Optimal » — exactitude, moyen

- Où : `repartition/solver.py`, `COST_TOLERANCE = 1e-6` et la ligne `bound = Row(c, -inf, objective +
  COST_TOLERANCE * max(1, |objective|))` dans l'étape de départage.
- Quoi : la marge est **relative**. Dès que C* ≥ 10⁶ elle dépasse 1, alors que deux solutions entières diffèrent
  d'au moins 1. Le départage peut alors choisir une affectation de coût C*+1 ou C*+2, et `SolveResult.objective`
  garde C* : le journal, le PDF et `config.json` affichent un coût que l'affectation n'a pas.
- Reproduit (script `tiebreak_tol.py`) : 27 groupes, 20 préférences, coût « Exponentielle », cinq étudiants
  forcés au rang 20 ; objectif annoncé 2 621 461, coût réel 2 621 463, statut « Optimal », départage « Optimal ».
  Inatteignable avec « Rang au carré » et 8 préférences (objectif ≈ 2·10⁴, marge 0,02).
- Correction : marge absolue inférieure au plus petit pas de coût, par exemple
  `objective + min(0.5, COST_TOLERANCE * max(1, |objective|))` (les coûts sont entiers avec des poids à 1), et
  recalculer l'objectif à partir de la solution retournée. Changement de modèle : incrémenter `SOLVER_VERSION`,
  mettre à jour `docs/ALGORITHME.md` et garder `REPRODUCE_PY` synchronisé.

### 3. Bornes manquantes sur les entiers d'un JSON (préréglage, dernière configuration, archive) — robustesse, moyen

- `Config.validate()` boucle sur `range(self.n_blocs)` même après avoir noté que la valeur est hors de
  `1..MAX_BLOCS` : `n_blocs: 1e300` dans un préréglage ne termine jamais ; dans `last_config.json`, l'application ne
  montre jamais sa fenêtre (`StartPage.on_enter` → `load_last_config` → `validate`). `page_config.load_from_cfg`
  appelle `_rebuild_blocs(cfg.n_blocs)` avant toute validation (chemin archive) : 10 000 blocs = 6,5 s et mémoire
  non bornée.
- `capacity` n'a pas de borne supérieure (`validate` ne vérifie que `< 1`) : `2**70` passe la validation puis
  `OverflowError` dans `page_config._add_group` (`setData(EditRole, int(cap))`) ; la table affiche un groupe sans
  capacité et « Continuer » garde son état précédent. `n_blocs`, `n_prefs`, `time_limit` ≥ 2³¹ : même chose dans
  les `QSpinBox.setValue`.
- `json.loads` accepte `Infinity` et `1e400` : `int(inf)` lève `OverflowError`, non rattrapé par les tuples
  `except (KeyError, TypeError, ValueError)` de `Config.from_dict` / `Priorities.from_dict` ni par les
  `except (OSError, ValueError)` de `page_start` ; 100 000 `[` imbriqués lèvent `RecursionError` depuis `load_zip`
  et `Config.load`.
- Nombre de groupes non borné : le contrôle des doublons de `validate()` (`low.count(n) for n in low`) est
  quadratique et `page_config._on_change` l'appelle à chaque frappe. Archive de 46 Ko avec 20 000 groupes :
  ouverture 6 s puis 5 s par caractère tapé dans le titre.
- Correction groupée : dans `from_dict`, rejeter (`ValueError`) les valeurs non finies et hors bornes
  (`n_blocs`/`n_prefs` dans les `MAX_*` existants, capacité ≤ 10⁶, `time_limit` 1..86 400, `MAX_GROUPS` de
  quelques centaines) ; `validate()` sort tôt quand `n_blocs` est hors bornes et utilise `collections.Counter` ;
  ajouter `OverflowError` et `RecursionError` aux tuples, en les convertissant en `ValueError` dans `load_zip` et
  `Config.load` ; `open_archive`, `_use_preset` et `_last` rattrapent `Exception` et l'affichent dans la bannière.
  Au passage, `validate()` ne vérifie pas `time_limit` (`-5` passe ; le spinbox clampe, `reproduce.py` non).

### 4. Pas de limite de taille sur les entrées de l'archive — robustesse, faible à moyen

- Où : `load_zip` (`z.read` de `config.json` et du fichier source, gardé dans `Archive.source_bytes`) puis
  `page_start.open_archive` (`write_bytes` dans `archive_ouverte`).
- Reproduit : une archive de 398 Ko contenant 400 Mio de « 0 » compressés → 400 Mo en mémoire et 400 Mo écrits
  dans le profil utilisateur en 2,4 s ; avec zip64, plusieurs Go (`MemoryError` non rattrapé, ou disque plein).
- Correction : comparer `z.getinfo(name).file_size` à une limite (2 Mo pour `config.json`, ~50 Mo pour le fichier
  source) avant `z.read`, et borner `len(names)`.

### 5. Caractères qui cassent les exports — robustesse, faible

- **Mathtext matplotlib** : `report_pdf.py` ne désactive pas l'analyse `$...$`. Un nom de groupe, un titre, un
  libellé de bloc ou le **nom du fichier source** contenant `$x^$` fait échouer `build_pdf` (`ParseSyntaxException`),
  et `save_zip` construit le PDF en premier, donc l'archive aussi. Correction : `matplotlib.rcParams["text.parse_math"]
  = False` après `matplotlib.use("Agg")`.
- **Caractères de contrôle** (`\x01`–`\x08`, `\x0e`–`\x1f`) dans un nom, un numéro ou un e-mail d'un CSV :
  `validation.clean` ne les retire pas, openpyxl lève `IllegalCharacterError` dans `build_excel` ; le calcul réussit
  mais ni l'Excel ni l'archive ne peuvent être enregistrés. Seul le CSV est un vecteur (XML 1.0 les interdit dans un
  xlsx). Correction : un `re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", s)` dans `clean()`.

### 6. Injection HTML dans les bannières en texte riche — affichage, faible

- Où : `ui/widgets.py` (`Banner` est en `RichText`) ; `page_run.off_list_text` (libellé de l'étudiant, noms de
  groupes), `page_run._refresh_summary` (titre, libellés de blocs venant d'un `config.json`), `page_data.load_file`
  (nom de fichier), `priorities_panel` (texte collé), `page_start`.
- Reproduit : nom d'étudiant `<span style="font-size:40pt;color:red">PIRATE</span><img src="file:///…/x.png">`
  placé hors préférences → balisage rendu, image locale chargée. Les liens `<a>` sont inertes (`openExternalLinks`
  n'est activé nulle part sauf la boîte du guide, aucun slot `linkActivated`). Impact : usurpation d'affichage
  (masquer les autres étudiants hors liste, simuler une bannière verte). Correction : `html.escape()` sur toute
  chaîne utilisateur avant interpolation (un petit `esc()` dans `widgets.py`).

### 7. Noms de groupes distincts pour `validate()` mais fusionnés par `validation.norm()` — exactitude, faible

- `Config.validate()` dédoublonne sur `strip().casefold()` ; `validation.norm()` retire en plus les accents et
  compresse les espaces, et `canon = {norm(n): n}` garde le dernier. « Chirurgie » + « Chirurgié » passent la
  validation ; tout étudiant qui écrit « Chirurgie » est lu comme « Chirurgié », le premier groupe ne reçoit jamais
  un choix listé. Correction : même normalisation des deux côtés (petit module partagé, pour garder `solver.py`
  autonome).

### 8. Confidentialité — faible

- Après « Ouvrir une archive ZIP… », une copie complète du fichier source (noms + préférences) reste dans
  `%APPDATA%\RepartitionBlocs\archive_ouverte\` (profil itinérant, donc potentiellement synchronisé et sauvegardé)
  jusqu'à l'ouverture d'une autre archive ; jamais effacée à la fermeture. Correction : effacer le dossier dans
  `MainWindow.closeEvent` et `restart`, ou le placer sous `%LOCALAPPDATA%` / `tempfile` ; à terme, laisser
  `validate()` accepter des octets pour ne rien écrire.
- L'archive embarque le fichier source **tel quel** : colonnes supplémentaires du formulaire (remarques libres,
  e-mails, horodatages), feuilles cachées, propriétés Office (auteur, dernier enregistrement), macros d'un `.xlsm`.
  Voulu, mais le README de l'archive ne mentionne que « préférences et noms ». À documenter dans le guide et le
  README, ou proposer une option.
- L'archive est porteuse de code (`code/solver.py`, `code/reproduce.py`) et `load_zip` ne vérifie pas
  `checksums.sha256` : aucune preuve d'intégrité. L'application n'exécute jamais le contenu d'une archive ; c'est le
  destinataire qui lance `reproduce.py`. À dire dans le guide : traiter une archive reçue comme non fiable.

### 9. Chaîne de publication (`.github/workflows/build.yml`) — moyen, PR séparée

Constaté le 2026-12-14 avec `gh api` : la Release « latest » contient `RepartitionBlocs-macos-arm64.zip` téléversé
par un compte humain (le job macOS du commit annoncé n'a jamais exécuté une étape : runner jamais attribué, job
annulé), alors que le corps de la Release affirme que les deux paquets sont construits depuis `main`.

- `permissions: contents: write` est au niveau du workflow : le job `check`, qui exécute le code d'une pull request
  (même dépôt), dispose d'un jeton qui peut pousser sur `main`, déplacer le tag `latest` ou remplacer les paquets.
  Les PR de forks sont rétrogradées en lecture seule par GitHub. Correction : `contents: read` au niveau du
  workflow, `write` uniquement sur le job qui publie, `persist-credentials: false` sur les checkouts qui ne poussent
  pas.
- Les étapes « tag latest » et « Release latest » sont **dans chaque job de la matrice** (`fail-fast: false`) : deux
  `git push --force` et deux `action-gh-release` concurrents sur la même Release, et un OS en échec laisse une
  Release mixte (c'est l'état actuel). Correction : un job `release` avec `needs: build`, qui télécharge les deux
  artefacts (`actions/download-artifact`) et publie une seule fois ; ajouter `timeout-minutes` sur `build` (un
  dialogue modal de l'auto-test bloquerait 6 h).
- Actions épinglées sur des tags mutables. Formes SHA relevées le 2026-12-14 :
  `actions/checkout@11d5960a326750d5838078e36cf38b85af677262 # v4.4.0`,
  `astral-sh/setup-uv@36300bab3f61b84e19f32b6bd26b7897f3c7e951 # v10.4.2`,
  `actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02 # v4.6.2`,
  `softprops/action-gh-release@3bb12739c298aeb8a4eeaf626c5b8d85266b0e65 # v2.6.2` ; ajouter
  `.github/dependabot.yml` (`package-ecosystem: github-actions`).
- Aucune protection de branche ni ruleset (`branches/main/protection` → 404, `rulesets` → `[]`) : tout
  collaborateur peut pousser sur `main` ou un tag `v*` sur n'importe quel commit, et le workflow le publie comme
  version officielle. Réglage du dépôt, pas du code : ruleset sur `main` (PR + statut `check` requis) et sur `v*`.
- Règle à adopter : les paquets d'une Release ne sont téléversés que par le workflow ; un `SHA256SUMS` écrit par le
  workflow (ou `actions/attest-build-provenance`) rend un téléversement manuel détectable.
- Mineur : `pyright` (wrapper PyPI) télécharge le paquet npm à la première exécution, hors `uv.lock` ; acceptable,
  ou ne l'exécuter que dans le job `check` en lecture seule.

### 10. Divers — info

- Préréglages : `list_presets` rend les noms bruts de fichiers, `preset_path` les réassainit ; un fichier `a+b.json`
  ou `.hidden.json` déposé à la main est listé mais « illisible » et indélébile depuis l'interface. Garder une
  correspondance nom → chemin issue du `glob`.
- `_is_bare_name` accepte les noms réservés Windows (`CON`, `aux.csv`, `COM1.xlsx`) et les flux alternatifs
  (`x.xlsx:stream`) ; inoffensif sur Windows 11 26200 (fichiers ordinaires), comportement « périphérique » possible
  sur Windows 10. Option : écrire le fichier source sous un nom fixe avec l'extension d'origine filtrée par liste
  blanche.
- `validate()` et `check_guarantee` (panneau des priorités, limite 10 s) tournent dans le fil de l'interface :
  un CSV de 300 000 lignes gèle la fenêtre ~1 min ; un xlsx de 10 Ko dont une cellule contient 10 Mo gèle ~40 s
  (tables Qt avec texte non borné). Tronquer les textes copiés dans `Issue.message`, `Student.name` et les cellules
  (200 caractères), ou passer la validation dans le `Worker` existant.
- Bannière de fin : `r.tie_break == "Non prouvé"` (limite de temps atteinte pendant le départage) n'apparaît que
  dans le journal ; la bannière dit « solution optimale ». Afficher « départage non prouvé : affectation non
  reproductible ».
- Dates de blocs : `date.fromisoformat` (Python 3.12) accepte `20200101` ou `2020-W05-1`, `QDate.fromString(ISODate)`
  non ; l'archive se charge avec des dates vides. Normaliser par `date.fromisoformat(d).isoformat()` dans
  `from_dict`.
- API du solveur hors interface (pertinent pour `reproduce.py` avec un `config.json` trafiqué) : `n_blocs < 0`
  lève une erreur numpy ; modèle vide → message « Limite de temps atteinte » trompeur ; « Exponentielle » avec rang
  ≥ 1025 → `OverflowError` ; `guarantee_rank ≤ 0` et indices hors plage ignorés en silence ; `student_keys` en
  double acceptées (dépendance à l'ordre) ; poids `NaN` → HiGHS ne rend jamais la main.
- `.gitignore` : efficace (vérifié avec `git check-ignore`), aucune donnée jamais commitée. La règle
  `!tests/data/*.xlsx` est une porte ouverte à un `git add` de vraies données : les tests fabriquent leurs
  fichiers, la règle peut être retirée. `CLAUDE.md` y est ignoré alors que le fichier se dit versionné.

## Vérifié et sans problème

- Export Excel principal et modèle : toutes les chaînes en `inlineStr`, aucun élément `<f>`, y compris pour un
  en-tête de colonne hostile ; titres de feuilles constants ; aucun lien ni format numérique.
- Aucune chaîne utilisateur n'entre dans le code généré de l'archive (`REPRODUCE_PY` est une constante,
  `requirements.txt` n'interpole que des versions) ni dans les noms des membres du ZIP (hors nom de base du fichier
  source de l'utilisateur, désormais validé).
- Noms de fichiers proposés à l'enregistrement : constants datés, jamais dérivés du titre.
- Pas de chemin d'une archive ou d'un préréglage vers `solver.solve` qui contourne `validate()` : la page
  Configuration désactive « Continuer » sur toute erreur, `leave()` relit les widgets (clamp des spinbox),
  `Priorities.validate` tourne avant le `Worker`.
- Confusion de types dans `from_dict` (groupes en chaîne/dict/None, priorités en chaîne, config en liste, NaN,
  entiers de 5 000 chiffres) : toujours une `ValueError` rattrapée.
- Horodatages : 14 valeurs étranges (`1e400`, `∞`, `2024-13-45`, chaîne de 100 Ko) sans exception.
- Expressions régulières des en-têtes : `clean()` compresse les espaces avant la recherche, pas de retour arrière
  quadratique ; 50 000 en-têtes traités.
- Départage par hachage : SHA-256 d'une chaîne UTF-8, déterministe entre plateformes et versions de Python,
  indépendant de l'ordre des lignes.
- `environment` de l'archive : versions de Python, de l'OS et des bibliothèques seulement ; ni nom d'utilisateur,
  ni hôte, ni chemin. Fichiers générés : auteur « openpyxl » / « Matplotlib ».
- CI : pas de `pull_request_target` ni `workflow_run` ; `uv sync --locked` partout, `uv.lock` avec 165 empreintes,
  dépôts PyPI uniquement ; aucune expression injectable dans les `run:` ; cache clé sur `uv.lock`, non partagé
  des PR vers `main`. Spec PyInstaller : `datas` limités au solveur et au guide, pas de chemin local.
- `archive_dir()` : `rmtree` limité à `archive_ouverte` ; Python 3.12 refuse de suivre un lien symbolique ou une
  jonction ; planter l'un ou l'autre exige déjà l'accès au profil.
- Double lancement du calcul impossible (`is_running()`, boutons désactivés) ; `Cancel` honoré dans HiGHS et entre
  les étapes.
