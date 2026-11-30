# GalaxySpread — état du projet

Date : 30 novembre 2026.

## Intention

Explorer visuellement le paradoxe de Fermi : quelle fraction reste inoccupée, quels vides sont persistants ou transitoires, et comment extinction/recolonisation/ressources changent ces comportements. Conserver un moteur local rapide et modifiable, avec provenance des données et distinction entre observation et hypothèse.

## Livré dans la première version

- Application native Qt avec volume 3D, vues de dessus/tranche, coupe, navigation orbitale, couches et courbes.
- Calcul CUDA sur RTX ; grille fine 16 777 216 voxels, modes plus petits pour itérer.
- Profils compacts de McMillan ; intégration verticale ; distinction masse/systèmes/capacité.
- Occupation stochastique, délais de relais, portée, maturation agrégée, extinction et recolonisation, stocks et récupération.
- Fractions actuellement occupées et déjà visitées ; mesure dans le voisinage solaire distinct de l'origine.
- Configurations JSON, presets, ligne de commande batch, replays visuels bornés et checkpoints complets.
- Tests des invariants et de la continuation, benchmark et démonstration locale.

## Limites et priorités

1. **Calibration scientifique** : comparer les patches à des petits volumes de systèmes explicites ; mesurer les biais du mélange local et de la grille à six voisins. La résolution et le pas influencent encore les fronts et les probabilités de survie.
2. **Ensembles statistiques** : campagnes de graines, cartes des régimes, durée des vides et probabilités pour des observateurs indépendants. Les scénarios nommés ne garantissent pas leur résultat pour toute graine.
3. **Dynamique stellaire** : la dispersion intervient dans les rencontres, mais pas encore de transport orbital ou de cisaillement galactique.
4. **Contraintes physiques conjointes** : relier la charge, la puissance, la vitesse, la production et le recyclage ; distinguer habitat et capacité industrielle.
5. **UX/performance** : moteur de secours CPU, packaging autonome, compression vidéo éventuelle, zoom sur une région et sélection d'un voxel.
6. **Fermi/observations** : ajouter un modèle de technosignatures et d'observabilité avant toute inférence sur notre absence de détection.

Le moteur CUDA, la configuration, les enregistrements et le rendu sont séparés pour permettre ces remplacements. Voir `docs/MODEL.md` pour les équations et les hypothèses exactes. Les mesures de performance et scénarios exécutés se trouvent dans `outputs/`.

## Vérifications réalisées

- **10 tests passent** : configuration, états absorbants, causalité, frontières, extinction/visites, recolonisation, bornes, parents à courte durée de vie, checkpoints/replays et conservation d'une configuration personnalisée dans l'interface.
- Interface ouverte et inspectée : volume, repères Soleil/origine, lecture temporelle du replay et affichage des statistiques. Le rendu OpenGL et le calcul CUDA sont indépendants.
- Paquet Python wheel construit avec le shader et les paramètres de galaxie inclus ; le lancement depuis le dossier ne nécessite pas son installation.
- Benchmark final sur **16 777 216 voxels**, RTX 4060 Laptop : **59,8 ms de calcul médian par pas**, 60,2 ms au 95e percentile, après compilation. Le batch avec lectures GPU et captures prend environ 94 ms/pas sur 100 pas. Ces chiffres portent sur un début d'expansion, pas sur tous les états possibles de la galaxie. Rapport : `outputs/benchmark-full.replay.json`.
- Démo de **300 Ma**, résolution 400 pc / 262 144 voxels, graine 42, 64 systèmes initiaux : **22,35 % actuellement occupés**, **72,95 % déjà visités**, soit **77,65 % inoccupés**. C'est un résultat conditionnel du prototype, pas une estimation observationnelle. Replay : `outputs/demo.replay.npz`.
- Quatre scénarios comparés sur deux graines et 300 Ma : expansion durable proche de 99 % ; occupation intermittente proche de 29–31 % malgré environ 94 % de visites passées ; archipel dépendant fortement de l'emplacement des ressources ; extinction complète dans le scénario de courte durée de vie. Les deux graines ne permettent pas d'estimer une fréquence fiable. Données et configurations exactes : `outputs/comparison.csv` et `outputs/comparison.json`.

Un biais de départs excessifs pour les parents dont la vie est plus courte qu'un pas a été corrigé par l'intégration de leur temps d'exposition. Les résultats ci-dessus ont été recalculés après cette correction. Les tests de convergence et la calibration à des systèmes individuels restent la prochaine priorité scientifique.

## Retours d'interface et métriques terrestres

- Zoom fortement étendu jusque dans le volume, déplacement du cadrage au clic droit/Maj+glisser, cibles Galaxie/Terre-Soleil/Origine.
- Palette catégorielle symétrique : vert occupé, magenta éteint/abandonné, bleu-gris jamais visité. La présence minoritaire de colonies vivantes ne masque plus l'abandon majoritaire.
- Annotations Qt séparées de l'OpenGL pour éviter le mélange de rendu du texte et du volume.
- Vue agrandie avec F11, bouton ou double-clic ; Échap pour revenir sans recréer le contexte de rendu.
- Nouvelles courbes terrestres : encadrement de la distance au système occupé le plus proche ; densité et comptage attendu dans 100 a.l. de diamètre, avec limites de résolution explicites.
- Nouveaux replays enregistrant les métriques terrestres ; lecture des anciens préservée sans fabriquer de métriques manquantes. Démo actualisée : `outputs/demo-earth.replay.npz`.
- 17 tests passent, dont géométrie solaire CPU/GPU, intégration du voisinage, zoom, palette OpenGL, mode agrandi et compatibilité d'affichage des anciens replays. Les trajectoires et fractions globales de la démo restent identiques à la version précédente.

## Audit scientifique du 30 novembre 2026

Les améliorations d'interface et les métriques terrestres ont été committées et poussées au commit `170f739`. La revue suivante conserve le moteur et les configurations de ce commit pour identifier leurs défauts avant de modifier les lois.

Voir [docs/MODEL_REVIEW.md](docs/MODEL_REVIEW.md), [research/audit-results.json](research/audit-results.json) et [research/references.json](research/references.json). Les PDF accessibles sont conservés localement dans `research/papers/`, exclu de Git : 11 téléchargements, environ 16,6 Mo ; une référence d'éditeur conservée sans PDF.

Priorités nouvelles, appuyées par des diagnostics reproductibles :

1. Le budget de reproduction homogène dépend de la taille du voxel ; sa limite moyenne peut changer de signe avec la résolution.
2. La réaction locale présente un fort biais de pas de temps dans un cas de référence ; le contrôle de déplacement actuel est insuffisant.
3. La limite de dispersion nulle bloque artificiellement des systèmes pourtant connectés.
4. Dans la démo, 24,61 % de la capacité est interdite par `Q=0`, soit 90,99 % de la fraction jamais visitée. Le seuil de stock fixé à 5 % règle fortement le niveau d'occupation restant.

La prochaine étape recommandée est donc de calibrer le socle et de séparer les hypothèses de ressources, avant d'ajouter d'autres effets ou de traiter ces pourcentages comme des contraintes sur le paradoxe de Fermi. Aucun correctif physique ou changement de valeur par défaut n'a été introduit pendant l'audit.
