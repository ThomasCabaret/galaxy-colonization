# Critique du modèle et priorités de calibration

**Archive du modèle 0.1.** La refonte 0.2 et ses résultats de convergence, ainsi que les fronts grossiers encore non validés, sont décrits dans [NUMERICS.md](NUMERICS.md) et [MODEL.md](MODEL.md). Pour reproduire cet ancien audit, utiliser le commit `185d27d` ; le script refuse de le mesurer silencieusement avec les nouvelles équations.

Revue ciblée du **30 novembre 2026**, sur le moteur au commit **`170f739`**. Les lois et les valeurs du simulateur n'ont pas été modifiées pendant cet audit. Les diagnostics sont reproductibles avec [scripts/audit_model.py](../scripts/audit_model.py) ; leurs valeurs, conditions et hashes figurent dans [audit-results.json](../research/audit-results.json). Les références et les exemplaires téléchargés sont décrits dans [research/README.md](../research/README.md).

## Conclusion

Le prototype est un laboratoire qualitatif utilisable, mais il n'est pas encore calibré pour tirer une conclusion quantitative sur le paradoxe de Fermi. La priorité n'est pas d'augmenter le nombre de voxels ni de multiplier les effets astrophysiques. Il faut d'abord séparer les vides produits par des hypothèses imposées des vides qui émergent d'une dynamique correctement discrétisée.

Deux résultats changent particulièrement l'interprétation de la démonstration :

- **24,61 % de sa capacité est structurellement incolonisable**, car la carte impose `Q=0` et interdit aussi les arrivées dans ces voxels. La fraction jamais visitée observée à 300 Ma est de 27,05 %. **90,99 % de cette fraction jamais visitée se trouve donc dans des régions exclues par construction.** Ce rapport concerne les systèmes jamais visités, pas les 77,65 % actuellement inoccupés.
- Un cas synthétique de croissance locale donne **15,62 % d'occupation avec un pas de 50 000 ans**, contre **84,63 % pour la limite continue de la même loi**. Ce n'est pas une nouvelle prédiction galactique : c'est une vérification numérique qui montre que le contrôle actuel du pas de temps est insuffisant.

Les 17 tests existants protègent des invariants, des sauvegardes et l'interface. Ils n'étaient pas des tests de convergence ou de validation physique. Leur réussite ne contredit donc pas les défauts ci-dessous.

## P0 — Problèmes à résoudre avant de comparer des scénarios physiques

### 1. Le taux de reproduction dépend de la taille des voxels

Dans `kernels.evolve`, une colonie produit des descendants locaux au taux `ln(2)/T`. Des colonies voisines lui apportent en plus un flux réparti sur six faces. Dans une région homogène de patches matures, avec ressources illimitées et petite occupation, cela donne :

`beta(h) = ln(2)/T + 1/T_cross = ln(2)/T + ell/(h*T)`.

La limite moyenne de croissance est `beta(h) > delta`, où `delta` est le taux de disparition. La dépendance en `1/h` subsiste dans un milieu parfaitement uniforme ; elle ne représente pas une structure réelle de la galaxie.

Le diagnostic analytique prend `T=0,1 Ma`, `ell=5 pc` et `delta=7,5/Ma` :

| Voxel | Reproduction / disparition | Signe de croissance dans cette limite moyenne |
|---|---:|---|
| 50 pc | 1,058 | Positif |
| 100 pc | 0,991 | Négatif |
| 200 pc | 0,958 | Négatif |

Il s'agit d'une linéarisation homogène sur réseau infini, pas d'une démonstration du seuil exact du processus stochastique fini. Elle suffit néanmoins à montrer qu'on ne peut pas encore interpréter une variation de résolution comme une simple amélioration de précision.

**Priorité proposée :** définir un budget d'émissions par système et par temps physique, puis répartir ses destinations entre le voxel courant et les voxels voisins. Le même départ ne doit pas alimenter indépendamment une loi locale complète et une loi inter-voxel supplémentaire. La répartition spatiale et le coefficient `ln(2)` doivent être calibrés sur un petit modèle de systèmes explicites.

La grille à six voisins ajoute une anisotropie : pour une même distance euclidienne, un chemin diagonal utilise jusqu'à `sqrt(3)` fois la longueur d'un chemin axial. Ce facteur est géométrique ; ce n'est pas une mesure de la vitesse du front simulé. Une validation directionnelle est nécessaire avant de choisir un voisinage plus isotrope.

