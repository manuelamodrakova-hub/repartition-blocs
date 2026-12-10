# Guide d'utilisation — Répartition de blocs

Ce guide s'adresse à la personne qui organise la répartition (aucune connaissance technique requise).
Pour comprendre ce que calcule le programme, voir [ALGORITHME.md](ALGORITHME.md) ; pour la liste complète des
fonctions, voir [FONCTIONNALITES.md](FONCTIONNALITES.md).

## En bref

1. **Configurer** les groupes, leurs places, le nombre de blocs.
2. **Récolter** les préférences des étudiants (formulaire Google généré par l'application, ou votre propre fichier Excel).
3. **Charger** le fichier de réponses : l'application le vérifie.
4. *(Facultatif)* Désigner des **étudiants prioritaires**.
5. **Lancer** la répartition, puis **télécharger** l'Excel, le PDF et l'archive.

Tout se calcule sur votre ordinateur : rien n'est envoyé sur Internet.

## Démarrer l'application

- **Windows** : ouvrez le dossier `RepartitionBlocs` et double-cliquez sur `RepartitionBlocs.exe`. Aucune
  installation. Au premier lancement, Windows peut afficher « SmartScreen » (application non signée) : cliquez sur
  *Informations complémentaires* puis *Exécuter quand même*.
- **Mac** : clic droit sur l'application → *Ouvrir* → *Ouvrir* (première fois seulement).

Une barre en haut de la fenêtre indique les 5 étapes : **Configuration → Choix → Données → Priorités →
Répartition**. Chaque page a un bouton *Retour* ; le bouton de droite fait avancer (*Continuer*, puis *Nouvelle
répartition* à la fin pour recommencer).

---

## Étape 1 — Configuration

Deux onglets.

### Onglet *General*

| Réglage | Explication |
|---|---|
| **Un seul bloc / Plusieurs blocs** | Un bloc = chaque étudiant va dans un seul groupe. Plusieurs blocs = il passe par plusieurs groupes **différents**, un par bloc. |
| **Numéro de blocs** *(plusieurs blocs seulement)* | De 2 à 12. |
| **Nombre de préférences** | Combien de groupes chaque étudiant classe (1 à 20). Il doit être **≤ au nombre de groupes**. Si un étudiant ne peut pas être placé dans l'un de ses choix, il est placé **en dernier recours** dans un autre groupe (voir l'étape 5). |
| **Groupes** | Tableau *nom* / *capacité*. La capacité = **places par bloc**. Boutons *+ Ajouter un groupe* et *Supprimer la sélection*. |

Sous le tableau, un résumé indique le nombre de groupes et le total de places par bloc. Le total doit être au moins
égal au nombre d'étudiants.

Boutons en bas : **Charger une configuration…** / **Enregistrer la configuration…** (fichier JSON, utile pour
réutiliser les groupes d'une année à l'autre), **Exemple** (12 groupes de démonstration), **Tout effacer**. La
dernière configuration valide est **mémorisée automatiquement** et rechargée au prochain lancement.

> Les noms de groupes doivent être uniques (majuscules et accents ne comptent pas) et exactement ceux que les étudiants
> utiliseront dans leurs réponses.

### Onglet *Personalisation*

| Réglage | Explication |
|---|---|
| **Titre** | Apparaît dans le PDF et le formulaire. |
| **Blocs** | Libellé (« Bloc 1 » par défaut) et dates de début/fin, facultatifs. Le bouton ✕ efface une date. |
| **Fonction de coût** | *Rang*, *Rang au carré* (**défaut**) ou *Exponentielle*. Voir ci-dessous. |
| **Limite de temps** | Durée maximale de calcul (5 à 3 600 s ; 120 s par défaut). Largement suffisante en pratique. |

**Quelle fonction de coût choisir ?**

- *Rang au carré* : recommandé. Évite qu'un étudiant se retrouve très loin de ses vœux, quitte à accepter des 2e ou
  3e choix plus nombreux.
- *Rang* : maximise le nombre de premiers choix en moyenne, mais certains étudiants peuvent être mal servis.
- *Exponentielle* : évite très fortement les derniers choix.

Quand la configuration est invalide, le bouton *Continuer* reste bloqué et le motif est affiché (nom vide, capacité
< 1, doublon de nom, nombre de blocs supérieur au nombre de groupes, date de fin avant le début, etc.).

