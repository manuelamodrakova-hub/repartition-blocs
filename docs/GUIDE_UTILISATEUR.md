# Guide d'utilisation — Répartition de blocs

Ce guide s'adresse à la personne qui organise la répartition (aucune connaissance technique requise).
Pour comprendre ce que calcule le programme, voir [ALGORITHME.md](ALGORITHME.md) ; pour la liste complète des
fonctions, voir [FONCTIONNALITES.md](FONCTIONNALITES.md). Ce guide s'ouvre aussi depuis l'écran d'accueil de
l'application (bouton *Guide d'utilisation*).

## En bref

1. **Configurer** les groupes et leurs places, et le nombre de groupes que chaque étudiant a classés.
2. **Charger** le fichier Excel des préférences : l'application le vérifie.
3. **Lancer** la répartition (après avoir, si besoin, désigné des étudiants prioritaires), puis **enregistrer**
   l'Excel, le PDF et l'archive.

Tout se calcule sur votre ordinateur : rien n'est envoyé sur Internet.

## Démarrer l'application

- **Windows** : ouvrez le dossier `RepartitionBlocs` et double-cliquez sur `RepartitionBlocs.exe`. Aucune
  installation. Au premier lancement, Windows peut afficher « SmartScreen » (application non signée) : cliquez sur
  *Informations complémentaires* puis *Exécuter quand même*.
- **Mac** : clic droit sur l'application → *Ouvrir* → *Ouvrir* (première fois seulement).

## Écran d'accueil

| Bouton | Effet |
|---|---|
| **Nouvelle répartition** | Part d'une configuration vierge. |
| **Reprendre la dernière configuration** | Recharge les groupes, places et réglages de la dernière répartition lancée (mémorisés automatiquement). |
| **Ouvrir une archive ZIP…** | Recharge une répartition déjà effectuée à partir de son *archive de reproductibilité* : configuration, étudiants prioritaires et fichier des préférences. Pratique pour relancer avec une capacité modifiée. |
| **Préréglages** | Configurations enregistrées sous un nom depuis la page Configuration (par exemple « Stages hiver »). *Utiliser ce préréglage* ou *Supprimer*. |
| **Guide d'utilisation** | Ce document. |

Une fois une répartition commencée, une barre en haut de la fenêtre indique les 3 étapes : **Configuration →
Données étudiantes → Répartition**. Chaque page a un bouton *Retour* ; le bouton de droite fait avancer.

---

## Étape 1 — Configuration

| Réglage | Explication |
|---|---|
| **Titre** | Apparaît dans les rapports. |
| **Nombre de préférences par étudiant** | Combien de groupes chaque étudiant a classés (1 à 20). Il doit être **≤ au nombre de groupes**. Si un étudiant ne peut pas être placé dans l'un de ses choix, il est placé **en dernier recours** dans un autre groupe (voir l'étape 3). |
| **Groupes** | Tableau *nom* / *places*. Boutons *+ Ajouter un groupe*, *Supprimer la sélection*, *Exemple* (12 groupes de démonstration), *Tout effacer*. |

Sous le tableau, un résumé indique le nombre de groupes et le total de places, qui doit être au moins égal au
nombre d'étudiants.

> Les noms de groupes doivent être uniques (majuscules et accents ne comptent pas) et exactement ceux que les étudiants
> utilisent dans leurs réponses.

**Enregistrer comme préréglage…** mémorise cette configuration sous un nom : elle apparaît ensuite sur l'écran
d'accueil. La dernière configuration utilisée est de toute façon mémorisée automatiquement.

### Options avancées

Repliées par défaut ; les valeurs par défaut conviennent dans presque tous les cas.