### 2. Le pas de temps contrôle la vitesse de croissance locale

La probabilité de naissance utilise la population au début du pas. Les descendants ne contribuent qu'au pas suivant. La correction d'exposition parentale déjà présente évite de faire voyager un parent pendant toute une période où il est mort ; elle ne résout pas le gel de la croissance au cours du pas.

Le cas CUDA isole cette réaction : 512 patches indépendants, chacun de capacité 100 000, occupation initiale 1 %, cycle `T=0,011 Ma`, aucune mort, aucun transport, aucune pénurie. La limite continue est la loi logistique avec `beta=ln(2)/T`. Après 0,1 Ma :

| Pas | Occupation moyenne, trois graines | Écart relatif à la limite continue |
|---|---:|---:|
| 50 000 ans | 15,62 % | −81,54 % |
| 12 500 ans | 55,96 % | −33,88 % |
| 3 125 ans | 78,33 % | −7,45 % |
| 781 ans | 83,18 % | −1,72 % |
| 391 ans | 83,92 % | −0,84 % |
| Limite continue | 84,63 % | — |

La dispersion entre graines est ici très inférieure au biais numérique. Les nombres portent uniquement sur ce cas de référence ; ils ne quantifient pas l'erreur de toute la démo. Le pas de la démo, 50 000 ans, est cependant supérieur à certains cycles locaux de son propre modèle. La validation actuelle ne borne que le déplacement à la vitesse de croisière, pas les réactions rapides.

**Priorité proposée :** critère de pas portant sur les taux de reproduction, disparition, maturation et épuisement ; intégration des réactions ou sous-pas vérifiés contre des solutions de référence. Pour préserver la fluidité, réserver les mises à jour fines aux régions actives et traiter analytiquement ce qui peut l'être. Le choix de méthode doit suivre une mesure d'erreur, pas seulement un objectif de cadence d'affichage.

### 3. La limite des étoiles immobiles est incorrecte

Le code remplace le temps de rencontre par `1e15 Ma` lorsque la dispersion stellaire vaut zéro, puis l'ajoute au cycle avec le poids `P0=exp(−mu)`. Une petite fraction de systèmes isolés bloque ainsi pratiquement tous les systèmes du patch, y compris ceux qui ont déjà des cibles accessibles.

Contre-exemple analytique : pour dix cibles attendues à portée, la probabilité d'en avoir au moins une est **99,995 %**. Le cycle obtenu par cette moyenne vaut pourtant environ **45 milliards de Ma**.

Le diagnostic direct de l'initialisation, près du Soleil et à densité identique, confirme le problème : avec 8,53 cibles attendues, le cycle passe d'environ **12 477 ans** à **197 milliards de Ma** quand seule la dispersion passe de 30 à 0 km/s.

Une galaxie statique peut comporter des composantes connectées et des systèmes isolés ; elle ne doit pas devenir uniformément incapable d'essaimer. La [percolation étudiée par Landis](https://ntrs.nasa.gov/citations/19940022867) aide à poser cette distinction, sans fournir un seuil universel pour notre grille.

**Priorité proposée :** distinguer la population qui dispose déjà de destinations et celle qui attend une rencontre. Une moyenne de temps d'attente n'est pas interchangeable avec une moyenne de taux d'émission. Valider les limites statique, très dense et très peu dense sur des graphes stellaires discrets avant de remplacer cette fermeture.

### 4. Les ressources imposent déjà une grande partie du résultat

Trois choix indépendants sont actuellement mélangés :

1. La moyenne des ressources accessibles.
2. Leur hétérogénéité et leur longueur de corrélation.
3. L'existence de régions définitivement interdites.

À graine et densité fixées, l'initialisation CUDA donne :

| « Contraste » | Accessibilité moyenne pondérée par la capacité | Capacité avec `Q=0` |
|---|---:|---:|
| 0 | 1,000 | 0 % |
| 0,35 | 0,636 | 0 % |
| 0,70 | 0,323 | 24,61 % |
| 1 | 0,197 | 52,47 % |

Ce paramètre ne varie donc pas uniquement le contraste. Il réduit fortement la moyenne et crée des exclusions absolues. Dans la démo, la limite de capacité visitable est déjà **75,39 %**, indépendamment de la vitesse des vaisseaux, tant que l'origine n'est pas dans une région interdite et que la loi d'arrivée reste inchangée.

