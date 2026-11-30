# Modèle 0.1 : relais mésoscopiques

## Question et observables

On explore si une civilisation initiale peut occuper durablement les systèmes accessibles d'une galaxie, ou laisser des régions inoccupées. Il n'y a pas d'apparition spontanée de nouvelles civilisations dans cette version. L'extinction totale est donc absorbante.

Les mesures principales sont le nombre de systèmes occupés, leur fraction parmi les systèmes exploitables, la fraction estimée déjà visitée, les ressources restantes, le nombre de voxels occupés et la part de capacité située dans des voxels entièrement vides. La fraction inoccupée compte aussi les systèmes désertés : elle ne se confond pas avec la fraction jamais visitée.

### Distance et voisinage terrestre

Pour chaque voxel contenant au moins une colonie, on calcule les distances minimale et maximale entre le Soleil et les points de sa boîte physique. Le minimum de toutes les distances minimales et le minimum de toutes les distances maximales encadrent la distance réelle de la colonie la plus proche, dont la position sous-voxel est inconnue. L'encadrement tient compte des trois dimensions. L'absence complète de colonies donne une valeur absente, jamais une distance nulle. La bande de la courbe utilise une échelle logarithmique `log(1+d)` afin d'inclure zéro.

Pour la sphère de 50 a.l. de rayon autour du Soleil, une quadrature sphérique détermine le volume qui recouvre chaque voxel. Elle utilise 12 nœuds de Gauss-Legendre en rayon, 20 en cosinus d'angle polaire et 80 azimuts. Le nombre attendu de colonies est Σ Aᵢ·Vᵢ/V_voxel, et la densité correspondante est exprimée pour 1 000 années-lumière cubes. Le comptage uniforme est exact en volume total ; le recouvrement de frontières quelconques reste une approximation de quadrature. Les huit octants d'une frontière passant par le Soleil reçoivent des poids symétriques.

Ces nombres peuvent être fractionnaires : ce sont des attentes sous l'hypothèse de répartition uniforme dans les voxels, pas des étoiles individuellement échantillonnées. Un voxel fin mesure encore 326 a.l. de côté. Les volumes hors de la boîte de simulation sont exclus et leur couverture partielle est signalée. Le zoom graphique ne modifie ni la résolution physique ni les statistiques.

Un observateur est placé au rayon solaire, à l'angle 0°, alors que la civilisation fondatrice est par défaut à 180° au même rayon. Les fractions dans le voxel solaire sont des moyennes locales. Aucune étoile ou planète individuelle n'est résolue ; elles ne donnent pas la probabilité empirique que la Terre ait été visitée. Les domaines de test plus petits que le rayon solaire signalent `solar_in_domain=false`.

## Galaxie et provenance