| Réglage | Explication |
|---|---|
| **Fonction de coût** | *Rang au carré* (**défaut**, recommandé : évite qu'un étudiant se retrouve très loin de ses vœux), *Rang* (maximise la moyenne, certains étudiants peuvent être mal servis), *Exponentielle* (évite très fortement les derniers choix). |
| **Limite de temps** | Durée maximale de calcul (5 à 3 600 s ; 120 s par défaut). Largement suffisante en pratique. |
| **Plusieurs blocs** | Pour une répartition sur plusieurs périodes : chaque étudiant suit alors un groupe **différent** à chaque bloc, et les places sont *par bloc*. Choisissez le nombre de blocs (2 à 12) et, facultativement, un libellé et des dates par bloc (le bouton ✕ efface une date). |

Quand la configuration est invalide, le bouton *Continuer* reste bloqué et le motif est affiché (nom vide, place
< 1, doublon de nom, nombre de blocs supérieur au nombre de groupes, date de fin avant le début, etc.).

---

## Étape 2 — Données étudiantes

### Préparer le fichier

Formats acceptés : **`.xlsx`** et **`.csv`** (pas `.xls` : enregistrez-le en `.xlsx`). **La première ligne contient
les en-têtes des colonnes ; les réponses commencent à la deuxième ligne** (pas de titre ni de ligne vide au-dessus des
en-têtes). Dans un classeur Excel, seule la **première feuille** est lue. Une ligne par étudiant, avec :

- une colonne **Numéro d'étudiant** (en-têtes reconnus : « Numéro d'étudiant », « N° étudiant », « ID »,
  « Matricule », « Student ID »…). À défaut, les colonnes **Nom** et **Prénom** identifient l'étudiant, mais deux
  homonymes seraient alors confondus : préférez le numéro ;
- des colonnes **Nom** et **Prénom** (facultatives si un numéro existe : elles servent à l'affichage) ;
- N colonnes de préférences **nommées « Choix 1 », « Choix 2 », … « Choix N »** (« 1er choix », « Choix 1 [Groupe] »,
  etc. sont aussi reconnus) ;
- facultatif : une colonne d'horodatage (*Horodateur*, *Timestamp*…) si un étudiant peut avoir répondu plusieurs
  fois.

L'adresse e-mail n'est jamais utilisée pour identifier un étudiant (elle est simplement recopiée dans les exports).

Les réponses peuvent être des **noms de groupes** ou des **numéros de groupes** : elles doivent simplement
correspondre exactement aux noms donnés aux groupes à l'étape 1 (si le formulaire demande des numéros, nommez les
groupes `1`, `2`, … dans la configuration). Les autres colonnes (adresse, téléphone, remarques…) sont ignorées.

Le bouton **Télécharger un modèle Excel…** crée un fichier prêt à remplir (en-têtes corrects, ligne d'exemple, et
feuille des groupes autorisés).

### Charger le fichier

Cliquez **Parcourir…** ou glissez-déposez le fichier dans la zone prévue. Il est **immédiatement vérifié** ; une ligne
indique par quelle colonne les étudiants sont identifiés.

### Lire le résultat de la vérification

La liste affiche chaque problème avec sa **ligne**, sa **colonne** et un message.

| Gravité | Exemples | Conséquence |
|---|---|---|
| **Erreur** | Colonne « Choix k » manquante ou présente deux fois · choix vide · groupe inconnu (avec suggestion : « Vouliez-vous dire … ? ») · choix en double · numéro manquant · places insuffisantes · étudiant présent plusieurs fois **sans** horodatage, ou avec un horodatage vide ou illisible | Impossible de continuer : corrigez le fichier et rechargez-le. |
| **Avertissement** | Colonnes « Choix » en trop (ignorées) · étudiant présent plusieurs fois **avec** horodatage lisible (la dernière réponse est gardée) · choix en double ignoré | On peut continuer. |

**Choix en double.** Si un étudiant a classé deux fois le même groupe, c'est une erreur. Un bouton **Ignorer les choix
en double et continuer** apparaît alors : le choix répété est laissé vide et le fichier est accepté. Le bouton
*Ne plus ignorer…* revient en arrière.

Si tout est correct, un **aperçu** des premiers étudiants s'affiche et le bouton *Continuer* devient actif.

Astuce : les erreurs de nom de groupe viennent presque toujours d'une faute de frappe ou d'un groupe renommé.
Corrigez soit le fichier, soit le nom du groupe à l'étape 1 (ne mélangez pas les deux).

---

## Étape 3 — Répartition

La page rappelle la configuration (étudiants, groupes, places, préférences, fonction de coût).

### Étudiants prioritaires *(facultatif, section repliée)*

