# Un moteur commun à plusieurs familles physiques — version 0.3

La 0.3 ajoute une **référence à systèmes stellaires individuels**, `stellar-events-0.3`. Les familles mobiles, statiques et sélectives emploient réellement la même boucle d'événements. Elles ne sont plus seulement rapprochées par une formule d'équilibre. Le renouvellement moyen CUDA 0.2 reste une autre représentation, accessible par la même interface logicielle ; les deux représentations ne sont pas déclarées physiquement équivalentes.

L'objectif est une généralisation vérifiable des mécanismes pertinents. **Nous ne disposons pas encore d'une réplication générale de l'état de l'art, ni d'un calcul galactique résolu avec tous ces mécanismes.**

## Architecture et configuration

`scenarios.py` charge une configuration typée et construit le moteur correspondant. Les deux moteurs fournissent `step`, `snapshot`, `metrics`, `checkpoint`, ainsi qu'un historique, une horloge et une configuration complète. La même interface Qt, le rendu volumique, les replays et les commandes batch les utilisent. Les restaurations choisissent le moteur d'après la version enregistrée. Un champ inconnu ou une option non prise en charge est rejeté.

Le moteur individuel sépare :

- `stellar/config.py` : unités, options, contrôles et sérialisation ;
- `stellar/world.py` : positions, vitesses, catégories et efficacité de production ; monde synthétique ou tableaux fournis à l'API ;
- `stellar/flight.py` : interceptions balistiques et images périodiques ;
- `stellar/engine.py` : états, horloges, file d'événements, stocks et observables ;
- `stellar/profiles.py` : configurations de familles, sources et contrats de comparaison.

Cette séparation permet de remplacer la génération du monde ou la cinématique sans réécrire l'interface. Une cinématique orbitale exige cependant de remplacer aussi le calcul d'interception et les bornes de recherche : activer un booléen ne suffirait pas.

## Ce qui peut être neutralisé ou modifié

| Mécanisme | Choix disponibles | Neutralisation |
|---|---|---|
| Mouvement | Statique ou balistique, vitesses gaussiennes, moyenne 3D ou sigma par composante | `motion="static"` |
| Voisinage | Portée physique, interception dans le référentiel du départ, bords isolés ou périodiques | Portée réglable, jamais définie en voxels |
| Destination | Interception la plus rapide ou tirage uniforme parmi les interceptions possibles | Pas de biais de type si `allowed_types=[]` |
| Concurrence | Réservation des destinations pendant le vol | `reserve_targets=false` autorise les doublons |
| Installation | Habité immédiatement à l'arrivée, productif après maturation | `maturation_yr=0` |
| Fabrication | Départs périodiques ou attente exponentielle, plusieurs missions simultanées | Cadence explicite ; pas de double budget de départs |
| Extinction | Durée d'épisode fixe ou exponentielle, depuis l'installation | `lifetime_myr=0` rend immortel |
| Essaimage | Colonies productives ou sédentaires, trait attaché au site ou retiré à chaque épisode | `colonizing_probability=1` |
| Mission | Succès indépendant par trajet | `mission_success=1` |
| Préférences | Catégories et proportions libres, sous-ensemble de destinations accepté, fondateur éventuellement hors de ce sous-ensemble | Une seule catégorie ou toutes acceptées |
| Ressources | Stock local, coût par lancement, efficacité du système, consommation productive et récupération | `launch_cost=0` enlève la contrainte de départ |
| Démarrage | Fraction aléatoire, nombre près du centre, demi-espace ; indices explicites dans l'API | Population vide possible |

Les options absentes du panneau restent modifiables dans le JSON et préservées à l'export, avec leur précision initiale tant que le contrôle n'est pas édité. `StellarWorld` permet des efficacités hétérogènes explicites ; aucun champ de ressources galactiques observé n'est prétendu disponible.

## Population et unités

`target_count=N` compte les systèmes **viables potentiels**, et non toutes les étoiles. Le monde uniforme est conditionné à ce nombre. En l'absence de `box_pc`, son volume est `N/(stellar_density_pc3*suitable_fraction)`. Avec une boîte explicite, c'est `N/volume` qui fixe la densité effective : la valeur nominale ne déplace pas les étoiles. Le filtre de catégories réduit ensuite les destinations acceptées. Densité d'objets, systèmes multiples et habitabilité ne sont pas des notions interchangeables.

