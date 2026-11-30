# Modèle 0.2 : renouvellement à retard et dispersion physique

Ce document décrit la représentation moyenne, conservée dans la 0.3. Le nouveau moteur individuel et les familles configurables sont décrits dans [GENERAL_MODEL.md](GENERAL_MODEL.md) ; ils n'héritent pas automatiquement des conclusions de cette fermeture.

Cette version remplace les relais de la 0.1. Elle apporte une équation indépendante du maillage, un solveur de référence vérifié et un laboratoire local résolu. **Elle ne valide pas encore les fronts galactiques sur des voxels de 50–400 pc.** Les échecs de convergence grossière sont conservés dans [NUMERICS.md](NUMERICS.md), pas masqués par un changement de portée.

## Grandeurs physiques et état

On note k(x) la densité de systèmes exploitables, a(x,t) la densité **moyenne** de systèmes productifs, r(x,t) le stock relatif et b(x,t) la densité estimée de systèmes distincts ayant atteint cet état productif. Chaque cellule stocke leurs intégrales A, K, B et son stock R. La quatrième colonne d'état est réservée ; l'ancien délai de relais lié au voxel a disparu.

Les effectifs peuvent être fractionnaires. Ce moteur est une fermeture déterministe de champ moyen, choisie pour vérifier les équations et la convergence sans confondre bruit de tirage et erreur numérique. Il **ne simule pas le destin aléatoire d'une civilisation fondatrice**, ni la probabilité d'une extinction locale ou d'une visite terrestre. La capacité attendue n'est plus arrondie au hasard par voxel.

La boîte peut être centrée ailleurs que sur le centre galactique (`center_x_pc`, etc.). Une fenêtre locale autour du Soleil utilise exactement les mêmes coordonnées galactiques et profils de masse. Les limites restent ouvertes, sans rebouclage ; `boundary=periodic` sert aux cas synthétiques de vérification.

## Une seule production de descendants

Le flux de départs est

\[
e(x,t)=\beta(x)\,Q(x)\,r(x,t)\,a(x,t).
\]

Avec un noyau spatial normalisé W de rayon physique L et un délai τ, le flux d'arrivées est

\[
j(x,t)=\int W(z)e(x-z,t-\tau)\,dz,\qquad \int W(z)dz=1.
\]

Les équations de la fermeture sont

\[
\partial_t a=j(1-a/k)-\delta a,\quad
\partial_t b=j(1-b/k),\quad
\partial_t r=(1-r)/T_{rec}-(a/k)r/T_{dep}.
\]

δ = 1/T_life ; une durée nulle désactive le mécanisme correspondant. Aucun taux supplémentaire de naissance n'est ajouté à l'intérieur d'un voxel. Les tentatives qui atteignent une destination déjà productive échouent ; elles ne sont pas redistribuées gratuitement vers une destination libre. L'essaimage ne retire pas le système parent.

**Test analytique essentiel.** Dans un milieu homogène sans épuisement, Q=R=1, la linéarisation vérifie

\[
s+\delta=\beta e^{-s\tau}.
\]

Le signe du taux de croissance dépend de β−δ et le nombre moyen de descendants sur une vie productive vaut β/δ. Aucun h ou « temps pour traverser un voxel » n'apparaît dans ce seuil. Le délai ralentit la croissance et peut influer sur les transitoires ; il n'autorise pas des naissances instantanées.

## Portée, départs, rencontres, délai

Le premier noyau est une coquille isotrope : chaque implantation réussie se situe à la distance caractéristique L = `range_ly`/3,26156378. Cela représente une **famille de sauts de même longueur**, pas une population réaliste de cibles à toutes les distances inférieures à une portée maximale. Le choix d'un noyau de distances et d'une distribution de délais différents reste une extension du modèle.

T_vol = L/v, T_cad = max(intervalle_départs, T_vol), τ = T_vol + installation. Le plancher T_vol dans T_cad représente un budget de départs sérialisé de référence ; Q est un facteur relatif de productivité pouvant dépasser 1. Ce choix doit être calibré ultérieurement avec les flottes et les coûts de production. Les fondateurs sont productifs à t=0 ; aucun départ ni aucune mission n'existe à t<0.