---

## Étape 2 — Choix : comment récolter les préférences ?

Deux boutons :

- **Continuer vers Données Étudiantes** : vous avez déjà un fichier de réponses.
- **Générer formulaire** : l'application prépare un **formulaire Google**.

### Générer le formulaire Google

La page affiche le guide pas à pas et trois boutons : **Enregistrer le script et le guide…** (produit
`formulaire_google.gs`, le script Google Apps Script, et le guide), **Copier le script** et **Ouvrir
script.google.com**.

Marche à suivre :

1. Allez sur <https://script.google.com> et créez un **nouveau projet**.
2. Collez le contenu du fichier `.gs`, enregistrez.
3. Choisissez la fonction `creerFormulaire` et cliquez **Exécuter** ; autorisez l'accès à Google.
4. Ouvrez le **journal d'exécution** : le lien du formulaire (à envoyer aux étudiants) et le lien d'édition s'y
   affichent.

Le formulaire est une **grille** : lignes = *Choix 1 … Choix N*, colonnes = groupes, **une seule réponse par
colonne**. Un étudiant ne peut donc **pas choisir deux fois le même groupe**. Le formulaire collecte l'adresse
e-mail et limite à une réponse par personne (si votre compte le permet).

> ⚠ Ce script n'a pas encore été exécuté dans Google : à la première utilisation, faites un essai (y compris
> tenter de choisir deux fois le même groupe) avant de l'envoyer aux étudiants. La restriction de connexion
> demande un compte Google Workspace ; si elle n'est pas disponible, un avertissement est simplement journalisé.

Une fois les réponses récoltées, exportez-les depuis Google Forms (*Réponses → Lier à Sheets → Fichier →
Télécharger → .xlsx*) et passez à l'étape 3.

---

## Étape 3 — Données étudiantes

### Préparer le fichier

Formats acceptés : **`.xlsx`** et **`.csv`** (pas `.xls` : enregistrez-le en `.xlsx`). Le fichier doit contenir :

- une colonne **« Numéro d'étudiant »** (aussi reconnus : *N° étudiant*, *ID*, *Matricule*) : c'est elle qui
  identifie chaque étudiant ; *Nom* et *Prénom* ne servent alors qu'à l'affichage. **Sans cette colonne**, le fichier
  reste accepté : l'application génère un numéro à 8 chiffres par étudiant à partir de son nom. Deux lignes au même
  nom sont alors un seul étudiant, et les noms presque identiques sont signalés (faute de frappe corrigée ?) ;
- N colonnes de préférences **nommées « Choix 1 », « Choix 2 », … « Choix N »** (les en-têtes de type « 1er
  choix », « Choix 1 [Groupe] » etc. sont aussi reconnus) ;
- facultatif : une colonne d'horodatage (*Horodateur*, *Timestamp*…).

Le bouton **Télécharger un modèle Excel…** crée un fichier prêt à remplir (en-têtes corrects, exemple, et feuille
des groupes autorisés).

Les lignes d'en-tête peuvent être précédées de quelques lignes vides ; la première feuille contenant des colonnes
« Choix » est utilisée.

### Charger le fichier

Cliquez **Parcourir…** ou glissez-déposez le fichier dans la zone prévue. Il est **immédiatement validé**. Deux réglages :

- **Réponses multiples** : un étudiant qui répond deux fois (par exemple pour corriger son nom) garde le même
  numéro : seule sa dernière réponse compte. Deux étudiants de même nom ont des numéros différents et restent
  distincts ; ils apparaissent partout sous la forme « Nom Prénom (numéro) ».
- **Tolérer les doublons de choix** : si une personne a mis le même groupe deux fois, par défaut c'est une
  **erreur** ; cochée, c'est un avertissement et la deuxième occurrence est **ignorée**.

### Lire le résultat de la validation

La liste affiche chaque problème avec sa **ligne**, sa **colonne** et un message.

