# Vérification numérique 0.2

Baseline historique du moteur moyen, identifiée par les hashes du rapport et le commit `937b361`. La 0.3 modifie le chargement des replays dans `engine.py`, sans modifier les équations ni les noyaux de ce solveur. Les tests de la référence individuelle sont documentés séparément dans [STELLAR_BENCHMARKS.md](STELLAR_BENCHMARKS.md).

Les résultats complets et les cas qui échouent sont dans [research/numerics-0.2.json](../research/numerics-0.2.json). Le programme [scripts/validate_numerics.py](../scripts/validate_numerics.py) reproduit les essais sur CUDA, avec une référence CPU indépendante pour le temps. Il n'utilise pas des paramètres choisis pour représenter une civilisation réelle.

## Ce qui est corrigé

1. Un seul budget de départs ; plus de terme local ajouté au terme de voisins.
2. Équation physique définie avant le maillage ; le seuil homogène croissance/extinction est indépendant de h.
3. Délai de voyage/installation physique et historique des départs ; aucun délai de relais proportionnel au voxel.
4. Sous-pas contrôlés par les réactions et solution locale exponentielle exacte à flux fixé.
5. Carte de ressources de moyenne conservée, sans fraction d'interdiction ou seuil de pénurie introduit par le contraste.
6. Condition initiale intégrée dans une même boîte physique à toute résolution.

## Mesures

**Temps.** Milieu homogène, β=20/Ma, durée de vie 0,1 Ma, épuisement 0,2 Ma, récupération 1 Ma, délai 0,01326156 Ma, occupation initiale 1 %, durée 0,5 Ma. La référence RK4 donne x=0,19805578519 ; doubler sa finesse change les trois variables d'au plus 1,1×10⁻¹⁰.

| Sous-pas effectif (Ma) | Erreur relative sur l'occupation |
|---|---|
| 0,005 | 0,02125 % |
| 0,0025 | 0,00564 % |
| 0,00142857 | 0,00186 % |
| 0,00076923 | 0,000485 % |

**Seuil.** Milieu périodique uniforme, β=5/Ma, δ=10/Ma, durée 0,4 Ma. L'occupation finale vaut 0,001426447765 pour h=50, 100 et 200 pc. Le même cas ne passe plus artificiellement de croissance à décroissance selon h.

**Espace 3D, régime résolu.** Même boîte périodique de 3,2 kpc, même implantation initiale physique et même noyau de rayon 400 pc. Ce grand rayon est un réglage de banc numérique, pas un voyage interstellaire recommandé. Doubler la résolution multiplie bien les voxels par huit.

| h (pc) | Voxels | Occupés attendus à 2 Ma | Écart spatial L1 vers la grille suivante |
|---|---|---|---|
| 100 | 32 768 | 99 634,24 | 3,44 % |
| 50 | 262 144 | 99 597,69 | 0,976 % |
| 25 | 2 097 152 | 99 578,16 | référence fine |

L'écart sur le total est respectivement 0,0367 % et 0,0196 %. La restriction de la grille fine est une moyenne exacte de blocs 2³ ; on compare des champs d'occupation, pas seulement une courbe globale.

**Petits sauts réels, front plan.** Rayon 3,066 pc, même longueur périodique de 1,6 kpc, seuil d'observation x=0,1, vitesse mesurée entre 0,5 et 1 Ma :

| h (pc) | Vitesse (pc/Ma) |
|---|---|
| 3,125 | 216,23 |
| 0,78125 | 204,74 |
| 0,390625 | 204,74 |
| 0,1953125 | 204,75 |

La convergence du front devient bonne lorsque la longueur physique est effectivement résolue. Les vitesses proviennent du même solveur, pas d'un ajustement du coefficient à la maille. L'écart de la fermeture moyenne aux systèmes discrets reste à examiner séparément.

Une référence analytique indépendante est également calculée. Au bord peu dense, une solution proportionnelle à exp[−p(x−ct)] donne H+δ = β M(p) exp(−τH), et la vitesse de propagation linéaire prédite est min H(p)/p. M est la transformée exponentielle du noyau spatial ; pour une coquille sphérique continue, M(p)=sinh(pL)/(pL). Aucun pas spatial ou temporel n'intervient.

