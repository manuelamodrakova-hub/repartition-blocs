# L'algorithme de répartition — document autonome

Ce document explique **ce que calcule** l'application, **pourquoi** le résultat est optimal et **comment** régler le
modèle. Il se lit sans avoir ouvert l'application ni le code. Le code correspondant est `repartition/solver.py`
(un seul fichier, dépendances : `numpy` et `highspy`).

Les formules sont écrites en LaTeX (`$…$` et `$$…$$`), affichées par GitHub, VS Code, Typora, etc.

## 1. Le problème

On a :

- $E$ étudiants ; chacun a classé ses $N$ groupes préférés ($k=1$ = le plus souhaité) ;
- $G$ groupes, chacun avec une **capacité** $C_g$ (places **par bloc**) ;
- $T$ blocs (périodes). Avec $T=1$, chaque étudiant va dans un seul groupe ; avec $T>1$, il suit **un groupe par
  bloc, tous différents**.

On cherche l'affectation qui rend les étudiants **globalement les plus satisfaits possible**, sans dépasser une
capacité. « Satisfait » se mesure par le **rang** $k$ du choix obtenu ($1$ = premier choix, $2$ = deuxième, …).

Ce n'est pas un tirage au sort ni une heuristique « glouton, étudiant par étudiant » : l'ordre de passage des
étudiants n'a aucune influence, et on obtient la **meilleure** solution possible au sens du critère ci-dessous
(ou un message qui explique pourquoi aucune solution n'existe).

## 2. Le modèle (programme linéaire en nombres entiers)

### 2.1 Notation

| Symbole | Sens |
|---|---|
| $\mathcal E,\ \mathcal G,\ \mathcal T=\{1,\dots,T\}$ | étudiants, groupes, blocs |
| $C_g$ | capacité du groupe $g$ (par bloc) |
| $w_i \ge 1$ | poids de l'étudiant $i$ ; $w_i=1$ pour tous dans l'application (le solveur accepte d'autres valeurs, section 5.1) |
| $L_i$ | ensemble des choix **valides** de $i$ : couples $(k,g)$ — un choix vide, inconnu ou répété est ignoré, et chaque choix garde son **rang d'origine** |
| $\mathcal P^{\text{liste}}$ | **options listées** $p=(i,k,g)$ avec $(k,g)\in L_i$ : « $i$ a mis $g$ au rang $k$ » |
| $\mathcal P^{\text{hors}}$ | **options hors liste** $p=(i,N{+}1,g)$ avec $g$ non listé par $i$ (section 3) |
| $\mathcal P=\mathcal P^{\text{liste}}\cup\mathcal P^{\text{hors}}$, $\mathcal P_i$ | toutes les options, et celles de l'étudiant $i$ |
| $k_p,\ g_p,\ i_p$ | rang, groupe et étudiant de l'option $p$ |
| $c(k)$ | coût du rang $k$ (section 4) |

### 2.2 Variables

Pour chaque option $p\in\mathcal P$ et chaque bloc $t\in\mathcal T$ :

$$
x_{p,t}=\begin{cases}1 & \text{si l'étudiant } i_p \text{ suit le groupe } g_p \text{ au bloc } t,\\ 0 & \text{sinon.}\end{cases}
$$

Il y a donc $|\mathcal P|\times T$ variables (ex. : $251\times 8\times 1\approx 2\,000$).

### 2.3 Contraintes

$$
\begin{aligned}
&\text{(1)}\quad \sum_{p\in\mathcal P_i} x_{p,t}=1 &&\forall i\in\mathcal E,\ \forall t\in\mathcal T\\
&\text{(2)}\quad \sum_{t\in\mathcal T} x_{p,t}\le 1 &&\forall p\in\mathcal P \quad(\text{si } T>1)\\
&\text{(3)}\quad \sum_{p:\ g_p=g} x_{p,t}\le C_g &&\forall g\in\mathcal G,\ \forall t\in\mathcal T\\
&\text{(4)}\quad x_{p,t}=0 &&\forall i\in\mathcal Q,\ \forall p\in\mathcal P_i \text{ tel que } k_p>K,\ \forall t \quad(\text{garantie, section 5})
\end{aligned}
$$

- **(1)** chacun est placé, exactement une fois, à chaque bloc ;
- **(2)** un même groupe n'est jamais suivi deux fois par un étudiant (l'option $p$ ne peut être « consommée » qu'à un bloc) ;
- **(3)** à chaque bloc, un groupe ne dépasse pas sa capacité : un groupe de capacité $15$ accueille $15$ étudiants au bloc
  $1$ *et* $15$ au bloc $2$ ;
- **(4)** facultative : les étudiants de l'ensemble $\mathcal Q$ (prioritaires garantis) ne peuvent recevoir qu'un choix de
  rang $\le K$.

Comme chaque étudiant doit avoir $T$ groupes distincts, il lui faut au moins $T$ options : $T\le G$ (ou $T\le K$ pour un
étudiant garanti, d'où $K\ge T$ avec (4)).

La matrice des contraintes est très creuse (chaque variable $x_{p,t}$ n'apparaît que dans trois lignes) et stockée en
matrice creuse.

### 2.4 Objectif

L'objectif principal est le **coût pondéré total** :

$$
\min\ \ \sum_{p\in\mathcal P}\ \sum_{t\in\mathcal T}\ w_{i_p}\; c(k_p)\; x_{p,t}
$$

Chaque affectation « paie » le coût de son rang, multiplié par le poids de l'étudiant ; on cherche la somme la plus
petite. Le critère de la section 3 (moins d'affectations hors liste possible) passe **avant** celui-ci, par
résolutions successives (section 6).

## 3. Groupe hors des préférences (dernier recours)

Il peut arriver qu'un étudiant doive être placé dans un groupe qu'il n'a pas listé : par exemple si $N<G$ et que tous
les groupes qu'il a classés sont pleins. Plutôt que de s'arrêter sur « Infaisable », le modèle prévoit **toujours** ce
recours : on ajoute à chaque étudiant $i$ (non garanti) les options

$$
\mathcal P_i^{\text{hors}}=\{(i,\,N{+}1,\,g)\ :\ g\in\mathcal G,\ g \text{ non listé par } i\}
$$

de rang fictif $N+1$, c'est-à-dire « pire que tous les choix listés ». Les contraintes (1)–(3) sont inchangées.

Pour que ce recours reste exceptionnel, on commence par minimiser **le nombre** d'affectations hors liste :

$$
U^\star=\min \sum_{p\in\mathcal P^{\text{hors}}}\sum_{t\in\mathcal T} x_{p,t}
$$

puis on impose $\sum_{p\in\mathcal P^{\text{hors}}}\sum_t x_{p,t}\le U^\star$ pour minimiser le coût. Ainsi aucun
placement hors liste n'est fait « par confort » : il n'y en a que si c'est inévitable, et au minimum.

En pratique, on teste d'abord le modèle « classique » sans options hors liste : s'il a une solution, $U^\star=0$ et
c'est le résultat ; le modèle élargi n'est construit que sinon (section 6).

Un étudiant garanti (section 5) n'a jamais d'option hors liste. Les affectations hors liste comptent comme **rang $N+1$**
dans les statistiques. L'interface les signale par un bandeau d'avertissement qui **nomme les étudiants concernés**
et leur groupe ; quand il n'y en a pas, elle confirme que tous sont placés dans un de leurs choix.

Un étudiant qui n'a pas d'identifiant stable n'existe pas dans l'application : chaque étudiant est identifié par son
numéro d'étudiant (à défaut, Nom + Prénom) ; cet identifiant sert aussi au départage (section 6).

## 4. Fonctions de coût : quelle notion d'« équité » ?

| Fonction | $c(k)$ | $c(1),\dots,c(5)$ | Effet |
|---|---|---|---|
| **Rang** | $k$ | $1,2,3,4,5$ | Minimise le **rang moyen**. Accepte qu'un étudiant soit très mal servi si cela fait gagner un peu aux autres. |
| **Rang au carré** (défaut) | $k^2$ | $1,4,9,16,25$ | Pénalise **fortement** les mauvais choix : répartition plus **équitable** (peu d'étudiants très déçus). |
| **Exponentielle** | $2^{\,k-1}$ | $1,2,4,8,16$ | Pénalisation intermédiaire, très forte sur les derniers rangs ; évite presque à tout prix les choix lointains. |

Exemple : deux étudiants se partagent un premier choix et un troisième choix **ou** deux deuxièmes choix.

| | $c(k)=k$ | $c(k)=k^2$ |
|---|---|---|
| Solution « $1+3$ » | $1+3=4$ | $1+9=10$ |
| Solution « $2+2$ » | $2+2=4$ | $4+4=8$ ✔ |

Avec « Rang » les deux solutions sont à égalité ; avec « Rang au carré » on préfère « $2+2$ », donc personne n'est
sacrifié. Le choix de la fonction est une **décision de politique** (efficacité moyenne contre équité), pas une
question technique. Pour une affectation hors liste, $c(N+1)$ est utilisé (rang fictif $N+1$).

Sur les données réelles du projet ($E=251$, $G=12$, $T=1$, $N=8$), le modèle avec la fonction « Rang » retrouve
exactement l'optimum du classeur Excel d'origine (coût $348$).

## 5. Étudiants prioritaires : une garantie

Dans l'application, un étudiant prioritaire est un étudiant **garanti** (section 5.2) : il obtient un choix de rang
$\le K$, sans exception. Le solveur sait aussi pondérer un étudiant (section 5.1) ; ce mécanisme n'est pas exposé dans
l'interface, parce qu'un poids est une préférence floue dont l'effet est difficile à expliquer, alors qu'une garantie
se vérifie d'un coup d'œil. Il est conservé dans le code (`weights`) pour un usage futur.

### 5.1 Pondération (conservée dans le solveur, non exposée)

Un étudiant pondéré reçoit un poids $w_i>1$. Tous ses coûts sont
multipliés par $w_i$ : l'algorithme « paie » $w_i$ fois plus cher chaque degré de déception de cet étudiant, et fait
donc passer ses vœux en premier **en cas de conflit**.

Exemple ($3$ étudiants, $3$ groupes de $1$ place ; $S_1$ : $A,B,C$ ; $S_2$ : $A,C,B$ ; $S_3$ : $B,A,C$ ; $c(k)=k^2$) :

| | $S_1$ | $S_2$ | $S_3$ | Coût |
|---|---|---|---|---|
| Sans priorité | $A$ (rang $1$) | $C$ (rang $2$) | $B$ (rang $1$) | $1+4+1=6$ |
| $S_2$ de poids $3$ | $C$ (rang $3$) | $A$ (rang $1$) | $B$ (rang $1$) | $9+3\times1+1=13$ |

Dès que $S_2$ pèse $3$, lui donner $A$ (coût $3\times 1$) devient plus avantageux que le lui refuser ($3\times 4$) même
si $S_1$ doit alors descendre au rang $3$.

**Ce n'est pas une garantie** : un poids est mis en balance avec le coût des autres. Si dix prioritaires veulent la même
place de capacité $1$, ou si un autre étudiant perdrait beaucoup plus que $w_i$ fois le gain, le premier choix n'est pas
assuré.

### 5.2 Garantie (contrainte dure) — ce que fait l'application

La priorité est une **contrainte**, pas une pénalité. On choisit un rang garanti $K\in\{1,\dots,N\}$ ($1$ par
défaut : premier choix) et l'ensemble $\mathcal Q$ des prioritaires ; la contrainte (4) supprime pour eux toutes
les options de rang $>K$ :

$$
x_{p,t}=0\qquad \forall i\in\mathcal Q,\ \forall p\in\mathcal P_i\ \text{avec}\ k_p>K,\ \forall t .
$$

Chaque prioritaire reçoit alors, **à chaque bloc**, un choix de rang $\le K$ — le premier choix si $K=1$. Le solveur
optimise le reste de la répartition à l'intérieur de cette contrainte ; entre prioritaires, et entre prioritaires et
autres étudiants, c'est le coût global (puis le départage de la section 6) qui tranche.

Précautions :

- **La garantie peut être infaisable.** Si $|\{i\in\mathcal Q : \text{premier choix}=g\}|>C_g$, il n'y a pas de place pour
  tous. Le calcul ne « fait pas semblant » : il s'arrête sur *Infaisable* et nomme les groupes surdemandés. Remèdes :
  augmenter $K$, réduire $\mathcal Q$, ou augmenter des capacités.
- **Avec plusieurs blocs, il faut $K\ge T$** : un étudiant suit $T$ groupes différents, donc $T$ choix distincts de rang $\le K$.
  (Un « premier choix garanti à chaque bloc » n'a pas de sens.)
- **Elle a un prix pour les autres** : les étudiants non prioritaires absorbent les conflits. Le tableau des statistiques
  « Prioritaires vs autres » permet de le mesurer.
- Un étudiant garanti n'est jamais placé hors liste.

Variante non implémentée : une optimisation **lexicographique** (satisfaire d'abord au mieux les prioritaires, puis les
autres) donnerait une garantie « au mieux » plutôt que « absolue » ; elle s'obtient par deux résolutions successives
comme à la section 6.

## 6. Algorithme complet (pseudo-code)

La résolution est **lexicographique** : d'abord le moins possible d'affectations hors liste, ensuite le coût, enfin un
critère de **départage** qui rend l'affectation reproductible. Pour ne pas alourdir le cas habituel, les deux premiers
critères se traitent en deux phases : on résout d'abord le modèle **sans** options hors liste ; ce n'est que s'il est
infaisable qu'on construit le modèle élargi et ses deux étapes. Chaque résolution est un programme linéaire en nombres
entiers résolu **exactement**.

```text
ALGORITHME Répartition
ENTRÉES   étudiants E (avec un identifiant stable id_i), groupes G avec capacités C_g, nombre de blocs T,
          préférences (listes de N groupes), poids w_i (1 dans l'application),
          fonction de coût c,
          ensemble Q des étudiants garantis et rang garanti K (Q vide : pas de garantie),
          limite de temps
SORTIE    affectation[i][t] (groupe) et rang[i][t], ou un diagnostic d'infaisabilité

 1. POUR CHAQUE étudiant i
 2.     L_i <- choix valides de i, sans vide, inconnu ni doublon (rang d'origine conservé)
 3.     SI i est dans Q : listées(i) <- { (k, g) dans L_i : k <= K }
 4.     SINON           : listées(i) <- L_i
 5.                       hors(i)    <- { (N+1, g) : g non listé par i }
 6.
 7. SI somme(C_g) < |E| OU un étudiant a moins de T options (listées + hors)
 8.     RETOURNER « Infaisable » avec le motif
 9.
10. // Phase 1 : choix listés seulement (modèle le plus petit)
11. SI chaque étudiant a au moins T options listées
12.     Construire x[p,t] et les contraintes (1), (2), (3) sur les options listées
13.     x* <- optimum de  min  somme de w_i * c(k_p) * x[p,t]
14.     SI une solution existe : ALLER À 24          // personne hors liste
15.
16. // Phase 2 : seulement si la phase 1 est infaisable
17. Construire x[p,t] et les contraintes (1), (2), (3) sur les options listées ET hors liste
18. // Étape A : recours hors liste aussi rare que possible
19. U* <- optimum de  min  somme des x[p,t] sur les options hors liste
20. SI aucune solution : RETOURNER « Infaisable » (garantie : diagnostic par groupe)
21. // Étape B : coût pondéré, à nombre hors liste figé
22. x* <- optimum de  min  somme de w_i * c(k_p) * x[p,t]  sous  somme hors liste <= U*
23.
24. // Étape C (départage) : si le coût C* de x* est prouvé optimal
25. r[p,t] <- hachage(id_{i_p}, nom du groupe g_p, t), entier dans [1, 4096]
26. x* <- optimum de  min  somme de r[p,t] * x[p,t]
27.        sous  coût(x) <= C*  (et  somme hors liste <= U*  en phase 2)
28.     (si cette résolution n'aboutit pas dans le temps imparti, x* de l'étape précédente est conservé)
29.
30. POUR CHAQUE (p,t) avec x*[p,t] = 1
31.     affectation[i_p][t] <- g_p ;  rang[i_p][t] <- k_p
32. statut <- « Optimal » si les résolutions des étapes 1/A/B ont été prouvées optimales,
33.            sinon « Réalisable (limite de temps atteinte) »
34. RETOURNER (affectation, rang, statut, liste des affectations hors liste, état du départage)
```

Détails :

- Chaque étape appelle HiGHS avec `mip_rel_gap = 0` : elle ne s'arrête qu'une fois l'optimalité **prouvée** (ou à la limite
  de temps, partagée entre les étapes).
- **Départage (étape C).** Les poids $r_{p,t}$ sont calculés par une fonction de hachage (SHA-256) de l'identifiant de
  l'étudiant, du nom du groupe et du numéro de bloc : ils ne dépendent ni de l'ordre des lignes du fichier, ni de la
  machine. Parmi toutes les répartitions de coût optimal $C^\star$, celle qui minimise $\sum r_{p,t}\,x_{p,t}$ est
  pratiquement unique (deux optimales ne diffèrent que par des échanges d'options, dont les poids de départage
  coïncident avec une probabilité négligeable). Le coût reste optimal par construction : la contrainte
  $\text{coût}(x)\le C^\star+\min(0{,}5;\,10^{-6}\,C^\star)$ l'impose : les coûts étant entiers, aucune
  répartition plus chère ne satisfait cette borne (une marge purement relative dépasserait $1$ dès
  $C^\star\ge 10^6$, atteignable avec le coût exponentiel), et l'objectif rapporté est recalculé sur la
  répartition retournée. Cette résolution est la plus coûteuse des
  trois : la ligne « coût $\le C^\star$ » casse la structure de problème d'affectation, et HiGHS doit brancher ;
  en pratique $0{,}4$ s pour $251$ étudiants et $1$ bloc, $1$ à $5$ s pour $400$ étudiants et $4$ blocs.
- **Pourquoi deux phases.** Si la phase 1 a une solution, alors $U^\star=0$ et son optimum est exactement celui que
  donneraient les étapes A puis B : le résultat est identique, mais on évite de résoudre deux fois un modèle jusqu'à
  $G/N$ fois plus grand. La phase 2 n'est payée que dans le cas rare où elle est nécessaire.
- Si une résolution atteint la limite de temps sans aucune solution, le calcul s'arrête avec le statut « Aucune
  solution » et invite à augmenter la limite. Si l'étape A s'arrête sans preuve d'optimalité, la borne
  $U\le$ valeur trouvée reste valide mais moins serrée ; le statut final l'indique.

## 7. Comment le problème est résolu

Chaque étape est un **programme linéaire en nombres entiers** (MILP) car les variables $x_{p,t}$ sont binaires. Il est donné
au solveur **HiGHS** (appelé directement par son interface Python `highspy`) avec intégralité des variables $x$, bornes $[0,1]$, `presolve` activé et
une **limite de temps** (120 s par défaut, réglable de 5 à 3 600 s).

**Pourquoi c'est rapide.** Pour un seul bloc, le problème est un classique **problème d'affectation / de transport** :
sa matrice de contraintes est « totalement unimodulaire », donc la relaxation linéaire (variables libres entre $0$ et $1$)
a déjà une solution entière. Pour plusieurs blocs, le couplage de la contrainte (2) peut exiger un peu de recherche
(*branch and bound*). Mesures indicatives sur une machine de bureau, quand tout le monde peut être placé dans ses
choix : $251$ étudiants $\times$ $1$ bloc et $400$ étudiants $\times$ $4$ blocs en moins d'une seconde ; quelques
secondes quand les capacités sont très serrées (presque autant d'étudiants que de places). Le modèle élargi aux
options hors liste a jusqu'à $E\times G\times T$ variables et peut être nettement plus long.

### Contrôles avant résolution (échec rapide)

1. un étudiant a **moins de $T$ options distinctes** (moins de $T$ groupes ; avec garantie : moins de $T$ choix de rang
   $\le K$) ;
2. la **capacité totale** $\sum_g C_g$ est inférieure à $E$.

### Issues possibles

| Statut | Signification |
|---|---|
| **Optimal** | Toutes les étapes sont prouvées optimales : aucune affectation valide n'est meilleure selon l'ordre lexicographique des critères. |
| **Réalisable (limite de temps atteinte)** | Une solution valide existe et est donnée, mais l'optimalité n'est pas prouvée dans le temps imparti (l'écart et la borne sont fournis). Augmentez la limite de temps pour affiner. |
| **Infaisable** | Aucune affectation ne respecte toutes les contraintes. Sans garantie, c'est rare (le recours hors liste est toujours possible) : capacité totale insuffisante, ou plus de blocs que de groupes. Avec une garantie, elle peut être impossible à tenir (le message nomme les groupes surdemandés). |
| **Aucune solution** | Le solveur s'est arrêté sans solution (message du solveur affiché). |

## 8. Ce que le modèle garantit… et ne garantit pas

**Garanties**

- Respect strict des capacités, à chaque bloc.
- Chaque étudiant est placé ; **dans un groupe qu'il a classé**, sauf si c'est
  inévitable (nombre minimal, signalé en rang $N+1$).
- Aucun groupe répété pour un même étudiant sur plusieurs blocs.
- Optimalité du critère lexicographique (statut « Optimal »).
- **Prioritaires garantis** (si une garantie est définie et faisable) : rang $\le K$ à chaque bloc.
- **Indépendance de l'ordre** des lignes du fichier : ni la valeur optimale ni l'affectation ne changent.
- **Reproductibilité de l'affectation** (départage prouvé optimal, section 8.1) : relancer sur les mêmes données
  redonne la même affectation, étudiant par étudiant.

**Limites**

- Le modèle optimise le **coût global**, pas un critère individuel : avec « Rang », un étudiant peut être sacrifié.
  Utiliser « Rang au carré » ou « Exponentielle » pour s'en prémunir. Un critère « minimax » (minimiser d'abord le pire
  rang) n'est pas proposé : la formulation essayée était trop lente aux tailles usuelles (section 11).
- Une garantie peut être **infaisable** ; le calcul s'arrête alors (section 5.2).
- Pas de contraintes individuelles (« imposer / interdire un groupe »), de sous-groupes (A/B/C) ni de remarques libres :
  seuls les rangs, les capacités et les options ci-dessus entrent dans le modèle.
- Les blocs sont **interchangeables** : le modèle ne cherche pas à mettre un groupe donné à un bloc précis (pas de
  préférence de dates).
- Les capacités sont des **plafonds** ; il n'y a pas d'effectif **minimum** par groupe.
- L'affectation hors liste est choisie **sans tenir compte de l'intérêt de l'étudiant** (aucune préférence n'existe pour
  les groupes non listés) : seule la capacité et le coût des autres comptent. Un étudiant concerné peut en pratique être
  recontacté pour choisir parmi les groupes encore disponibles.

### 8.1 Reproductibilité de l'affectation

Plusieurs répartitions peuvent avoir exactement le même coût (par exemple, échanger les groupes de deux étudiants qui
les ont classés aux mêmes rangs). Sans règle supplémentaire, le solveur en retournerait une au gré de l'ordre des
variables (donc des lignes du fichier), de sa version et de la plateforme. L'étape de **départage** (section 6, étape C)
lève cette indétermination : à coût optimal figé, elle minimise un critère secondaire dont les coefficients sont fixés
par hachage de l'identifiant de l'étudiant, du groupe et du bloc. Le résultat ne dépend donc plus de l'ordre du fichier,
et l'archive de reproductibilité (`reproduce.py`) compare désormais **l'affectation elle-même**, en plus de la valeur de
l'objectif.

Ce qui reste hors de portée de cette garantie :

1. **Limite de temps.** Si une étape s'arrête à la limite de temps, la solution retournée dépend de la durée écoulée, donc
   de la machine. Le journal et l'archive indiquent l'état du départage (« Optimal », « Non prouvé », « Ignoré ») ;
   seul « Optimal » garantit l'affectation. Remède : augmenter la limite de temps.
2. **Version du solveur.** Deux versions de HiGHS peuvent, dans des cas d'égalité stricte du critère de départage
   (improbables mais possibles), retourner des optimales différentes. L'archive conserve les versions utilisées.
3. **Identifiants.** Le départage repose sur l'identifiant de l'étudiant : un fichier où les numéros d'étudiant
   changent (ou où l'identification passe du numéro au nom) donne une autre affectation de même coût.

`reproduce.py` distingue ces cas : code de sortie $0$ (même coût, même affectation), $3$ (même coût, affectation
différente), $1$ (coût différent), $2$ (pas de solution).

## 9. Mesures de satisfaction utilisées dans les résultats

- **Rang obtenu** $k$ : de $1$ à $N$ (et $N+1$ pour une affectation hors liste).
- **Rang moyen** : $\bar k=\dfrac{1}{|\mathcal A|}\sum_{a\in\mathcal A}k_a$ sur l'ensemble $\mathcal A$ des affectations (blocs inclus).
- **% 1er choix / Top 3 / Top 5** : part des affectations de rang $\le 1$ / $3$ / $5$.
- **Score de satisfaction** :

$$
s(k)=\operatorname{clip}_{[0,100]}\!\left(100\cdot\frac{N-k}{N-1}\right)
$$

  $100$ = premier choix, $0$ = dernier choix ou hors liste.
- **Popularité d'un groupe** : chaque vœu de rang $k$ rapporte $N+1-k$ points au groupe ; le total est normalisé en
  pourcentage du maximum théorique $E\times N$.
- **Demande par place** : $\dfrac{\text{nombre de 1ers choix du groupe}}{C_g}$ (au-delà de $1$, le groupe est « sursouscrit » en
  premier choix).

## 10. Mini-exemple complet

*$4$ étudiants, $1$ bloc, groupes $A$ ($C_A=1$), $B$ ($C_B=1$), $C$ ($C_C=2$), coût $c(k)=k$.*

| Étudiant | Choix 1 | Choix 2 | Choix 3 |
|---|---|---|---|
| $S_1$ | $A$ | $B$ | $C$ |
| $S_2$ | $A$ | $C$ | $B$ |
| $S_3$ | $A$ | $B$ | $C$ |
| $S_4$ | $B$ | $A$ | $C$ |

- Variables : $4\times 3\times 1=12$ variables binaires.
- Contraintes : $4$ (un groupe par étudiant) $+\ 3$ (capacités $A\le1$, $B\le1$, $C\le2$) $=7$.
- Trois étudiants veulent $A$, qui n'a qu'une place : il faut arbitrer.
- Une solution optimale (coût $7$) : $S_3\to A$ (rang $1$), $S_4\to B$ (rang $1$), $S_2\to C$ (rang $2$), $S_1\to C$
  (rang $3$) : $1+1+2+3=7$. Aucune affectation valide n'a un coût inférieur ; d'autres (par exemple $S_1\to A$,
  $S_3\to C$ de rang $3$) ont le même coût.
- Avec une **garantie** $K=1$ pour $S_4$, le groupe $B$ lui est réservé.

## 11. Pour aller plus loin

Extensions naturelles, toutes exprimables dans le même cadre (ajout de contraintes ou de termes de coût) :

- imposer / interdire un groupe pour un étudiant (fixer ou annuler des variables $x_{p,t}$) ;
- effectifs minimaux par groupe : $\sum_{p:\,g_p=g}x_{p,t}\ge m_g$ ;
- préférences de dates ou sous-groupes (variables supplémentaires par sous-groupe) ;
- garantie « au mieux » des prioritaires par optimisation lexicographique (section 5.2) ;
- critère **minimax** (minimiser d'abord le pire rang, puis le coût) : à reformuler, par exemple en testant chaque pire
  rang candidat comme un problème de faisabilité, la formulation directe étant trop lente ;
- pénalité spécifique, ou préférences ordonnées, pour les groupes hors liste ;
- un mode de **vérification sans solveur** dans `reproduce.py` : contrôler que `affectations.csv` respecte les
  contraintes et recalculer son coût, ce qui prouve la validité du résultat d'origine quelle que soit la machine ;
- réexposer la **pondération** (section 5.1) si une préférence « forte mais non garantie » s'avère utile.
