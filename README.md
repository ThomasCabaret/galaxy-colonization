# GalaxySpread

Un laboratoire local pour explorer la colonisation de la Voie lactée dans le contexte du paradoxe de Fermi : régions jamais visitées, occupation intermittente, extinction, recolonisation et épuisement de ressources.

## Lancer

Double-cliquer sur **`start.bat`**. **`demo.bat`** ouvre la démo enregistrée ; elle peut être recalculée si elle est absente.

```powershell
python -m galaxyspread gui
python -m galaxyspread gui --replay outputs/demo.replay.npz
```

Choisir un scénario, ajuster ses paramètres, puis **Nouvelle simulation** et **Démarrer**. Les changements de paramètres créent une nouvelle expérience ; ils ne modifient pas silencieusement le passé. Glisser dans la vue pour tourner, utiliser la molette pour zoomer jusque dans le volume. Le clic droit ou Maj+glisser déplace le cadrage. Le sélecteur **Galaxie / Terre-Soleil / Origine** permet de changer la cible ou de retrouver la vue d'ensemble. Vues de dessus/tranche, coupe verticale, modes occupation/ressources/visites/densité, épaisseur physique ou grossissement visuel ×4.

**F11**, le bouton **Vue**, ou un double-clic dans le rendu agrandit la vue en plein écran avec les commandes de lecture. **Échap** ou F11 revient à l'interface complète. Les textes sont affichés par une couche Qt séparée du rendu OpenGL.

La grille fine contient **512 × 512 × 64 = 16 777 216 voxels** de **100 pc**, dans une boîte de 51,2 × 51,2 × 6,4 kpc. Les modes rapides conservent ce volume avec une résolution moindre. La galaxie ne remplit pas uniformément la boîte.

**Vert** : occupation actuelle. **Magenta** : extinction/abandon. **Bleu-gris** : régions jamais visitées. Dans une région partiellement visitée, la teinte indique l'état majoritaire parmi les systèmes visités ; son intensité dépend de la fraction déjà visitée. Une petite population active ne masque donc plus une majorité de systèmes abandonnés. Les pourcentages sont pondérés par le nombre de systèmes exploitables, et non par le volume vide entre les étoiles.

Le sélecteur au-dessus des courbes propose l'occupation globale, la **distance de la colonie la plus proche de la Terre**, et la **densité dans une sphère de 100 a.l. de diamètre**. La distance est une bande de valeurs possibles à la résolution des voxels, pas une position stellaire précise. Le voisinage de 100 a.l. étant plus petit qu'un voxel, sa densité et son nombre de colonies sont des estimations sous l'hypothèse de répartition uniforme dans chaque voxel. Ces métriques sont calculées sur la grille de simulation et conservées dans les nouveaux replays. Les anciens replays restent lisibles ; leurs courbes terrestres absentes sont signalées. `demo.bat` et le bouton Démo préfèrent la démo actualisée `outputs/demo-earth.replay.npz` lorsqu'elle est présente.

## Installation

Cette version utilise Python 3.11/3.12, NumPy, Numba CUDA, PySide6 et ModernGL. Elle nécessite un GPU NVIDIA avec pilote et toolkit CUDA compatibles, et OpenGL 3.3 pour l'affichage. Elle a été exécutée sur la RTX 4060 Laptop 8 Go de cette machine ; les bibliothèques et le toolkit y étaient déjà présents. Il n'y a pas encore de moteur CPU de secours.

Sur une autre installation disposant déjà de CUDA :

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]"
```

Les lanceurs utilisent `.venv` si elle existe. Aucun compte, serveur web, service externe ni catalogue stellaire volumineux n'est nécessaire à l'exécution.

## Enregistrer et reprendre

- **Replay** : enregistrement visuel réduit, transportable, avec les statistiques calculées sur toute la grille. Déplacer la barre temporelle pour explorer le passé. **Direct** retourne au calcul courant ; un replay ouvert depuis un fichier ne peut pas être transformé en état complet.
- **Checkpoint** : état complet du moteur et graine/numéro de pas pour reprendre exactement, sur le même environnement de calcul. Mettre en pause et revenir au direct avant de l'enregistrer.
- **Configuration JSON** : paramètres complets exportables, y compris ceux qui ne sont pas exposés dans le panneau. Voir `examples/`.
- L'enregistrement visuel est limité à 96 volumes et s'espace progressivement pour conserver une histoire longue. Les détails d'un système individuel ne sont pas enregistrés ni simulés.

## Exécution sans interface

```powershell
python -m galaxyspread batch --config examples/expansion.json --steps 3000 --output outputs/expansion.replay.npz
python -m galaxyspread batch --demo
python -m galaxyspread batch --steps 100 --output outputs/benchmark.replay.npz
python -m pytest -q
python scripts/compare.py --steps 6000 --seeds 2
```

Chaque batch produit un replay et un rapport JSON avec configuration, matériel, temps et statistiques. La démo est un scénario illustratif à **262 144 voxels**, avec 64 systèmes déjà implantés et une portée de 30 a.l. ; ces choix figurent dans son rapport. Ce n'est pas une prédiction ni le réglage par défaut de la grille fine.

`scripts/compare.py` compare les quatre scénarios à résolution et durée identiques, avec plusieurs graines ; il produit un CSV et un manifeste JSON des configurations. Deux graines servent seulement à un contrôle initial, pas à estimer une probabilité fiable.

## Organisation

`config.py` : contrat de configuration ; `data/milky_way.json` : profils sourcés ; `kernels.py` : lois locales CUDA ; `engine.py` : moteur indépendant et enregistrements ; `viewer.py` / `volume.glsl` : rendu ; `ui.py` : commandes et affichage. Le calcul est dans un thread dédié ; le rendu peut utiliser le GPU graphique intégré pendant que CUDA utilise la RTX.

Les hypothèses, équations et limites sont décrites dans [docs/MODEL.md](docs/MODEL.md). L'état du projet et les prochains travaux figurent dans [PROJECT_STATE.md](PROJECT_STATE.md).

La [critique du modèle](docs/MODEL_REVIEW.md) documente les biais numériques et les hypothèses prioritaires à revoir. La [bibliothèque de recherche](research/README.md) conserve les références, les hashes des articles téléchargés localement et les diagnostics reproductibles. Le cache PDF est exclu de Git.

**Le prototype permet d'explorer des mécanismes conditionnels. Une portion vide aujourd'hui ne signifie pas qu'elle n'a jamais été visitée. La calibration entre étoiles individuelles et voxels reste à faire avant toute conclusion quantitative sur le paradoxe de Fermi.**
