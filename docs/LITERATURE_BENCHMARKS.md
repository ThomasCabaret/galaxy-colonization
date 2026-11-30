# Ce qui est quantitatif aujourd'hui, et première comparaison publiée

**Périmètre de ce document : représentation moyenne 0.2, baseline `147ad02`.** La 0.3 ajoute une référence individuelle et de nouvelles campagnes dans [STELLAR_BENCHMARKS.md](STELLAR_BENCHMARKS.md). Les réservations et histoires individuelles désormais disponibles dans ce second moteur n'ont pas été ajoutées rétroactivement aux expériences ci-dessous.

**Le moteur actuel permet des tests quantitatifs sur certains problèmes bien définis. Il ne permet pas encore une réplication générale des simulations galactiques de la littérature.** La réussite des tests numériques de la 0.2 ne démontrait pas cette seconde capacité.

## Périmètre utilisable

| Question | Statut actuel |
|---|---|
| Équilibres et seuils homogènes, sans ressources variables | Quantitatif ; première comparaison publiée exécutée ci-dessous |
| Fronts locaux dont les longueurs physiques sont résolues | Quantitatif sous contrôle de convergence ; vérifié dans NUMERICS.md |
| Temps de traversée galactique avec petits sauts et maille de 50–400 pc | Pas validé ; front sous-résolu |
| Distribution des vides, amas qui se recolonisent, extinction d'un fondateur | Non représenté par la fermeture démographique moyenne actuelle |
| Probabilité que la Terre n'ait pas été visitée pendant un intervalle donné | Non représentée ; une densité moyenne ne fournit pas une histoire individuelle |

Une maille fine élimine certaines erreurs numériques. Elle ne remplace pas un graphe de systèmes, une sélection de cibles ou une loi d'extinction qui manquent au modèle.

## Campagne exécutée