Autre sensibilité : le seuil de stock de **5 %**, le délai supplémentaire de disparition de **50 000 ans**, et les échelles spatiales de ressources de **1 500, 650 et 320 pc** sont codés en dur. Aucune référence consultée ne calibre ces valeurs pour une civilisation galactique.

Le point fixe du modèle moyen homogène, avec l'accessibilité et le cycle du voxel d'origine de la démo, illustre le poids du seuil :

| Seuil de stock qui coupe la production | Occupation au point fixe moyen |
|---|---:|
| 1 % | 83,71 % |
| 5 % | 35,67 % |
| 10 % | 17,58 % |
| 20 % | 7,93 % |

Ce calcul suppose des patches matures identiques, remplace les tirages par leurs moyennes et utilise l'équilibre du stock ; il ne simule pas une galaxie hétérogène et ne démontre pas la stabilité de tous les points fixes. Dans le voxel d'origine enregistré, l'occupation vaut 35,72 %. Le simple bilan stationnaire des stocks, alimenté par le stock enregistré, donne 35,66 % : la régulation par la loi choisie est déterminante.

**Priorités proposées :**

- Séparer moyenne, dispersion, fraction d'exclusions, corrélation spatiale et graine des ressources.
- Exposer les seuils et les délais de pénurie dans la configuration, avec provenance « hypothèse », puis tester leur sensibilité.
- Trancher la signification de `Q=0`. Si une région est inhabitable, pourquoi sa capacité appartient-elle au dénominateur des systèmes dits exploitables ? Si elle manque seulement d'industrie locale, pourquoi interdire aussi l'arrivée d'une expédition équipée ?
- Conserver un témoin sans épuisement et un témoin à même accessibilité moyenne pour isoler l'effet de l'hétérogénéité.

L'[hypothèse de durabilité de Haqq-Misra & Baum](https://arxiv.org/abs/0906.0568) motive une question à tester, pas nos durées en Ma. Le [contrepoint de Wright et al.](https://arxiv.org/html/1408.1133), section III.2.2, rappelle qu'une colonie durable à croissance locale limitée peut continuer à lancer occasionnellement des expéditions. Un coût de départ ou une pénurie doivent donc être distingués d'une nécessité de croissance démographique continue.

## P1 — Aspects physiques et observables qui peuvent changer la conclusion

### Mouvements stellaires et déplacement des ressources

La dispersion ne joue que dans le temps de rencontre. Les systèmes colonisés, leurs destinations et leurs stocks ne se déplacent pas dans l'état simulé. Les exclusions spatiales restent fixes pendant 300 Ma.

