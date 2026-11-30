# GalaxySpread

Un laboratoire local pour explorer la colonisation de la Voie lactée et les mécanismes du paradoxe de Fermi : propagation, ressources, perte d'occupation productive et recolonisation.

**Version 0.3 : familles de modèles sur un socle commun.** Un moteur à événements simule les systèmes stellaires individuels : mouvement, interceptions, réservations, maturation, extinction, recolonisation, colonies sédentaires, préférences de types et budgets de ressources. Les profils mobiles, de percolation et sélectifs partagent la même dynamique configurable. Sa grille sert uniquement au rendu ; la taille des cellules et la cadence d'affichage n'affectent pas la physique. Voir [le modèle général et ses contrats](docs/GENERAL_MODEL.md).

Le moteur moyen CUDA 0.2 est conservé comme seconde représentation. Ses équilibres homogènes et ses fronts finement résolus ont été vérifiés. **Le front galactique grossier reste sous-résolu** pour des petits sauts ; le nouveau moteur local ne résout pas encore ce problème micro/macro. Les rapports de la 0.2 restent des baselines historiques identifiées par leurs hashes : [numérique](docs/NUMERICS.md), [54 comparaisons homogènes](docs/LITERATURE_BENCHMARKS.md).

La 0.3 ajoute des comparaisons discrètes indépendantes et une campagne locale de type Carroll 2019. Les protocoles effectivement couverts, résultats et limites sont dans [STELLAR_BENCHMARKS.md](docs/STELLAR_BENCHMARKS.md). Une réplication générale des figures publiées et la calibration galactique restent à faire.

## Lancer

Double-cliquer sur **`start.bat`**, ou :

```powershell
python -m galaxyspread gui
python -m galaxyspread gui --profile carroll_2019_local
python -m galaxyspread gui --profile static_percolation
python -m galaxyspread gui --profile selective_k
python -m galaxyspread gui --config examples/local-resolved.json
```

L'interface démarre sur **10 000 systèmes viables mobiles**, dans une boîte locale périodique. Le sélecteur de familles change de profil ; importer un JSON permet aussi d'accéder aux options avancées. Les réglages s'appliquent à une nouvelle expérience. Les mondes individuels sont synthétiques, à densité locale spécifiée, sans catalogue volumineux.

Le bouton **Laboratoire local · maille 0,5 pc** ouvre la représentation moyenne : fenêtre de 64 pc autour du Soleil, densité galactique et **2 097 152 cellules**. Elle représente les sauts de 10 a.l. par plusieurs voxels. Ses frontières ouvertes limitent la durée utile.

La grille galactique historique contient **512×512×64 = 16 777 216 voxels** de 100 pc, dans une boîte de 51,2×51,2×6,4 kpc. La sélection très fine à 50 pc contient 134 millions de voxels et exige beaucoup plus de mémoire GPU ; elle ne suffit pas à résoudre directement des sauts de 3 pc. Un contrôle mémoire précède l'allocation.

## Vue et métriques

- Glisser pour tourner ; molette pour zoomer jusque dans le volume ; clic droit ou Maj+glisser pour déplacer le cadrage. **Galaxie / Terre-Soleil / Origine** choisit la cible. Vues de dessus/tranche, coupe Z et épaisseur visuelle ×4.
- **F11**, bouton Vue ou double-clic : rendu agrandi avec commandes de lecture ; **Échap** : retour. Les annotations sont des widgets Qt séparés de l'OpenGL. L'alerte de sous-résolution reste visible en mode agrandi.
- **Vert** : habité dans le moteur individuel, occupation productive moyenne dans le moteur CUDA ; **magenta** : visité puis abandonné ; **bleu-gris** : jamais visité. Le volume est un histogramme d'affichage pour les systèmes individuels.
- Courbes : occupation globale, distance terrestre au **front de densité attendu**, densité dans une sphère terrestre de 100 a.l. de diamètre. Le front est défini par un seuil physique configurable, jamais utilisé pour annuler la dynamique. Il ne localise pas une colonie individuelle. La bande de distance reflète la taille des cellules ; le comptage local est une intégration de densité par quadrature.

Avec les étoiles individuelles, les distances terrestres utilisent les positions et les comptages locaux sont entiers, disponibles si toute la sphère est couverte. La courbe **Fermi · absence prolongée** distingue absence d'habitation et absence de contact réussi sur un horizon configurable. Ces fréquences simulées ne sont pas des probabilités conditionnelles pour la Terre. `seed` règle les réalisations et des flux aléatoires séparés rendent l'affichage sans effet sur la simulation.