Les distances internes sont en pc, le temps en Ma, les vitesses en pc/Ma. Les entrées publiques utilisent aussi années, a.l., km/s et fraction de c. Pour la convention `mean_3d`, la dispersion gaussienne par axe vaut `v*sqrt(pi/8)` ; pour `sigma_1d`, elle vaut directement v. La vitesse relative moyenne de deux étoiles n'est donc pas automatiquement 30 km/s.

Les profils sont des mondes locaux homogènes synthétiques. Le modèle de densité galactique de McMillan reste utilisé par la représentation moyenne ; **le moteur individuel n'échantillonne pas encore ce profil dans toute la Voie lactée**.

La couleur d'occupation du volume individuel est calculée parmi les cibles admises dans chaque cellule de rendu. Un fondateur d'une catégorie exclue reste compté dans l'effectif habité total ; les fractions et la couleur portent sur les catégories acceptées. La couche de densité représente tous les systèmes générés, extrapolés par la fraction exploitable.

## Dynamique événementielle

Chaque système est vide, habité immature, productif ou habité sédentaire. Une cible réservée reste vide jusqu'à l'arrivée ; les vols ont leur propre état et survivent à la mort du parent. L'extinction concerne l'épisode d'habitation, y compris sa maturation. Un système peut être recolonisé. Le trait d'essaimage des fondateurs est forcé pour l'épisode initial, puis suit la règle configurée.

Une source prête cherche une destination vide admissible. L'interception résout `|r + v_rel*t| = v_probe*t`, avec `t <= portée/v_probe`, y compris les images d'une boîte périodique. La trajectoire du véhicule conserve la vitesse du parent au départ plus sa vitesse de croisière relative. Le moteur ne confond pas distance instantanée et distance d'interception.

La cinématique est classique : les scénarios vérifiés à 0,01c sont non relativistes. Les configurations proches de c exigeraient un traitement relativiste avant toute interprétation quantitative. Le mot « habité » désigne ici l'état de colonisation suivi ; dans la comparaison de 2019 sans colonies sédentaires et sans maturation, il coïncide avec leur état capable d'essaimer. Une perte d'industrie qui conserverait une population habitée demanderait une transition supplémentaire.

Après un départ effectif, une nouvelle horloge de fabrication démarre. Une source bloquée ne thésaurise pas une flotte illimitée. La mort d'une cible ou la libération d'une réservation réveille immédiatement les sources proches déjà prêtes. Les événements simultanés suivent l'ordre explicite extinction, arrivée, maturation, départ, détection ; les départs simultanés ont un ordre aléatoire reproductible, indépendant de l'indice de stockage.

Les stocks sont sans dimension, entre 0 et 1. Entre événements, `dR/dt=(1-R)/T_recovery - I_productive*R/T_depletion`, avec chaque terme désactivable. Un départ débite `launch_cost/efficiency`. Le prochain franchissement d'un seuil de stock est calculé analytiquement. Un stock insuffisant empêche un départ, sans créer une mortalité ou une interdiction d'immigration implicite. L'observation et le rendu ne modifient ni stocks, ni horloges, ni tirages aléatoires.

## Discrétisation et reproductibilité

Il n'existe **aucune maille physique** dans ce moteur. `render_cells` règle uniquement l'histogramme envoyé au rendu. `dt_myr` règle seulement les dates de sortie. Changer ces deux paramètres conserve les états et les tirages exactement à une même date finale ; un test le vérifie. Les checkpoints conservent aussi missions, événements, générateurs aléatoires, stocks et intégrales d'occupation.

Il reste une approximation numérique : une source bloquée cherche les nouvelles rencontres dues au mouvement toutes les `encounter_check_yr`. Cela peut retarder une découverte, voire rater une rencontre plus brève que ce pas. Les temps de vol, décès et maturation sont des événements exacts dans les lois retenues. Une recherche spatiale conservatrice prend en compte le déplacement depuis la construction de l'index ; les interceptions finales sont vérifiées exactement. Raffiner la détection peut modifier une histoire stochastique entière : la convergence doit porter sur des statistiques d'ensembles, pas sur l'identité des individus à la fin.