Le potentiel de [McMillan](https://arxiv.org/abs/1608.00971) donne une vitesse circulaire solaire proche de 233 km/s. Avec le rayon adopté de 8,2 kpc, un tour dure environ 216 Ma : la démo couvre plus d'un tour. Une vitesse relative de 30 km/s correspond déjà à traverser 100 pc en environ 3,3 Ma ; cette comparaison locale ne remplace pas des orbites liées. Les mouvements peuvent donc modifier les voisinages qui entretiennent ou isolent les colonies.

Les [modèles de Carroll-Nellenback et al.](https://arxiv.org/abs/1902.04450) montrent que les mouvements stellaires peuvent contribuer fortement à l'expansion et à la recolonisation. Leur résultat d'occupation partielle repose aussi sur des durées finies et des rencontres, pas sur notre champ de ressources.

**Proposition :** commencer par une rotation différentielle et un modèle cohérent de rencontres relatives. Préciser si les ressources sont attachées aux systèmes ou à un milieu spatial ; transporter les quantités correspondantes ensemble. Une diffusion ajoutée à la seule occupation ne suffit pas à définir ce bilan.

### Maturation, industrie, habitation et durée de vie

Une colonie entre immédiatement dans `A` et peut contribuer à la croissance interne du voxel au pas suivant. L'installation n'est pas une vraie période de jeunesse : elle ralentit un taux moyen et l'émission entre patches. De même, la disparition de `A` confond perte d'industrie, arrêt des départs et extinction de toute habitation.

**Proposition :** au minimum, séparer installation, habitation productive, habitation sans essaimage et extinction ; utiliser des cohortes d'âge ou des délais explicites pour les premiers départs. Explorer ensuite des durées de vie exponentielles, resserrées ou hétérogènes. Une petite fraction de relais très durables peut compter davantage que la seule durée moyenne.

Il faut également calibrer la relation entre cadence de départ, temps de maturation et croissance : un coefficient de doublement `ln(2)/T` et un taux de départ `1/T` ne décrivent pas automatiquement le même processus de renouvellement.

### Ce qui manque pour relier les courbes à Fermi

L'expérience actuelle est conditionnée par une origine unique, choisie à 8,2 kpc et 180°, et par un temps zéro arbitraire. La démo démarre avec 64 systèmes déjà implantés, contrairement au système fondateur unique par défaut. Elle ne mesure ni la fréquence d'apparition des civilisations, ni la probabilité qu'un système comme le Soleil reste sans visite pendant un intervalle donné.

Le suivi `B` est une estimation de visites distinctes, pas un historique des passages d'un système résolu. Une occupation faible aujourd'hui peut coexister avec de nombreuses visites anciennes ; l'arrêt de l'essaimage n'efface pas forcément les traces ou les habitats.

**Proposition :** définir d'abord l'observable : absence de visites depuis un horizon choisi, absence d'habitation actuelle, ou absence de technosignatures détectables. Ajouter des observateurs virtuels de type solaire, des origines et dates multiples, et un historique local. Introduire la durée des traces, la visibilité et les temps de propagation des signaux pour la troisième question. Ce choix doit être séparé de la portée matérielle des vaisseaux.

Les travaux récents de [Tsumura](https://arxiv.org/abs/2610.20475) étudient des réseaux de **communication**. Ils renforcent l'intérêt de distinguer abondance, contact et connectivité ; leurs seuils à liens lumineux ne calibrent pas nos voyages matériels. Le problème des hypothèses très incertaines est également discuté par [Sandberg, Drexler & Ord](https://arxiv.org/abs/1806.02404). Une grille de paramètres explorée n'est pas, à elle seule, une distribution de probabilité sur les civilisations réelles.

## Réglages : ce qui est défendable et ce qui ne l'est pas encore

| Élément | Évaluation | Action proposée |
|---|---|---|
| Profils de masse de McMillan | Bonne base compacte pour cette granularité | Les conserver ; documenter les populations et la conversion masse/systèmes |
| Masse moyenne 0,8 M☉/système | Ordre de grandeur local cohérent, pas une constante universelle | Calibrer par population sur un recensement local versionné |
| Vitesse 0,01 c, portée 10 a.l. | Un cas de référence publié, pas une technologie démontrée | Conserver comme benchmark, explorer des régimes plus lents et d'autres portées |
| Installation 10 000 ans / départ 1 000 ans | Hypothèses ; combinaison en un cycle non calibrée | Séparer premier départ et cadence ultérieure |
| Durée productive 10 Ma ; presets 5 000–80 000 ans | Pas de calibration empirique de civilisations | Explorer les rapports durée de vie/temps d'essaimage et plusieurs distributions |
| Fraction exploitable 0,1 | Hypothèse globale difficile à interpréter | Décomposer sélection stellaire, destinations adaptées et capacité d'essaimage |
| Dispersion 30 km/s | Échelle utilisée dans des benchmarks | Définir vitesse relative moyenne ou dispersion 1D ; ne pas les confondre |
| Épuisement 2–30 Ma / récupération 100 Ma | Illustratif, sans bilan matériel ou énergétique identifié | Paramètres de scénario, avec témoins et sensibilité avant inférence |
| Seuil de stock 5 % et pénurie en 50 000 ans | Non sourcés, effet important | Configurables ; tester avant de choisir une nouvelle valeur |
| 300 Ma, origine unique, graine 42 | Expérience conditionnelle | Campagnes de graines séparant géographie, origine et aléas démographiques |

Le contrôle d'ordre de grandeur donne **0,0787 systèmes/pc³** pour les disques axisymétriques au plan solaire avec notre conversion de masse. Les 339 systèmes du [recensement de Reylé et al. 2021](https://arxiv.org/abs/2104.14972) dans 10 pc donnent environ **0,0809 systèmes/pc³**. Cette proximité est encourageante pour la normalisation, mais inclut des définitions de population à harmoniser, notamment les systèmes substellaires. Consulter la [mise à jour 2023](https://arxiv.org/abs/2302.02810) avant de figer les données. La densité astronomique n'est pas le défaut prioritaire mis en évidence ici.

Les figures 6–7 de Carroll-Nellenback et al. emploient des délais de relancement de 100 et 1 000 ans ; leur exemple de proximité utilise 0,01 c et 10 a.l. Ce sont des conditions d'étude. Copier ces valeurs ne valide pas notre fermeture sur patches.

### Grilles exploratoires proposées après correction du socle

Ces plages sont des choix d'expérience proposés, pas des intervalles de confiance issus de mesures :

- Vitesse : `10^-4, 10^-3, 10^-2, 10^-1 c`, avec une catégorie de charge et de propulsion explicitée.
- Portée : `0,3, 1, 3, 10, 30, 100 a.l.`, en contrôlant la densité de destinations et les mouvements. Les scénarios de [Haqq-Misra & Fauchez](https://arxiv.org/abs/2210.10656) montrent l'intérêt d'inclure les rencontres rapprochées et la sélection K/M ; leurs tableaux ne mesurent pas notre fraction exploitable.
- Délais d'installation et cadences : points logarithmiques entre `10^2` et `10^5 ans` comme expériences séparées, à ajuster au type de véhicule et à la règle de reproduction retenue.
- Fraction de destinations : `0,001, 0,01, 0,1, 0,5, 1`, puis scénarios de classes stellaires. « Planète semblable à la Terre » et « système exploitable par des sondes » sont des critères différents.
- Durées productives : de `10^3` à `10^9 ans`, plus un témoin sans disparition ; ce sont des hypothèses à balayer, pas une durée de vie connue.
- Ressources : témoin sans pénurie, puis comparaisons à moyenne fixe ; seuil et récupération variés séparément. Le modèle population/environnement/technologie de [Roudenko & Pierre-Boyer](https://arxiv.org/abs/2411.00061) est une alternative théorique, pas une source de durées physiques pour nos stocks.

Pour les rencontres, une dispersion isotrope 1D `sigma` et la vitesse relative moyenne ne sont pas identiques : dans le cas gaussien indépendant, la seconde vaut `4 sigma / sqrt(pi)`. Le paramètre actuel doit recevoir une définition unique avant recalibration.

Un bilan énergétique minimal est également nécessaire pour lier vitesse, charge et cadence. À 0,01 c, l'énergie cinétique d'une charge est déjà proche de `4,5e12 J/kg`, à laquelle s'ajoutent les contraintes de propulsion et la gestion de l'énergie à l'arrivée. Cela ne fixe pas une vitesse préférée ; cela interdit de qualifier toutes les combinaisons vitesse/charge/fréquence de plausibles sans bilan.

## Ordre de travail recommandé

1. **Socle numérique.** Corriger la limite statique et le budget d'émissions ; construire un petit modèle discret de référence avec trajets et âges explicites ; mesurer la convergence en temps, en espace et selon la direction. Critère proposé : erreurs de fractions et de temps d'arrivée maîtrisées à 5 % dans des cas de référence choisis, et caractérisation séparée des régimes proches d'un seuil.
2. **Ressources et états.** Séparer accès, moyenne, dispersion, exclusions et industrie/habitation. Vérifier combien de vide est imposé et combien apparaît dynamiquement. Préserver des témoins sans pénurie et à même moyenne.
3. **Mouvements et persistance.** Introduire une dynamique stellaire cohérente et plusieurs distributions de durée productive ; comparer l'existence et la durée des poches isolées.
4. **Expériences Fermi.** Définir des observateurs, des horizons de traces et des scénarios d'apparition ; estimer des fréquences avec des incertitudes, conditionnellement aux hypothèses retenues.
5. **Raffinements secondaires.** Métallicité, gaz, risques astrophysiques corrélés ou détails des bras spiraux seulement si une analyse de sensibilité montre qu'ils changent les observables choisis. Les risques biologiques ne s'appliquent pas automatiquement à des sondes autonomes.

Les premières campagnes devraient distinguer les graines de galaxie/ressources de celles de démographie : le paramètre `seed` actuel modifie les deux en même temps. Quelques dizaines de réalisations peuvent servir au dépistage initial ; elles ne suffisent pas à certifier une probabilité faible. L'effort statistique doit suivre la largeur des intervalles d'incertitude recherchés.
