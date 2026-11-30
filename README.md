# GalaxySpread

Un laboratoire local pour explorer la colonisation de la Voie lactée et les mécanismes du paradoxe de Fermi : propagation, ressources, perte d'occupation productive et recolonisation.

**Version 0.2 : refonte numérique.** Un seul budget de départs, une dispersion en unités physiques et un délai explicite remplacent les relais dépendant du voxel. Le moteur actuel calcule des densités moyennes déterministes. Les tests temporels et les fronts résolus convergent ; les fronts galactiques à 50–400 pc restent sous-résolus pour des sauts de quelques parsecs et sont signalés comme exploratoires. Les résultats, y compris les échecs, figurent dans [docs/NUMERICS.md](docs/NUMERICS.md). Les valeurs physiques ne sont pas encore recalibrées.

**Comparaison publiée :** une campagne de 54 calculs retrouve les équilibres homogènes de Carroll-Nellenback et al. lorsque le taux effectif est apparié. Les mêmes entrées physiques avec notre règle native donnent parfois des résultats très différents. Cela ne reproduit pas encore leurs simulations d'étoiles, d'amas et de visites terrestres. Voir [le périmètre quantitatif et les résultats](docs/LITERATURE_BENCHMARKS.md).

## Lancer

Double-cliquer sur **`start.bat`**, ou :

```powershell
python -m galaxyspread gui
python -m galaxyspread gui --config examples/local-resolved.json
```

Le bouton **Laboratoire local · maille 0,5 pc** crée une fenêtre de 64 pc autour du Soleil, avec les mêmes données de densité galactique et **2 097 152 cellules**. Elle représente les sauts de 10 a.l. par plusieurs voxels. Ses frontières ouvertes limitent la durée utile. Les réglages ci-dessous s'appliquent à une nouvelle expérience ; ils ne modifient pas le passé.

La grille galactique historique contient **512×512×64 = 16 777 216 voxels** de 100 pc, dans une boîte de 51,2×51,2×6,4 kpc. La sélection très fine à 50 pc contient 134 millions de voxels et exige beaucoup plus de mémoire GPU ; elle ne suffit pas à résoudre directement des sauts de 3 pc. Un contrôle mémoire précède l'allocation.

## Vue et métriques

- Glisser pour tourner ; molette pour zoomer jusque dans le volume ; clic droit ou Maj+glisser pour déplacer le cadrage. **Galaxie / Terre-Soleil / Origine** choisit la cible. Vues de dessus/tranche, coupe Z et épaisseur visuelle ×4.
- **F11**, bouton Vue ou double-clic : rendu agrandi avec commandes de lecture ; **Échap** : retour. Les annotations sont des widgets Qt séparés de l'OpenGL. L'alerte de sous-résolution reste visible en mode agrandi.
- **Vert** : occupation productive moyenne ; **magenta** : fraction visitée devenue inactive ; **bleu-gris** : fraction jamais productive. La teinte indique l'état majoritaire parmi les systèmes déjà productifs. Le premier plan inoccupé reste transparent pour inspecter les fenêtres locales.
- Courbes : occupation globale, distance terrestre au **front de densité attendu**, densité dans une sphère terrestre de 100 a.l. de diamètre. Le front est défini par un seuil physique configurable, jamais utilisé pour annuler la dynamique. Il ne localise pas une colonie individuelle. La bande de distance reflète la taille des cellules ; le comptage local est une intégration de densité par quadrature.

Les effectifs 0.2 sont des espérances de champ moyen : ce moteur ne fournit pas de probabilité d'extinction d'un fondateur ou de visite individuelle de la Terre. `resource_seed` règle les ressources ; l'ancien `seed` est conservé pour la lecture des configurations historiques.

## Calculs et vérification

```powershell
python -m galaxyspread batch --config examples/local-resolved.json --require-resolved --steps 20 --output outputs/local-resolved.replay.npz
python -m galaxyspread gui --replay outputs/local-resolved.replay.npz
python scripts/validate_numerics.py --benchmark
python scripts/benchmark_literature.py
python scripts/plot_literature.py
python -m pytest -q
python scripts/compare.py --config examples/local-resolved.json --steps 20 --seeds 2
```

Le replay local couvre 100 000 ans. **Pas affiché** règle l'intervalle de sortie ; le solveur choisit automatiquement ses sous-pas selon les taux physiques et le délai. `solver_tolerance` permet d'en vérifier la convergence.

`--require-resolved` refuse un batch si le saut physique n'est pas représenté par au moins quatre cellules. C'est un premier filtre, pas une preuve universelle de précision. Le script de comparaison refuse les mailles grossières sauf `--allow-underresolved` explicite ; ses graines changent la géographie, pas la démographie. Les noms historiques des presets ne garantissent aucun régime dans le nouveau modèle.

La 0.2 a été vérifiée sur une RTX 4060 Laptop 8 Go. Le début d'expansion galactique coûte environ 0,9 s par intervalle affiché de 0,01 Ma, avec 19 sous-pas, sur 16,8 millions de cellules. Ce coût augmente quand davantage de cellules émettent. Les anciens 60 ms/pas correspondaient à un autre modèle.

## Fichiers et anciens résultats

- **Replay** : volumes réduits, statistiques calculées sur la grille entière et historique ; enregistrement borné à 96 volumes avec espacement progressif. La barre temporelle parcourt le passé.
- **Checkpoint** : état complet, horloge interne et historique des missions pour reprendre le calcul. Mettre en pause et revenir au direct avant l'enregistrement. Les checkpoints 0.1 sont incompatibles avec la 0.2.
- **JSON** : configuration complète importable/exportable, y compris les paramètres absents du panneau. Le bouton local fonctionne aussi depuis un paquet Python installé.

Les replays 0.1 restent consultables et affichent leur statut historique. Leur ancienne distance désignait un encadrement de la colonie la plus proche, avec positions sous-voxel inconnues. Leurs pourcentages ne valident pas la 0.2. `demo.bat` et le bouton Démo donnent toujours accès à ces anciennes démos locales lorsqu'elles existent.

Les sorties volumineuses, checkpoints et PDF restent dans `outputs/` et `research/papers/`, exclus de Git. Les rapports légers, références et hashes sont versionnés.

## Installation et organisation

Python 3.11/3.12, NumPy, Numba CUDA, PySide6, ModernGL ; GPU NVIDIA avec pilote/toolkit compatibles et OpenGL 3.3. Aucun catalogue volumineux ni service externe à l'exécution. Pas encore de moteur CPU de secours.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]"
# Pour générer aussi les figures des comparaisons scientifiques :
.\.venv\Scripts\python -m pip install -e ".[dev,research]"
```

Les lanceurs préfèrent `.venv` si elle existe. Le calcul CUDA est dans un thread indépendant du rendu Qt/OpenGL.

`config.py` : configuration ; `data/milky_way.json` : profils sourcés ; `kernels.py` : initialisation/réductions ; `dispersal.py` : noyaux et contrôle temporel ; `renewal.py` : flux et renouvellement CUDA ; `validation.py` : références synthétiques ; `engine.py` : moteur/enregistrements ; `viewer.py` / `volume.glsl` : rendu ; `ui.py` : interface.

Voir [le modèle et ses limites](docs/MODEL.md), [la vérification numérique](docs/NUMERICS.md), [l'audit historique](docs/MODEL_REVIEW.md), [la bibliothèque scientifique](research/README.md) et [l'état du projet](PROJECT_STATE.md).