| Gravité | Exemples | Conséquence |
|---|---|---|
| **Erreur** | Colonne « Choix k » manquante · choix vide · groupe inconnu (avec suggestion : « Vouliez-vous dire … ? ») · doublon de choix · capacité totale insuffisante · ni numéro d'étudiant ni nom · numéro d'étudiant manquant · même numéro présent plusieurs fois **sans** horodatage | Impossible de continuer : corrigez le fichier et rechargez-le. |
| **Avertissement** | Colonnes « Choix » en trop (ignorées) · doublon toléré · étudiant présent plusieurs fois **avec** horodatage (la dernière réponse est gardée) | On peut continuer. |

Si tout est correct, un **aperçu** des premiers étudiants s'affiche et le bouton *Continuer* devient actif.

Astuce : les erreurs de nom de groupe viennent presque toujours d'une faute de frappe ou d'un groupe renommé.
Corrigez soit le fichier, soit le nom du groupe à l'étape 1 (ne mélangez pas les deux).

---

## Étape 4 — Priorités *(facultatif)*

Par défaut, **tout le monde est traité de la même façon** (liste vide). Cette étape sert à favoriser certains
étudiants (raison impérieuse, situation particulière…).

- **Poids par défaut** (3) : plus il est élevé, plus l'étudiant a de chances d'obtenir ses premiers choix. Bouton
  *Appliquer à toute la liste* pour uniformiser.
- **Garantir aux prioritaires un choix de rang ≤** : 0 (« aucune garantie ») par défaut. Avec par exemple 1, **chaque
  prioritaire obtient son premier choix**, sans exception ; avec 2, l'un de ses deux premiers choix. Contrairement au
  poids, c'est une **règle stricte** : si elle est impossible à tenir (trop de prioritaires pour le même groupe), le calcul
  s'arrête et indique quels groupes sont surdemandés. Avec plusieurs blocs, le rang garanti doit être au moins égal au
  nombre de blocs.
- **Ajouter** : tapez dans le champ de recherche (le nom se complète), puis *Ajouter*.
- **Coller une liste…** : un numéro d'étudiant par ligne (un nom est accepté s'il n'est porté que par un étudiant).
- Le **poids** de chaque étudiant se règle individuellement dans le tableau (1 à 100).
- *Retirer la sélection*, *Vider la liste*.

> Un poids de 3 signifie que chaque « pas de déception » de cet étudiant compte 3 fois plus dans le calcul. C'est
> une **forte préférence**, pas une garantie. Pour une garantie, utilisez le rang garanti ci-dessus. Voir
> [ALGORITHME.md §5](ALGORITHME.md).

Un compteur indique le nombre d'étudiants prioritaires, ou « Aucune priorité (par défaut) ».

---

## Étape 5 — Répartition

La page rappelle la configuration (étudiants, groupes, blocs, préférences, fonction de coût, priorités).

1. Cliquez **Repartition**. Une barre de progression tourne ; la fenêtre reste utilisable.
2. Le **journal d'exécution** affiche la taille du modèle, le statut, l'objectif et la durée. Typiquement, moins
   d'une seconde à quelques secondes.
3. À la fin, des **indicateurs** apparaissent (étudiants, rang moyen, % de 1er choix, etc.) et trois boutons de
   téléchargement sont actifs.

**Statuts possibles**

- **Optimal** : meilleure solution possible. 
- **Réalisable (limite de temps atteinte)** : solution valide, optimalité non prouvée ; relancez avec une limite de temps plus grande.
- **Infaisable** : voir « Dépannage » ci-dessous.

**Groupe hors des préférences.** Si les choix d'un étudiant ne peuvent pas tous être satisfaits (groupes pleins), il est
placé **en dernier recours** dans un groupe qu'il n'a pas listé (rang N+1). Le nombre de ces affectations est **réduit au
minimum**. Un bandeau orange l'indique alors, avec **le nom des étudiants concernés et leur groupe** ; sinon un bandeau vert
confirme que tous les étudiants sont placés dans un de leurs choix. Ce groupe est choisi sans préférence de l'étudiant :
vous pouvez le recontacter, ou augmenter des capacités et relancer.

### Les trois téléchargements