Le nombre de systèmes, le volume périodique, les graines et l'horizon temporel doivent également être étudiés. Retirer la maille ne supprime ni les effets de taille finie, ni les erreurs de modélisation.

## Familles et contrats avec la littérature

| Profil | Apport couvert | Ce qui n'est pas annoncé comme reproduit |
|---|---|---|
| `carroll_2019_local` | Étoiles mobiles, interception, réservation, cadence et extinction ; paramètres d'un point stationnaire sélectionné | Ensemble des panneaux, protocole de front avec recyclage, graines originales, loi de durée de vie non explicitée dans le texte utilisé |
| `static_percolation` | Portée finie, sites qui essaiment ou restent sédentaires, composantes du graphe | Seuil d'un réseau cubique transféré artificiellement à un graphe géométrique |
| `selective_k` | Catégories stellaires, origine G et destinations K | Tables analytiques de vagues d'expansion avec leurs hypothèses propres |

Sources primaires : [Carroll-Nellenback et al.](https://arxiv.org/html/1902.04450v2), [Landis, rapport NASA](https://ntrs.nasa.gov/citations/19940022867), [Haqq-Misra et Fauchez](https://arxiv.org/abs/2210.10656). Les PDF déjà récupérés restent locaux ; références et hashes restent versionnés. Les profils et hypothèses détaillées sont aussi stockés dans les rapports.

Pour Carroll, le profil emploie provisoirement une durée exponentielle et interprète les 30 km/s comme vitesse individuelle moyenne. Ces choix sont explicites, modifiables et testés séparément. Nous ne transformons pas une ambiguïté du protocole en valeur physique calibrée. La comparaison homogène de la 0.2 reste une expérience distincte.

## Observables pour Fermi

Effectifs habités, productifs, immatures et sédentaires sont distincts. La fraction d'occupation est calculée parmi les destinations acceptées ; le nombre habité total peut aussi inclure un fondateur d'une autre catégorie. Les visites, réservations, vols, décès et missions ratées sont enregistrés séparément. Les moyennes temporelles de l'occupation intègrent les changements d'état exactement, sans dépendre de l'espacement des captures.

Deux fractions sont proposées sur un horizon configurable H : systèmes restés inhabités pendant tout `[t-H,t]`, et systèmes sans contact réussi pendant cet intervalle. Les métriques restent absentes avant d'avoir observé tout l'intervalle. Ce sont des fréquences dans une population simulée, **pas** des probabilités conditionnelles pour la Terre ou la détection d'une technosignature. Les traces ne se conservent pas encore selon une loi physique propre.

La distance au système habité le plus proche du Soleil utilise les positions individuelles. Dans une boîte périodique, elle utilise les images minimales si l'observateur est dans le domaine. Le comptage dans la sphère terrestre de diamètre 100 a.l. n'est fourni que si toute la sphère est couverte. Le Soleil est ici un point d'observation, pas un système terrestre individuel inséré et caractérisé.

## Limites prioritaires

1. Réplication de panneaux précis avec ensembles suffisants, clarification des protocoles et comparaison à leurs données numériques ; extrapolation stationnaire contrôlée.
2. Orbites et rotation différentielle, géométrie galactique et hétérogénéité réaliste des cibles ; types et efficacités actuellement indépendants des positions.
3. Construction d'une fermeture micro/macro calibrée sur ces références discrètes. Le front moyen galactique grossier reste invalide pour les petits sauts ; ce nouveau moteur local ne le corrige pas magiquement.
4. Observateurs terrestres conditionnés, survie des traces et détectabilité, après validation démographique.

Le CPU avec cKDTree et interceptions compilées Numba constitue une référence inspectable et utilisable pour les volumes locaux. Il ne prétend pas simuler individuellement les centaines de milliards d'étoiles de la galaxie. Le calcul CUDA moyen demeure disponible pour les problèmes qu'il représente correctement.
