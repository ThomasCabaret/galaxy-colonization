# Référence individuelle 0.3 : résultats et périmètre quantitatif

La 0.3 apporte un moteur individuel utilisable et configurable pour plusieurs familles pertinentes. **Elle ne termine pas la calibration d'un moteur galactique général.** Les tests ci-dessous vérifient des règles et des protocoles locaux. L'objectif demandé reste une galaxie en densité, animée par un modèle macroscopique confronté à ces références.

## Campagne exécutée

[Rapport JSON](../research/stellar-benchmarks-0.3.json), [table CSV](../research/stellar-benchmarks-0.3.csv), [figure](../research/figures/stellar-benchmarks-0.3.png), [diagnostic spatial](../research/stellar-spatial-0.3.json). Les sources physiques sont identifiées par SHA-256 dans le rapport. Les volumes, checkpoints et replays restent locaux dans `outputs/`.

**38 simulations individuelles effectives** avec `StellarEngine` :

- 27 cas statiques : 1 000 systèmes, trois densités normalisées η, trois probabilités d'essaimage et trois graines ;
- deux cas de mécanismes : préférence K et budget de ressources explicite ;
- sept cas mobiles : trois graines à N=1 000, détection à 250/125/62,5 ans pour une graine, puis N=10 000 à 250/125 ans ;
- deux variantes physiques à N=1 000 : durée de vie fixe et convention de vitesse par composante.

Le script `scripts/benchmark_stellar.py --quick` produit un petit contrôle de développement dans `outputs/`, sans remplacer le rapport de référence. Le script normal reproduit la campagne complète. `scripts/plot_stellar.py` trace le rapport et exploite le checkpoint local pour le diagnostic spatial.

## Vérification statique indépendante

Les mêmes positions définissent un graphe géométrique périodique via `cKDTree.query_pairs`. Un parcours indépendant calcule les systèmes accessibles depuis le fondateur, en autorisant uniquement les sites colonisateurs à poursuivre l'expansion. Ce parcours ne fait appel ni au choix de cibles ni à l'ordonnanceur du moteur.

**Les 27 simulations retrouvent exactement cet ensemble de sites**, y compris les colonies sédentaires. Le rapport donne aussi les tailles de composantes et la statistique d'accessibilité moyenne `sum(s*(s-1))/N`, comparable au protocole statique de Carroll-Nellenback et al. Il ne contient pas de données numérisées de leur figure et ne prétend pas retrouver les seuils d'un réseau cubique de Landis.

L'exemple K laisse habités 120 systèmes après 0,5 Ma, dont un fondateur G et 119 cibles K ; aucun établissement ultérieur n'est créé dans une catégorie interdite. La fraction parmi les K admissibles vaut 95,2 %. Le cas de ressources donne 18 systèmes visités/habités sur 1 000 ; un stock initial unitaire et un coût de 0,6 limitent chaque site à un seul départ sans récupération. Ce sont des contrôles de mécanismes configurés, pas des valeurs astronomiques calibrées.

## Point mobile sélectionné de 2019

