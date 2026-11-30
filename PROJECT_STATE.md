# GalaxySpread — état du projet

Date : 30 novembre 2026. Version actuelle : **0.2.0**, moteur `mean-field-renewal-0.2`.

## Comparaison quantitative à la littérature

Une première campagne de **54 calculs CUDA**, sans changement du moteur de production, est documentée dans [docs/LITERATURE_BENCHMARKS.md](docs/LITERATURE_BENCHMARKS.md). Le solveur retrouve la loi d'équilibre homogène publiée au taux effectif apparié ; erreur maximale 0,0056 point de pourcentage sur les variantes de réglages sélectionnées. Avec la règle native, le cas f=0,03 et durée de vie 1 Ma donne 98,22 %, contre 65,47 % pour la formule homogène du papier. Cela identifie une différence de fermeture, pas une réfutation des simulations publiées.

Le moteur est donc quantitatif pour ces équilibres et les fronts localement résolus. Il ne reproduit pas encore les simulations d'étoiles mobiles, leurs amas persistants ou les probabilités de visite terrestre. Les états et règles manquants ne se récupèrent pas en neutralisant des paramètres. Les comparaisons homogènes ne valident pas les cartes galactiques sous-résolues.

Les nouveaux outils, rapports JSON/CSV et figure sont versionnés ; les **44 tests passent**. `scripts/benchmark_literature.py` distingue explicitement les taux natifs et les taux imposés depuis l'article ; `scripts/plot_literature.py` trace ces données avec Matplotlib.

## Résultat de la refonte

Le biais de seuil homogène et les comportements artificiels identifiés dans l'audit sont corrigés. Un solveur de référence physiquement défini est disponible, testé en temps et en espace, avec un laboratoire local résolu et un replay de démonstration.

**Le problème des fronts sur une grille galactique grossière n'est pas encore résolu.** Le rapport conserve explicitement les essais qui échouent à 50–100 pc. Il faut un traitement sous-maille de l'interface ou un raffinement adaptatif validé ; ajouter seulement ×8 voxels ne suffit pas pour les portées actuelles. Aucun paramètre physique n'a été gonflé pour masquer ce constat. La calibration des valeurs attend cette étape.

## Changements livrés

- Une équation de renouvellement en densités moyennes : une seule émission de descendants, noyau spatial physique normalisé, délai explicite voyage/installation. Le seuil croissance/extinction homogène ne dépend plus du voxel.
- Flux positifs conservant le budget de départs, reconstruction exponentielle par volumes finis, quadrature sphérique 26 directions. Schéma de moments conservé pour comparaison, sans prétendre qu'il résout un front grossier.
- Intégration temporelle contrôlée par les taux physiques ; historique des départs ; solution locale exponentielle et couplage de ressources au milieu du pas.
- Ressources de moyenne conservée quand on change le contraste ; retrait des régions interdites implicites, du seuil de stock à 5 % et de la mortalité automatique de pénurie.
- Limite stellaire statique corrigée pour les systèmes connectés ; percolation toujours hors de cette fermeture moyenne.
- Implantation initiale intégrée dans une boîte physique identique à chaque résolution ; capacité attendue non arrondie par voxel.
- Fenêtres locales en coordonnées galactiques ; bouton dédié à la maille 0,5 pc autour du Soleil, avec 2,1 millions de cellules.
- Métadonnées de résolution, sous-pas et limites ; alerte persistante ; refus optionnel des batchs sous-résolus et refus par défaut dans le script d'ensembles.
- Observables adaptées aux densités moyennes : distance au front défini par densité physique, pas annonce d'une position stellaire individuelle.
- Checkpoints incluant l'historique des missions ; replays historiques lisibles sans réétiquetage.

Les fluctuations démographiques individuelles ne font plus partie du moteur de référence. C'est une limite explicite pour Fermi : on ne transforme pas ses densités en probabilités d'extinction ou de visite. Leur réintroduction devra employer une échelle physique et être confrontée à des systèmes discrets.

## Vérification

**44 tests passent** au contrôle final : 39 sur le socle numérique et l'interface, 5 sur les comparaisons publiées. Ils couvrent les budgets, moments angulaires, profils exponentiels, bornes, causalité des premières arrivées, frontières, cartes de ressources, conditions initiales, fenêtres physiques, Terre, checkpoints/replays, convergence de vitesse, correspondance des paramètres et équilibres de littérature. Le paquet wheel 0.2 est construit localement.

Les mesures reproductibles dans [research/numerics-0.2.json](research/numerics-0.2.json) montrent :

- erreur temporelle 0,00564 % sur le cas homogène à la précision standard, contre une référence CPU vérifiée par raffinement ;
- occupation finale identique aux trois mailles 50, 100 et 200 pc dans le cas homogène décroissant ;
- erreur spatiale L1 en 3D : 3,44 % puis 0,976 % quand h est divisé par deux à noyau physique fixé, avec ×8 cellules à chaque fois ;
- front plan à sauts de 3,066 pc : environ 204,74 pc/Ma à h=0,78125 et 0,390625 pc, puis 204,75 à 0,1953125 pc ;
- prédiction analytique indépendante du maillage : 205,33 pc/Ma pour la quadrature à 26 directions, et 203,92 pc/Ma pour une coquille angulaire continue ; l'écart du front fin à la première est inférieur à 0,3 % sur cet intervalle ;
- **échec** de ce même front sur les mailles 50–100 pc : le petit domaine se remplit trop vite. Le résultat n'est pas déclaré convergé ;
- benchmark de début d'expansion : environ 0,9 s par sortie de 0,01 Ma, 19 sous-pas et 16,8 millions de cellules sur RTX 4060 Laptop. Le coût dépend de l'état occupé.

La démo locale 0.2 est dans `outputs/local-resolved.replay.npz` : 20 sorties, 0,1 Ma, 2,1 millions de cellules de 0,5 pc. L'application a chargé le replay et ses nouveaux indicateurs, vérifiés par son arbre d'accessibilité. **La vérification visuelle finale n'a pas été possible, la session Windows étant verrouillée** ; aucune manipulation de l'écran verrouillé n'a été tentée. Les tests OpenGL automatisés passent indépendamment.

## Prochaine priorité technique

Établir un traitement de front compatible avec la limite d'interface fine, puis le confronter aux références résolues en milieu homogène et hétérogène, sous extinction et ressources variables. Pistes sourcées : décomposition micro/macro et Hopf–Cole/Hamilton–Jacobi (Hivert 2018), fronts de réaction-dispersion à vitesse finie (Méndez et al. 2004). Leurs théorèmes ne valident pas automatiquement notre équation différente. La saturation moyenne dans un voxel cache une variance sous-maille significative ; voir la dérivation dans [docs/NUMERICS.md](docs/NUMERICS.md).

Ensuite : paramètres conjoints vitesse/départs/énergie, distributions de distances et d'âges, stochasticité à échelle physique, rotation/advection stellaire, habitat/industrie, observateurs et survie des traces. Les cartes de ressources restent des hypothèses, pas des données observées.

## Historique conservé

`e1721c5` : premier simulateur ; `170f739` : navigation, palette, plein écran et métriques Terre ; `185d27d` : audit scientifique de la 0.1. Les anciennes démos à 300 Ma et leurs pourcentages sont des résultats historiques de ce prototype, **pas des validations du moteur actuel**.

Les profils de masse de McMillan, l'application native Qt/OpenGL, le moteur CUDA indépendant du rendu et les outils de replay sont conservés. Les PDF et volumes restent exclus de Git ; les références, hashes, rapports légers et équations sont versionnés.