Le délai mène au nouvel **état productif** : les visites physiques précédant la fin de l'installation ne sont pas un observable séparé. La durée de vie configurée porte sur l'état productif. Les pertes pendant le voyage et l'installation ne sont pas simulées. Un départ déjà effectué n'est pas annulé par la disparition ultérieure du parent.

Pour une densité k, μ = 4π k L³/3, P₀ = exp(−μ), et ν_enc = k π L² σ. Le taux de référence est

\[
\beta=(1-P_0)/T_{cad}+P_0\,\nu_{enc}/(1+T_{cad}\nu_{enc}).
\]

On moyenne les **taux** des sous-populations connectée et isolée. Quand σ=0, les systèmes ayant une cible gardent leur taux fini et les isolés ne bénéficient d'aucune rencontre. L'ancienne attente infinie appliquée à toute la population est supprimée. Cette fermeture mélange les voisins possibles au cours des générations ; **elle ne prédit pas la percolation d'un graphe stellaire statique**. σ reste une échelle de rencontre, pas un transport d'orbites ; sa définition cinématique devra être précisée avant calibration.

## Discrétisation spatiale

`exponential_fv`, le schéma de référence, reconstruit une densité positive dans chaque volume fini. Ses pentes logarithmiques limitées sont déterminées par les cellules voisines. Pour chaque direction physique Ω, la translation LΩ est intégrée dans les tranches sortantes de la cellule. Les fractions sont des intégrales d'exponentielles normalisées, non des taux de reproduction arbitraires vers des voisins.

Chaque source redistribue exactement son budget de départs avant les pertes aux frontières, à l'arrondi près. Des atomiques float64 additionnent les flux ; l'état reste float32. Une quadrature sphérique de 26 directions utilise les poids 1/21 pour les axes, 4/105 pour les diagonales de face et 9/280 pour les diagonales du cube. Ses moments sphériques jusqu'au degré six sont vérifiés séparément. Cela n'élimine pas toute erreur angulaire sur un front.

Un schéma `moment` est conservé comme **comparaison numérique** : poids positifs de somme 1, moyenne nulle et covariance L²I/3 exactement, à tout h. Il démontre que préserver les moments d'un noyau ne suffit pas à résoudre une interface très fine. Les figures de moments dans les métadonnées décrivent ce schéma de comparaison, pas le schéma non linéaire `exponential_fv`.

La reconstruction exponentielle reproduit un flux exponentiel isolé et améliore le régime résolu. **Elle échoue aussi sur un front fortement sous-résolu** : l'occupation et la saturation des destinations restent moyennées dans la cellule. Aucun correctif de vitesse ajusté arbitrairement à h n'est utilisé pour cacher cet échec.

Dans le modèle continu, une chaîne de sauts a une vitesse maximale L/τ ≤ v. Une représentation par moyennes de cellules ne conserve pas ce support causal exact à la taille d'un voxel : des traces numériques trop rapides subsistent lorsqu'on ne résout pas le front. L'ancienne affirmation d'une borne causale stricte du moteur grossier ne s'applique donc pas à la 0.2.

## Intégration temporelle

Un anneau CUDA conserve les émissions passées. Le pas interne est choisi à partir du délai, d'une borne de croissance de renouvellement et des taux d'extinction/épuisement/récupération, **indépendamment du voxel**. `dt_myr` est l'intervalle entre sorties ; `solver_tolerance` contrôle la variation admise par sous-pas. Ce contrôle a priori n'est pas une garantie universelle d'erreur : on teste sa convergence.

L'interpolation linéaire de l'historique est intégrée sur tout le sous-pas, y compris lorsque l'intervalle traverse le début des premières arrivées. Le passé négatif est exactement nul. Le pas interne reste inférieur au délai : tous les flux nécessaires sont déjà connus.

Pour s = J/K gelé sur ce sous-pas, x=A/K vérifie x′ = s−(s+δ)x. On utilise sa solution exponentielle exacte, plutôt qu'un tirage avec des parents artificiellement gelés pendant une longue durée. La ressource est intégrée exactement à occupation de milieu de pas fixée. B augmente avec le risque d'arrivée et reste entre A et K. Le cas homogène est confronté à un autre intégrateur CPU, méthode des pas + RK4 très fin.

## Ressources sans barrières cachées