Le fichier `galaxyspread/data/milky_way.json` contient les paramètres de masse stellaire de [McMillan, 2017, MNRAS 465, 76](https://arxiv.org/abs/1608.00971), tableau 3 et section 2 :

| Composante | Profil / paramètres |
|---|---|
| Disque mince | Σ₀ = 896 M☉/pc² ; Rᵈ = 2 500 pc ; h = 300 pc |
| Disque épais | Σ₀ = 183 M☉/pc² ; Rᵈ = 3 020 pc ; h = 900 pc |
| Bulbe | ρ₀ = 98,4 M☉/pc³ ; r₀ = 75 pc ; rcut = 2 100 pc ; α = 1,8 ; q = 0,5 |

Les disques suivent ρ = Σ₀/(2h) exp(−R/Rᵈ−|z|/h). Le bulbe suit ρ = ρ₀/(1+r′/r₀)^α exp[−(r′/rcut)²], avec r′² = R²+(z/q)². Les profils verticaux des disques sont intégrés dans le voxel ; le bulbe utilise une quadrature de Gauss à huit points dans la région centrale. Le rayon des disques est évalué au centre du voxel.

La masse est convertie en nombre de **systèmes** par une masse moyenne paramétrable de 0,8 M☉/système. Cette conversion est une hypothèse distincte du modèle de masse observé ; elle ne constitue pas un catalogue. La capacité K est un arrondi stochastique du nombre attendu de systèmes exploitables. Les fractions de systèmes exploitables et leur indépendance sont des hypothèses de scénario.

Une modulation à quatre bras logarithmiques de contraste 0,15 est ajoutée aux disques ; sa géométrie simplifiée n'est pas une reconstruction observationnelle. Les profils sont tronqués par la boîte, avec des frontières ouvertes : pas de rebouclage périodique. Le halo stellaire étendu, le gaz et la matière noire ne sont pas des cibles de colonisation dans cette version. Le gaz et la métallicité ne sont pas encore modélisés séparément.

## État d'un voxel

- K : capacité fixe en systèmes exploitables ; n : densité correspondante.
- A : nombre de systèmes actuellement occupés et potentiellement productifs.
- R ∈ [0,1] : fraction de stock accessible restant.
- B ∈ [A,K] : nombre **estimé** de systèmes distincts déjà visités.
- t_ready : date avant laquelle le patch ne peut pas transmettre à un patch voisin.

Les champs sont stockés en float32. Les tirages de naissance/extinction donnent des comptages entiers ; au-delà de 2²⁴ systèmes par voxel, la précision entière unitaire du float32 n'est plus disponible. Les configurations usuelles limitent ce problème, mais les résolutions très grossières/fractions élevées demandent prudence.

## Transport et croissance

La séparation typique est ℓ = min(portée, [3/(4πn)]^(1/3)). La probabilité de n'avoir aucune cible dans la portée est P₀ = exp(−4πn portée³/3), sous une approximation de Poisson homogène.

Le temps moyen d'attente de rencontre est T_enc = 1/(n π portée² σ), avec σ la dispersion stellaire. Le cycle effectif vaut T = ℓ/v + installation + intervalle de départ + P₀ T_enc. Si σ = 0, une attente très longue remplace les rencontres absentes. Ce modèle ne suit pas les orbites.

Ces idées de portée, densité, attente et durée de vie sont inspirées de [Carroll-Nellenback et al., 2019, révision 2020](https://arxiv.org/abs/1902.04450). Notre processus sur patches et ses coefficients sont une **approximation propre au prototype**, pas une reproduction validée de cet article.

Chaque nouveau patch attend au minimum T_cross = max(taille_voxel/v, taille_voxel·T/ℓ) avant d'émettre vers ses six voisins de face. Les buffers sont alternés : aucun résultat du pas courant n'alimente le même pas. La propagation à travers une succession de patches a donc une vitesse finie, bornée par v, avec un retard de discrétisation. La grille induit une anisotropie directionnelle qui reste à calibrer.

La croissance interne utilise un taux ln(2)/T multiplié par A/K et la disponibilité des ressources. Le flux entrant est la somme des contributions A_voisin·disponibilité/(6 T_cross_voisin), pour les voisins prêts. La probabilité de colonisation par système libre pendant Δt est 1−exp(−taux_total Δt). Les nouvelles implantations sont tirées parmi K−A systèmes libres. L'exportation représente l'essaimage et ne retire pas l'implantation du système émetteur.

Naissances et extinctions lisent l'état précédent. La capacité libre pour les naissances est donc celle d'avant les décès de ce pas. Les taux d'émission locale et voisine sont corrigés par l'exposition parentale (1−exp(−δΔt))/(δΔt), pour ne pas attribuer un pas entier de départs à un parent qui meurt au cours du pas. Les descendants ne se reproduisent pas pendant leur pas de naissance. Les probabilités sont intégrées exponentiellement, mais les autres taux sont gelés : les résultats restent sensibles à Δt. Le délai de construction n'est pas une cohorte d'âge exacte par système ; sa contribution est agrégée dans T et dans le délai inter-patch.

Les tirages binomiaux sont exacts pour les petites populations et par inversion pour les petites moyennes ; une approximation normale bornée est utilisée pour les populations denses. Le générateur est un hash déterministe des indices, du pas, de la graine et du processus. Il sert à rendre les expériences reproductibles ; il n'est pas un générateur scientifique validé de type Philox. Les résultats identiques entre matériels/versions ne sont pas garantis.

## Ressources, extinction, visites

L'accessibilité Q est un champ synthétique corrélé sur des centaines de parsecs, indépendant de la densité stellaire. Le contraste règle son hétérogénéité ; certaines régions atteignent Q=0 et peuvent interrompre des relais. Il n'existe pas de mesure de ces ressources à l'échelle galactique : ce champ représente une famille d'hypothèses.

La disponibilité productive est Q·max(0,(R−0,05)/0,95). Le stock évolue selon dR/dt = (1−R)/T_recovery − (A_eff/K) R/T_depletion, intégré exactement à A_eff fixé. A_eff est l'occupation de début de pas multipliée par l'exposition de survie ; les descendants ne consomment qu'à partir du pas suivant. Une durée d'épuisement nulle désactive la consommation ; une durée de récupération nulle désactive la récupération. La récupération signifie recyclage ou accès à de nouveaux stocks, pas création de matière.

Le risque de perte locale est 1/T_life, augmenté d'un terme de pénurie lorsque R < 0,05. Une durée de vie nulle désactive l'extinction de base. La durée de vie est celle de l'occupation productive d'un système ; une panne n'éradique pas d'un coup tout un voxel. L'inhabitation sans capacité d'essaimage n'est pas un état séparé dans cette version.

Après b nouvelles implantations, B augmente de b·(K−B)/(K−A). Cela suppose un mélange uniforme des destinations libres à l'intérieur du voxel. B est une espérance de comptage unique, pas une liste de visites. L'épuisement, la perte de capacité et la recolonisation peuvent laisser B élevé avec A faible.

Le couplage de ressources et de persistance a des précédents, notamment [Roudenko & Pierre-Boyer, prépublication 2024 / Acta Astronautica 2026](https://arxiv.org/abs/2411.00061). Nous n'utilisons pas leur modèle population-environnement-technologie, leurs conflits ou leurs paramètres adimensionnels.

## Portée scientifique de la version

Les tests vérifient l'absence d'apparition spontanée, le délai de relais, les frontières non périodiques, la persistance des visites après extinction, la recolonisation, les bornes de ressources/comptages et la reprise de calcul. Ils ne valident pas l'approximation macroscopique contre une galaxie réelle.

Restent nécessaires : calibration sur des systèmes stellaires discrets ; convergence en résolution et pas de temps ; connectivité/percolation sous le voxel ; transport dû à la rotation et aux mouvements ; séparation occupation/industrie/habitation ; contraintes conjointes masse-énergie-vitesse-départs ; risques spatialement corrélés ; ensembles de graines pour estimer la fréquence des vides et l'histoire de régions observatrices indépendantes.

Les scénarios sont des expériences conditionnelles. Une grande fraction inoccupée obtenue avec des hypothèses choisies ne suffit pas à expliquer l'absence de technosignatures : il faudrait encore un modèle d'observabilité et confronter les hypothèses aux contraintes disponibles.