Par défaut, **tout le monde est traité de la même façon**. Cette section sert à garantir certains étudiants (raison
impérieuse, situation particulière…) :

- **Rang garanti** : 1 (défaut) = chaque étudiant de la liste obtient **son premier choix** ; 2 = l'un de ses deux
  premiers choix ; etc. C'est une **règle stricte** : si elle est impossible à tenir (trop de prioritaires pour le même
  groupe), un bandeau orange l'indique **dès que vous modifiez la liste**, avec les groupes surdemandés ; le calcul
  s'arrêterait de toute façon sur *Infaisable*. Avec plusieurs blocs, le rang garanti est au moins égal au nombre de
  blocs.
- **Ajouter** : tapez un nom ou un numéro d'étudiant (la liste, triée par nom, propose les correspondances), puis
  *Ajouter* ou Entrée. Un texte qui ne correspond à aucun étudiant du fichier — ou à plusieurs — est refusé.
- **Coller une liste…** : un étudiant par ligne (numéro, ou « Nom Prénom »).
- *Retirer la sélection*, *Vider la liste*.

### Lancer

1. Cliquez **Lancer la répartition**. Une barre de progression tourne ; la fenêtre reste utilisable. Le bouton
   **Annuler** interrompt le calcul (rien n'est conservé ; vous pouvez relancer ensuite).
2. Le **journal d'exécution** affiche la taille du modèle, le statut, l'objectif et la durée. Typiquement, moins
   d'une seconde à quelques secondes.
3. Le résultat affiché correspond toujours à la configuration et au fichier en cours : si vous revenez en arrière
   pour modifier l'un ou l'autre, il disparaît et il faut relancer le calcul. Un simple aller-retour sans
   modification le conserve.
3. À la fin, des **indicateurs** apparaissent (étudiants, rang moyen, % de 1er choix, etc.) et trois boutons
   d'enregistrement sont actifs.

**Statuts possibles**

- **Optimal** : meilleure solution possible.
- **Réalisable (limite de temps atteinte)** : solution valide, optimalité non prouvée ; relancez avec une limite de
  temps plus grande (options avancées).
- **Infaisable** : voir « Dépannage » ci-dessous.

**Groupe hors des préférences.** Si les choix d'un étudiant ne peuvent pas tous être satisfaits (groupes pleins), il est
placé **en dernier recours** dans un groupe qu'il n'a pas listé (rang N+1). Le nombre de ces affectations est **réduit au
minimum**. Un bandeau orange l'indique alors, avec **le nom des étudiants concernés et leur groupe** ; sinon un bandeau
vert confirme que tous les étudiants sont placés dans un de leurs choix. Ce groupe est choisi sans préférence de
l'étudiant : vous pouvez le recontacter, ou augmenter des places et relancer.

**Même résultat à chaque relance.** Quand plusieurs répartitions ont exactement le même coût, l'application en retient
toujours la même (départage déterministe), même si l'ordre des lignes du fichier change. Relancer avec les mêmes données
redonne donc la même affectation, étudiant par étudiant.

### Les trois enregistrements

| Bouton | Fichier | Contenu |
|---|---|---|
| **Répartition finale (Excel)** | `.xlsx` | *Vue étudiants* : une ligne par étudiant (numéro, nom, groupe et rang obtenus, rang moyen ; prioritaires en jaune). *Vue groupes-blocs* : la liste des étudiants de chaque groupe avec places et effectif. |
| **Statistiques et résultats (PDF)** | `.pdf` | Rapport A4 de 5 pages (6 avec plusieurs blocs) : synthèse, distribution des rangs, remplissage et rang moyen par groupe, demande vs places, popularité, tableau récapitulatif par groupe. |
| **Archive de reproductibilité (ZIP)** | `.zip` | Tout pour justifier, rejouer et rouvrir le résultat : fichier source **tel quel** (toutes ses colonnes et propriétés), préférences normalisées, configuration, priorités, résultats, journal, copie exacte du solveur, script `reproduce.py`, README et empreintes SHA-256. Inclut aussi l'Excel et le PDF. S'ouvre depuis l'écran d'accueil. |

Une archive reçue d'un tiers contient un script Python (`reproduce.py`) : ne l'exécutez que si vous faites confiance
à l'expéditeur. L'application elle-même n'exécute jamais le contenu d'une archive ; elle refuse une archive dont le
fichier source dépasse 50 Mo ou dont le nom n'est pas un simple nom de fichier.

> 🔒 Ces fichiers contiennent les **noms et préférences** des étudiants : ne les partagez qu'avec les personnes
> autorisées. Pour diffuser un résultat, utilisez une version anonymisée (ex. numéros à la place des noms).

**Nouvelle répartition** (en bas à droite) revient à l'écran d'accueil et efface les données chargées.

---

## Dépannage

| Message / symptôme | Cause probable | Que faire |
|---|---|---|
| « Capacité totale insuffisante » | Moins de places que d'étudiants. | Augmenter des places (étape 1). |
| « Aucune colonne d'identification des étudiants » | Pas de colonne numéro d'étudiant ni de couple Nom + Prénom. | Ajouter une colonne « Numéro d'étudiant » (ou Nom et Prénom). |
| **Infaisable** après le calcul | Rare sans étudiants prioritaires : places insuffisantes, ou plus de blocs que de groupes. | Augmenter des places ou réduire le nombre de blocs. |
| **Infaisable** avec des étudiants prioritaires | Trop de prioritaires veulent le même groupe : le message nomme les groupes surdemandés. | Augmenter le rang garanti, retirer des prioritaires, ou augmenter des places. |
| « Groupe inconnu … Vouliez-vous dire … ? » | Nom de groupe différent de la configuration (faute, espace, renommage). | Corriger le fichier ou le nom du groupe. |
| « Aucune colonne « Choix 1 » … sur la première ligne » | Les en-têtes ne sont pas sur la première ligne (titre ou ligne vide au-dessus), ou ne contiennent pas « Choix k ». | Supprimer les lignes au-dessus des en-têtes ; vérifier les en-têtes. |
| « Nombre de préférences incorrect » | Le fichier n'a pas N colonnes « Choix 1…N ». | Renommer les colonnes, ou ajuster le nombre de préférences (étape 1). |
| « Plusieurs colonnes désignent le choix k » | Deux en-têtes correspondent au même choix (ex. « Choix 1 » et « 1er choix »). | Garder une seule colonne par choix. |
| « Étudiant présent plusieurs fois… aucune colonne horodatage » | Doublons d'étudiants impossibles à départager. | Supprimer les lignes en trop, ou ajouter une colonne *Horodateur*. |
| « Étudiant présent plusieurs fois… horodatage vide ou illisible » | Une des lignes de l'étudiant n'a pas de date lisible : on ne peut pas savoir laquelle est la dernière. | Corriger la date, ou supprimer les lignes en trop. |
| « Doublon : … déjà choisi en Choix k » | Même groupe classé deux fois. | Corriger, ou cliquer *Ignorer les choix en double*. |
| Fichier `.xls` non lu | Ancien format Excel. | *Enregistrer sous* → `.xlsx`. |
| Windows/Mac bloque le lancement | Application non signée. | Voir « Démarrer l'application ». |
| « Départage interrompu par la limite de temps » dans le journal | Le calcul a atteint la limite de temps pendant le départage. | Le coût reste optimal ; augmenter la limite de temps pour une affectation reproductible. |

## Où sont mes réglages ?

La dernière configuration (`last_config.json`) et les préréglages (dossier `presets`) sont enregistrés dans :

- Windows : `%APPDATA%\RepartitionBlocs`
- Mac : `~/Library/Application Support/RepartitionBlocs`

Aucune donnée d'étudiant n'y est conservée, sauf le fichier d'une archive ZIP ouverte, copié dans `archive_ouverte`
le temps de la session : il est supprimé au retour à l'accueil et à la fermeture de l'application.

## Ce que l'application ne fait pas (encore)

- Imposer ou interdire un groupe pour un étudiant donné (le rang garanti des priorités s'en rapproche).
- Choisir, pour un étudiant placé hors de ses préférences, un groupe qui lui convient (voir étape 3).
- Lire des remarques libres ou des préférences de dates.
- Imposer un effectif minimum par groupe.

Pour ces cas, utilisez les **étudiants prioritaires** ou ajustez le résultat à la main après export.