Le champ corrélé reste synthétique, à échelles physiques 1 500, 650 et 320 pc. On pose Q = `resource_mean` × (1 + contraste × bruit borné), puis on normalise sa moyenne pondérée par K au `resource_mean` demandé. Augmenter le contraste ne réduit donc plus mécaniquement le budget moyen ni n'impose une fraction de capacité interdite.

Q et R réduisent continûment les départs de la source. **Ils n'interdisent pas l'arrivée d'une mission** dans la destination. Le seuil fixe R=5 % et la mortalité automatique sur 50 000 ans ont été retirés. Une pénurie mortelle, un besoin vital minimal ou une vraie inhospitalité devront devenir des hypothèses physiques explicites avec leurs propres paramètres.

L'initialisation utilise une boîte physique de demi-côté `initial_radius_pc`, intégrée exactement sur chaque voxel, avec un effectif total conservé. Elle ne change plus de taille quand on raffine la grille. Dépasser la capacité locale provoque une erreur explicite. Pour un seul fondateur, cette distribution est une incertitude moyenne sur sa localisation, pas une liste de fondateurs partiels.

`resource_seed` règle la géographie. `seed` est conservé pour lire les anciens fichiers ; il n'intervient pas dans la démographie déterministe. Comparer des graines ne mesure ici que l'effet de cartes de ressources différentes.

## Données galactiques

Les profils sont conservés depuis la 0.1 et proviennent de [McMillan 2017](https://arxiv.org/abs/1608.00971), tableau 3 : disque mince (Σ₀=896 M☉/pc², Rᵈ=2 500 pc, h=300 pc), disque épais (183, 3 020, 900), bulbe (ρ₀=98,4 M☉/pc³, r₀=75 pc, coupure=2 100 pc, α=1,8, aplatissement=0,5). L'intégrale verticale des disques et la quadrature centrale à huit points restent utilisées. Le profil radial est évalué au centre du voxel.

La conversion par 0,8 M☉/système, la fraction exploitable, les bras logarithmiques et les ressources sont des approximations séparées. Il n'y a pas de catalogue observé complet, de halo cible, d'évolution stellaire ni de mouvement orbital dans cette version.

## Observables, fichiers et limites

Les fractions sont pondérées par la capacité en systèmes, pas par le volume vide. A mesure une occupation productive moyenne ; B une estimation d'états productifs passés par mélange local. Elles ne constituent pas des probabilités de traces détectables ou une histoire de visites individuelles.

La courbe terrestre de distance devient la distance à une **région dépassant un seuil de densité attendue par pc³**, configurable par `observer_density_pc3`. Le seuil est physique, indépendant de h, et n'intervient jamais dans la dynamique. La distance est encadrée par les boîtes des cellules sélectionnées ; elle n'est plus appelée « colonie individuelle la plus proche » pour la 0.2. Le voisinage de diamètre 100 a.l. reste une intégration de densité par quadrature, avec couverture du domaine indiquée.

`spatial_resolution_ok` indique si L/h ≥ 4, premier filtre nécessaire pour les expériences proposées, **pas une preuve de convergence de n'importe quel scénario**. Les calculs grossiers affichent une alerte persistante, y compris dans la vue agrandie. `--require-resolved` permet de les refuser en batch ; le script d'ensembles les refuse par défaut.

Les checkpoints 0.2 incluent l'historique de missions et le plan de sous-pas. La continuation est testée sur ce matériel ; des différences d'arrondi peuvent dépendre de l'ordre d'addition GPU et du matériel. Les checkpoints 0.1 sont refusés. Les replays 0.1 restent consultables avec leur version historique, sans réétiquetage de leurs résultats.

La mémoire nécessaire est vérifiée avant allocation : l'historique de retard coûte plus que l'ancien relais. Le plafond de 134 millions de cellules n'est pas une promesse de fonctionnement sur 8 Go. Un raffinement uniforme par deux dans les trois axes ne résout de toute façon pas les sauts de quelques parsecs d'une grille initiale à 100 pc.

**Priorité restante :** un modèle sous-maille de front, dérivé d'une limite cinétique/Hamilton–Jacobi ou un raffinement adaptatif, validé contre ce moteur résolu. Ensuite seulement : calibration des distributions de distances/délais, extinction stochastique à échelle physique, mouvements stellaires, habitat/industrie et observables de Fermi. Les références mathématiques sont dans [research/numerical-references.json](../research/numerical-references.json).