| Bouton | Fichier | Contenu |
|---|---|---|
| **Répartition finale (Excel)** | `.xlsx` | *Vue étudiants* : une ligne par étudiant (identité, groupe et rang obtenus à chaque bloc, rang moyen ; prioritaires en jaune). *Vue groupes-blocs* : pour chaque bloc, la liste des étudiants de chaque groupe avec capacité et effectif. |
| **Statistiques et résultats (PDF)** | `.pdf` | Rapport A4 de 5 à 6 pages : synthèse, distribution des rangs, remplissage et rang moyen par groupe, demande vs capacité, popularité, comparaison entre blocs (si plusieurs), tableau récapitulatif par groupe. |
| **Archive de reproductibilité (ZIP)** | `.zip` | Tout pour justifier et rejouer le résultat : fichier source, préférences normalisées, configuration, résultats, journal, copie exacte du solveur, script `reproduce.py`, README et empreintes SHA-256. Inclut aussi l'Excel et le PDF. |

> 🔒 Ces fichiers contiennent les **noms et préférences** des étudiants : ne les partagez qu'avec les personnes
> autorisées. Pour diffuser un résultat, utilisez une version anonymisée (ex. codes à la place des noms).

---

## Dépannage

| Message / symptôme | Cause probable | Que faire |
|---|---|---|
| « Capacité totale insuffisante » | Moins de places que d'étudiants. | Augmenter des capacités (étape 1). |
| **Infaisable** après le calcul | Rare sans rang garanti : capacités totales insuffisantes, ou plus de blocs que de groupes. | Augmenter des capacités ou réduire le nombre de blocs. |
| **Infaisable** avec un rang garanti | Trop de prioritaires veulent le même groupe : le message nomme les groupes surdemandés. | Augmenter le rang garanti, retirer des prioritaires, ou augmenter des capacités. |
| « Groupe inconnu … Vouliez-vous dire … ? » | Nom de groupe différent de la configuration (faute, espace, renommage). | Corriger le fichier ou le nom du groupe. |
| « Nombre de préférences incorrect » | Le fichier n'a pas N colonnes « Choix 1…N ». | Renommer les colonnes, ou ajuster le nombre de préférences (étape 1). |
| « Aucune colonne « Numéro d'étudiant » : un numéro à 8 chiffres a été généré… » | Le fichier n'a pas de numéros : ils sont créés à partir des noms. | On peut continuer. Deux vrais homonymes seraient confondus : dans ce cas, ajouter une colonne « Numéro d'étudiant ». |
| « Noms très proches : « … » et « … » » | Peut-être la même personne ayant répondu deux fois en corrigeant son nom. | Vérifier ; si c'est la même personne, supprimer la réponse en trop et recharger. |
| « Homonymes : « … » correspond à 2 numéros d'étudiant » | Deux étudiants différents portent le même nom. | Rien à faire : ils sont distingués par leur numéro. Vérifiez seulement que ce sont bien deux personnes. |
| « Numéro d'étudiant « … » présent 2 fois… aucune colonne horodatage » | Réponses multiples d'un étudiant impossibles à départager. | Supprimer les lignes en trop, ou ajouter une colonne *Horodateur*. |
| « Doublon : … déjà choisi en Choix k » | Même groupe classé deux fois. | Corriger, ou cocher *Tolérer les doublons*. |
| Fichier `.xls` non lu | Ancien format Excel. | *Enregistrer sous* → `.xlsx`. |
| Windows/Mac bloque le lancement | Application non signée. | Voir « Démarrer l'application ». |
| Résultat différent en relançant | Plusieurs solutions de **même coût** : l'application ne départage pas ces égalités et le solveur peut en retourner une autre (surtout si l'ordre des lignes du fichier change). | Normal : le coût total est identique, pas forcément chaque affectation. **Conservez le fichier Excel ou l'archive ZIP de la répartition retenue** : relancer ne garantit pas de retrouver les mêmes placements. |

## Où sont mes réglages ?

La dernière configuration est enregistrée dans `last_config.json` :

- Windows : `%APPDATA%\RepartitionBlocs`
- Mac : `~/Library/Application Support/RepartitionBlocs`

## Ce que l'application ne fait pas (encore)

- Imposer ou interdire un groupe pour un étudiant donné (le rang garanti des priorités s'en rapproche).
- Choisir, pour un étudiant placé hors de ses préférences, un groupe qui lui convient (voir étape 5).
- Lire les remarques libres du formulaire ni les préférences de dates (A/B/C).
- Imposer un effectif minimum par groupe.

Pour ces cas, utilisez les **priorités** (poids ou rang garanti) ou ajustez le résultat à la main après export.