Cible : [Carroll-Nellenback et al., AJ 158, 117, version arXiv 1902.04450v2](https://arxiv.org/html/1902.04450v2), loi homogène de la section V, équations 28–32. Le cas avec cibles déjà réservées de l'appendice X.2 est également calculé comme référence, **pas simulé par notre moteur**.

**54 calculs CUDA effectifs**, avec `Engine.step`, et les ressources neutralisées :

- 6 rapports durée de vie / période effective de départ, chacun à deux pas internes ;
- 16 points physiques : une grille de fractions exploitables et de durées de vie, plus le point η=0,1 et durée de vie 125 000 ans ; chacun à deux pas ;
- pour 5 de ces points, une seconde variante impose explicitement le taux effectif défini dans le papier ; elle est elle aussi exécutée aux deux pas.

Les paramètres communs choisis pour cette comparaison sont ρ=0,08 système/pc³, portée 10 a.l., vitesse 0,01c, vitesse stellaire caractéristique 30 km/s et T_p=0,01 min(T_s,T_c). Ce sont des points sélectionnés du protocole publié, **pas une reconstitution des 117 simulations originales**. Nous n'avons pas comparé aux données numériques brutes de leurs panneaux simulés.

L'environnement homogène est représenté par une cellule périodique répétée. Les 64 voxels de calcul ne désignent pas 64 étoiles : ils portent des densités moyennes. Le noyau spatial est normalisé ; en symétrie homogène sa forme s'efface. La comparaison porte sur l'équilibre, car notre renouvellement garde un délai de voyage et l'ODE de la section V n'a pas les mêmes transitoires.

Les taux imposés sont déduits des équations du papier **sans ajuster les résultats d'occupation**. L'adaptateur expérimental conserve leur origine dans le manifeste et reconstruit le contrôle temporel pour ce taux, y compris au-delà du budget de départs natif. Cela ne constitue donc pas une reproduction obtenue par la seule configuration native.

## Résultats mesurés

La loi commune est X_eq=max(0,1−T_l/T_s). Les six cas de contrôle retrouvent cette limite à une erreur absolue maximale **2,1×10⁻⁶**. Les variantes employant le taux effectif du papier restent à **5,6×10⁻⁵**, soit **0,0056 point de pourcentage**, au pire sur les points sélectionnés.

Tous les pas internes de la seconde passe sont effectivement divisés par deux ; changer seulement `solver_tolerance` ne l'aurait pas assuré. L'écart maximal entre passes est 2,9×10⁻⁵. Quelques petits écarts augmentent au pas plus fin : l'état de production reste float32 et la précision de l'équilibre ne doit pas être annoncée comme arbitraire. Le test vise ici une précision absolue de 10⁻⁴ sur la fraction.

| Point choisi | Formule homogène publiée | CUDA, taux du papier imposé | CUDA, règle native |
|---|---:|---:|---:|
| f=0,03 ; durée de vie 1 Ma | 65,4668 % | 65,4613 % | 98,2240 % |
| η=0,1 ; durée de vie 0,125 Ma | 0 % | pratiquement 0 % | 97,0996 % |

Les valeurs CUDA ci-dessus utilisent le pas interne le plus fin de la campagne. **La colonne « formule » n'est pas leur simulation d'étoiles.** Le second cas ne compare donc pas 0 % à une fraction simulée qu'ils auraient publiée : il expose la différence entre deux fermetures homogènes. Le papier discute précisément des écarts entre sa propre approximation homogène et les amas de sa simulation.

![Contrôles homogènes et différence de règles de taux](../research/figures/literature-equilibria-2019.png)

Le fait de retrouver une loi commune est un contrôle d'implémentation utile. Il ne constitue pas une confirmation indépendante de la description d'une galaxie ni des conclusions de Fermi.

## Pourquoi les réglages natifs divergent

Notre version 0.2 moyenne des taux de départ des populations connectées et isolées. La fermeture homogène du papier moyenne des temps d'attente, puis en prend l'inverse. Ces opérations diffèrent fortement dans une population hétérogène. Nous plafonnons aussi la cadence de référence par le temps de vol ; ce n'est pas leur règle générale de départ. Le mécanisme de réservation d'une destination pendant un voyage n'est pas un état de la 0.2.

Les différences importantes du tableau dépassent largement les écarts numériques mesurés. Elles identifient un désaccord de **modèles**. Elles ne départagent pas leur pertinence physique. Un petit moteur à systèmes discrets, avec règles réellement appariées, est nécessaire pour trancher ces fermetures et leurs corrélations.

## Ce qu'exige une réplication plus complète

| Cible | À ajouter ou à apparier |
|---|---|
| Simulations stellaires de Carroll-Nellenback et al. | Positions et vitesses de systèmes discrets, mouvements, choix de destinations, réservations, horloges de départ/extinction, observables et initialisation identiques |
| Percolation de [Landis](https://ntrs.nasa.gov/citations/19940022867) | Graphe persistant et état colonisateur/non-colonisateur ; une fraction moyenne et σ=0 ne construisent pas ce graphe |
| Scénarios de [Haqq-Misra & Fauchez 2022](https://arxiv.org/abs/2210.10656) | Règles d'expansion et de rencontres correspondantes ; une fraction de cibles seule ne représente pas les vagues et leur branchement |

L'objectif raisonnable est un corpus de protocoles explicites et des modules interchangeables. **L'affirmation que toutes ces études seraient déjà accessibles en mettant quelques paramètres à zéro serait incorrecte.** Les paramètres neutres retirent des mécanismes présents ; ils ne créent pas les états ou règles absents.

Pour les fronts galactiques sous-résolus, la piste concrète est de représenter séparément la portion de voxel atteinte et l'occupation à l'intérieur de cette portion, avec une position de front continue. Les vitesses et recolonisations seraient testées contre le laboratoire résolu et un moteur discret local. Cette séparation répond à la variance sous-maille exposée dans [NUMERICS.md](NUMERICS.md) ; **elle n'est pas encore implémentée ni validée**. Une méthode conservant la limite d'interface fine, plutôt qu'un ajustement de vitesse à h, reste l'objectif technique.

L'ordre proposé est donc : reproduire les règles et observables d'un petit cas publié, vérifier convergence et variabilité entre graines, puis utiliser ce cas comme référence pour le modèle rapide. Un désaccord persistant à règles réellement identiques pourra alors justifier d'examiner aussi le modèle publié.

## Reproduire et auditer

```powershell
python scripts/benchmark_literature.py
python scripts/plot_literature.py
python -m pytest -q
```

Le tracé requiert Matplotlib, disponible via l'option d'installation `.[research]`, pas nécessaire à l'application. Les sorties légères sont [le JSON complet](../research/literature-benchmark-2019.json) et [le CSV](../research/literature-benchmark-2019.csv). Le JSON distingue taux natif et imposé, donne les configurations et substitutions d'environnement, les pas effectifs, la dérive finale et les hashes des sources exécutées. Son `source_commit` identifie le socle du moteur, `937b361` ; les nouveaux outils sont identifiés par leurs hashes. Aucune loi du moteur de production n'a été modifiée pour obtenir ces accords.