Les effectifs du moteur moyen restent des espérances ; il ne fournit pas d'histoires démographiques individuelles. Son `resource_seed` règle les ressources, et son ancien `seed` est conservé pour les configurations historiques.

## Calculs et vérification

```powershell
python -m galaxyspread batch --profile carroll_2019_local --steps 100 --output outputs/stars.replay.npz
python scripts/benchmark_stellar.py
python scripts/plot_stellar.py
python -m galaxyspread batch --config examples/local-resolved.json --require-resolved --steps 20 --output outputs/local-resolved.replay.npz
python -m galaxyspread gui --replay outputs/local-resolved.replay.npz
python scripts/validate_numerics.py --benchmark
python scripts/benchmark_literature.py
python scripts/plot_literature.py
python -m pytest -q
python scripts/compare.py --config examples/local-resolved.json --steps 20 --seeds 2
```

Les profils JSON sont dans `examples/carroll_2019_local.json`, `static_percolation.json` et `selective_k.json`. Le moteur individuel traite les événements à leurs dates physiques ; **Pas affiché** règle seulement les sorties. `encounter_check_yr` contrôle la recherche des nouvelles rencontres et doit être raffiné avec les tailles et les graines. Le moteur moyen choisit ses sous-pas ; `solver_tolerance` contrôle leur précision.

`--require-resolved` refuse un batch **moyen** si le saut physique n'est pas représenté par au moins quatre cellules. Le moteur individuel n'a pas cette condition de maille ; elle ne remplace pas ses contrôles de taille et de rencontres. `scripts/compare.py` reste spécifique aux configurations moyennes. Les noms historiques des presets ne garantissent aucun régime.

La 0.2 a été vérifiée sur une RTX 4060 Laptop 8 Go. Le début d'expansion galactique coûte environ 0,9 s par intervalle affiché de 0,01 Ma, avec 19 sous-pas, sur 16,8 millions de cellules. Ce coût augmente quand davantage de cellules émettent. Les anciens 60 ms/pas correspondaient à un autre modèle.

## Fichiers et anciens résultats

- **Replay** : volumes réduits, statistiques calculées sur la grille entière et historique ; enregistrement borné à 96 volumes avec espacement progressif. La barre temporelle parcourt le passé.
- **Checkpoint** : état complet, horloge interne et historique des missions pour reprendre le calcul. Mettre en pause et revenir au direct avant l'enregistrement. Les checkpoints 0.1 sont incompatibles avec la 0.2.
- **JSON** : configuration complète importable/exportable, y compris les paramètres absents du panneau. Le bouton local fonctionne aussi depuis un paquet Python installé.

Les replays 0.1 restent consultables et affichent leur statut historique. Leur ancienne distance désignait un encadrement de la colonie la plus proche, avec positions sous-voxel inconnues. Leurs pourcentages ne valident pas la 0.2. `demo.bat` et le bouton Démo donnent toujours accès à ces anciennes démos locales lorsqu'elles existent.

Les sorties volumineuses, checkpoints et PDF restent dans `outputs/` et `research/papers/`, exclus de Git. Les rapports légers, références et hashes sont versionnés.

## Installation et organisation

Python 3.11/3.12, NumPy, SciPy, Numba, PySide6, ModernGL. Le moteur individuel tourne sur **CPU**, avec index cKDTree et interceptions compilées ; son batch n'exige pas de GPU NVIDIA. Le moteur moyen exige CUDA. L'interface utilise OpenGL 3.3. Aucun catalogue volumineux ni service externe à l'exécution.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]"
# Pour générer aussi les figures des comparaisons scientifiques :
.\.venv\Scripts\python -m pip install -e ".[dev,research]"
```

Les lanceurs préfèrent `.venv` si elle existe. Les deux moteurs calculent dans un thread indépendant du rendu Qt/OpenGL.

`scenarios.py` : frontière commune des moteurs ; `stellar/` : configuration, monde, interceptions, événements et profils individuels ; `config.py` : configuration moyenne ; `data/milky_way.json` : profils sourcés ; `kernels.py`, `dispersal.py`, `renewal.py` : calcul moyen CUDA ; `engine.py` : moteur moyen et enregistrements communs ; `viewer.py` / `volume.glsl` : rendu ; `ui.py` : interface.

Voir [le modèle et ses limites](docs/MODEL.md), [la vérification numérique](docs/NUMERICS.md), [l'audit historique](docs/MODEL_REVIEW.md), [la bibliothèque scientifique](research/README.md) et [l'état du projet](PROJECT_STATE.md).