On obtient **205,329 pc/Ma** sur l'axe pour la quadrature à 26 directions, **204,773** pour une diagonale de face et **204,414** pour une diagonale du cube. La coquille angulaire continue donne **203,925 pc/Ma**. Le biais angulaire axial de cette quadrature est donc environ 0,69 % dans ce cas. Le front fin mesuré sur l'intervalle 0,5–1 Ma est à moins de 0,3 % de la prédiction axiale ; sa limite de long temps n'est pas directement mesurée sur ce petit domaine. Cette relation homogène ne constitue pas un théorème pour la galaxie hétérogène.

## Échec grossier conservé et expliqué

Avec le même petit saut physique, des mailles de 50–100 pc remplissent presque tout le petit domaine de test avant la mesure finale : **ces résultats échouent**, ils ne prouvent aucune vitesse nulle. Le rapport stocke `boundary_reached=true` et une vitesse absente. Même une conservation exacte du budget, des moments corrects et une reconstruction exponentielle du flux ne suffisent pas.

La raison est aussi la fermeture de la saturation dans la cellule. Pour un exemple local logistique :

\[
\overline{\beta u(1-u)}=\beta[\bar u(1-\bar u)-\operatorname{Var}(u)].
\]

Une cellule traversée par un front peut avoir une moitié saturée et une moitié vide : \(\bar u=1/2\), mais la vraie réaction moyenne est presque nulle hors de la mince interface. Appliquer la réaction à la seule moyenne donne artificiellement β/4. Ce diagnostic mathématique ne dépend pas d'une difficulté du langage ou de CUDA. Il manque de l'information sous-maille sur la forme, la surface et l'état du front.

Le noyau de départ est maintenant physique, mais **la fermeture scalaire ne peut pas être certifiée sur la grille galactique grossière**. Le laboratoire local est donc proposé pour les vérifications et les grilles galactiques sont signalées comme exploratoires. Les portées n'ont pas été gonflées dans les scénarios physiques pour obtenir une apparence de convergence.

## Prochaine étape mathématique

La piste prioritaire est un schéma préservant la limite d'interface fine : transformation de Hopf–Cole, décomposition micro/macro et Hamilton–Jacobi, comparé aux fronts résolus et à des systèmes discrets avant intégration dans les ressources hétérogènes. [Hivert 2018](https://arxiv.org/abs/1705.06054) propose un schéma de ce type pour une équation cinétique de réaction/transport. [Méndez, Campos & Fedotov 2004](https://doi.org/10.1103/PhysRevE.70.036121) traitent les vitesses de fronts à sauts de vitesse finie. Leurs équations diffèrent de notre renouvellement à retard : appliquer leur théorème directement au présent code serait injustifié.

Le raffinement adaptatif est une autre option, mais raffiner uniformément la Voie lactée à 0,5 pc serait hors budget. Une boîte de 51,2×51,2×6,4 kpc à cette maille compterait environ **134 000 milliards** de cellules. Passer de 100 à 50 pc reste environ deux ordres de grandeur trop grossier pour résoudre directement les sauts actuels.

## Exécution et portée

```powershell
python scripts/validate_numerics.py --benchmark
python -m pytest -q
python -m galaxyspread batch --config examples/local-resolved.json --require-resolved --steps 20 --output outputs/local-resolved.replay.npz
python -m galaxyspread gui --replay outputs/local-resolved.replay.npz
```

Le laboratoire local utilise les données galactiques autour du Soleil, 2 097 152 cellules de 0,5 pc dans un cube de 64 pc. Ses frontières ouvertes deviennent importantes quand l'expansion atteint le bord. Le bouton dédié dans l'application crée cette configuration ; le replay fourni localement couvre les 0,1 premières Ma.

Le benchmark galactique de début d'expansion mesure environ **0,9 s par intervalle affiché de 0,01 Ma**, avec 19 sous-pas sur 16 777 216 cellules, RTX 4060 Laptop. Il ne caractérise pas un volume entièrement actif ; le coût de dispersion augmente avec la population du domaine. Les anciens 60 ms correspondaient à un autre modèle et ne sont pas le coût de la 0.2.

Ces vérifications ne permettent pas encore d'estimer une probabilité de vide galactique ou de résoudre le paradoxe de Fermi. La calibration des valeurs physiques est volontairement reportée après la validation du traitement sous-maille.