Référence : [Carroll-Nellenback et al., version arXiv 1902.04450v2, sections III et VI, figure 10](https://arxiv.org/html/1902.04450v2).

Le point emploie η=0,1, ρ=0,08 système/pc³, portée 10 a.l., vitesse 0,01c, durée moyenne 0,125 Ma, vitesse stellaire moyenne 30 km/s et `Tp=0,01 min(Ts,Tc)=1 250 ans`. Le volume contient N systèmes viables ; f≈0,043369822. La boîte à N=10 000 mesure environ 142,3 pc de côté. Le profil initialise 1 % des systèmes, aléatoirement, et reprend la durée de 20 Tc ainsi que la moyenne sur le dernier Tc.

Tc≈0,31809 Ma et Tl≈0,20966 Ma ; la formule homogène prédit donc zéro. Notre moteur applique les interceptions balistiques, le choix du temps d'interception minimal et la réservation des cibles. La durée d'épisode est ici **exponentielle**, hypothèse explicite faute de distribution précisée dans le texte utilisé. Les fondateurs commencent tous un épisode neuf et leur première horloge de départ complète. Les graines originales et les données numériques des figures ne sont pas appariées.

| Systèmes | Graine | Détection (ans) | Occupation moyenne sur le dernier Tc |
|---:|---:|---:|---:|
| 1 000 | 42 | 250 | 8,3745 % |
| 1 000 | 42 | 125 | 7,6091 % |
| 1 000 | 42 | 62,5 | 9,9731 % |
| 1 000 | 11 | 250 | 5,0958 % |
| 1 000 | 73 | 250 | 4,5443 % |
| 10 000 | 42 | 250 | 8,7635 % |
| 10 000 | 42 | 125 | 9,5522 % |

Les moyennes intègrent exactement les changements d'état, sans quadrature des captures. Les valeurs brutes et celles après le filtre « moins de six systèmes distincts réutilisés dans la seconde moitié » sont conservées séparément. Tous ces cas exponentiels mobiles passent le filtre ; à N=10 000, le premier réutilise 5 441 systèmes distincts.

**Accord qualitatif :** une population persiste dans ce cas où la fermeture homogène prédit l'extinction. C'est le phénomène de recolonisation locale discuté dans l'article. Il ne s'agit pas encore d'une réplication chiffrée certifiée de sa figure. La courbe à N=10 000 continue d'évoluer pendant la fenêtre de mesure : le caractère stationnaire à 20 Tc n'est pas établi pour notre protocole.

## Les amas et les régions vides sont-ils effectivement présents ?

Pour le snapshot final à 6,3618 Ma, N=10 000, détection 250 ans :

- 919 systèmes habités, soit 9,19 % instantanément ;
- 70,48 % des cibles restées inhabitées pendant tout le dernier million d'années ;
- 73,45 % sans contact réussi pendant ce même intervalle ;
- parmi les voisins à portée d'un système habité, 99,14 % sont habités, contre 9,18 % attendus pour des étiquettes réparties uniformément à effectif occupé fixé ;
- le nombre moyen de voisins est 0,407 pour tous les systèmes et 0,762 pour les habités ;
- depuis les systèmes vides, distance médiane au plus proche système habité : 11,78 pc, percentile 90 : 20,93 pc.

Le diagnostic spatial mesure un enrichissement local d'environ ×10,8. Ce snapshot montre une structuration en amas, au-delà d'une seule fraction d'occupation non nulle. Il ne fournit ni intervalle de confiance d'ensemble, ni probabilité conditionnelle pour la Terre. La projection XY superpose des profondeurs et ne doit pas servir seule à estimer les volumes vides.

![Campagne individuelle](../research/figures/stellar-benchmarks-0.3.png)

## Sensibilité numérique et hypothèses physiques

La maille de rendu et la cadence de capture ne changent pas les états, missions ou tirages à une date finale commune. Un checkpoint restauré poursuit exactement l'histoire d'origine. Une recherche exhaustive vérifie aussi la sélection spatiale conservatrice avec étoiles mobiles, index ancien et images périodiques.

La détection de rencontres reste numérique. À N=10 000, passer de 250 à 125 ans change la moyenne de **0,789 point de pourcentage** pour cette graine. À N=1 000, le raffinement n'est pas monotone ; la dispersion entre trois graines à 250 ans couvre 3,83 points. Une divergence d'histoires individuelles n'établit ni convergence ni divergence des lois statistiques. **Les ensembles actuels ne suffisent pas à certifier la convergence statistique.**

Deux variantes montrent pourquoi l'ajustement des seuls nombres moyens serait insuffisant :

| Variante à N=1 000, graine 42 | Moyenne du dernier Tc |
|---|---:|
| Base : vie exponentielle, vitesse moyenne 3D 30 km/s | 8,3745 % |
| Même durée moyenne, vie fixe | 0 % |
| Vie exponentielle, sigma par composante de 30 km/s | 39,6362 % |

La vie fixe commence avec une cohorte de fondateurs du même âge : cet essai confond le changement de loi avec sa sensibilité à cette condition initiale, sans établir un résultat universel. Des âges résiduels et phases initiales variés devront être comparés. La convention sigma donne aussi une population physiquement plus rapide ; ce n'est pas une simple conversion d'unités. La moyenne 3D retenue en base suit la définition de vitesse moyenne de la section II.6 du papier.

Les durées de civilisation, politiques d'essaimage et ressources ne sont pas mesurées. « Calibrer » signifie ici retrouver des protocoles définis et vérifier les limites numériques, puis explorer les hypothèses plausibles ; cela ne fixe pas une valeur réelle inconnue.

## Utilisation et suite vers la galaxie complète

```powershell
start.bat
python -m galaxyspread gui --profile carroll_2019_local
python -m galaxyspread gui --replay outputs/stellar-carroll-local.replay.npz
python scripts/benchmark_stellar.py
python scripts/plot_stellar.py
```

`start.bat` ouvre désormais le laboratoire individuel à 10 000 systèmes. Le sélecteur conserve aussi la galaxie en densité du moteur moyen, explicitement exploratoire, et le laboratoire moyen résolu. Les profils individuels ont le direct, les courbes, le plein écran, l'import/export, les replays et les checkpoints dans la même interface. **Ce choix galactique utilise encore le moteur moyen 0.2, pas la nouvelle dynamique individuelle étendue artificiellement à la Voie lactée.**

La prochaine livraison galactique doit combiner le profil de densité réel et un transport macroscopique vérifié contre ces références : vitesse et largeur du front, occupation, extinctions et histoires de visites. Elle doit conserver la connectivité physique quand la taille des cellules change. Le raccord micro/macro est donc une étape de modèle à valider, et non un branchement graphique. La rotation et la cinématique orbitale doivent aussi être traitées avant les longues extrapolations galactiques.

## Vérification logicielle

**68 tests passent**, dont les tests CUDA historiques, les nouvelles règles individuelles et le parcours Qt direct → replay → sauvegarde → reprise. Le paquet wheel 0.3 est construit localement. Un essai complet a échoué dans NVVM sous le bac à sable Windows ; le même ensemble exécuté hors de ce bac passe en 10,81 s. La validation graphique interactive sur le bureau n'a pas été refaite ; les tests Qt hors écran et OpenGL automatisés passent.

Le calcul N=10 000, détection 250 ans, dure environ 141 s pour 6,36 Ma ; le raffinement à 125 ans environ 282 s. Ce sont des mesures locales CPU de cette campagne, pas un engagement de performance pour une galaxie complète.
