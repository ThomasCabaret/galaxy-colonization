# Littérature et critique du modèle

La 0.3 ajoute une [référence individuelle configurable](../docs/GENERAL_MODEL.md) et ses [campagnes discrètes](../docs/STELLAR_BENCHMARKS.md) : [JSON](stellar-benchmarks-0.3.json), [CSV](stellar-benchmarks-0.3.csv), [figure](figures/stellar-benchmarks-0.3.png). Les graphes statiques sont comparés à un algorithme indépendant ; les mondes mobiles sont confrontés à un protocole local sélectionné de 2019, avec limites de réplication explicites.

La première [campagne de comparaison publiée](../docs/LITERATURE_BENCHMARKS.md) comprend 54 calculs homogènes avec le moteur CUDA : [JSON](literature-benchmark-2019.json), [CSV](literature-benchmark-2019.csv), [figure](figures/literature-equilibria-2019.png). Elle reproduit une loi d'équilibre au taux apparié et mesure l'écart de la règle native. Elle ne reproduit pas les simulations d'étoiles mobiles ou de probabilités de visite terrestre.

La refonte 0.2 est décrite dans [docs/NUMERICS.md](../docs/NUMERICS.md). Ses références mathématiques complémentaires sont dans [numerical-references.json](numerical-references.json) ; ses résultats et échecs de convergence dans [numerics-0.2.json](numerics-0.2.json). Les références ci-dessous concernent l'audit historique 0.1.

La bibliothèque comprend maintenant **18 références et 15 PDF locaux, environ 20,1 Mo**. Leng et al., Vergni et al., Méndez et al. et Hivert complètent les téléchargements de l'audit initial. Les autres références restent retrouvables par leurs liens et DOI ; les erreurs de récupération sont conservées dans le manifeste.

Revue ciblée du 30 novembre 2026, sur le modèle au commit `170f739`. L'objectif est de distinguer paramètres astronomiques contraints, hypothèses de civilisation et effets de discrétisation. Il ne s'agit pas d'une revue systématique exhaustive ni d'une validation du modèle.

- [Critique et priorités](../docs/MODEL_REVIEW.md) : conclusions, réglages et critères proposés avant la prochaine refonte.
- [Résultats des diagnostics](audit-results.json) : expériences CUDA et limites analytiques, explicitement distinguées.
- [Bibliographie](references.json) : auteurs, statut, DOI/arXiv, liens PDF et usage prévu de chaque source.
- [Téléchargements](downloads.json) : statut réel, emplacement local, taille et SHA-256.

Les PDF sont conservés **localement** dans `research/papers/`, exclu de Git. Les références et les diagnostics sont versionnés. Au moment de la revue, 11 PDF ont été récupérés, pour environ 16,6 Mo. La note Wright et al. (2021) reste référencée par son DOI ; le serveur de l'éditeur a refusé le téléchargement automatique. Aucun contournement n'est nécessaire pour poursuivre la revue.

## Reproduire

```powershell
python scripts/fetch_papers.py --as-of 2026-11-30
python scripts/validate_numerics.py --benchmark
# Audit historique : exécuter scripts/audit_model.py au commit 185d27d.
```

Le téléchargement est plafonné à 15 Mo par article et 50 Mo au total. Il vérifie l'en-tête PDF, conserve les erreurs pour les documents inaccessibles et ne remplace pas les références absentes par des résumés secondaires. Certaines URL arXiv non versionnées correspondent à la version accessible à la date d'acquisition ; les hashes identifient les exemplaires conservés.

Les diagnostics GPU utilisent de petits cas synthétiques. Ils n'écrivent pas dans les configurations, le moteur ou les lois de simulation. Le diagnostic associé à la démo utilise son rapport JSON lorsqu'il existe localement ; les autres expériences se reproduisent sans les volumes de la démo. Les fichiers de production sont identifiés par leur hash dans le rapport.

## Rôle des sources

| Référence | Apport à cette revue | Limite à respecter |
|---|---|---|
| McMillan 2017 | Densité de masse et rotation galactique | Pas une carte de ressources ou de systèmes colonisables |
| Carroll-Nellenback et al. 2019 | Propagation, rencontres, recolonisation, occupation partielle, horizons de traces | Ses exemples de sondes ne sont pas des capacités observées |
| Wright et al. 2021 | Simulation avec mouvements stellaires | Référence conservée ; paramètres détaillés non utilisés faute d'accès à la note |
| Haqq-Misra & Fauchez 2022 | Sélection de types stellaires et rencontres rapprochées | Les fractions K/M ne mesurent pas une probabilité universelle de colonisation |
| Landis, rapport NASA 1993 | Connectivité et sites qui n'essaiment pas | Un seuil de réseau cubique ne se transfère pas à un graphe stellaire quelconque |
| Haqq-Misra & Baum 2009 | Hypothèse de durabilité limitée | Ne fournit pas nos durées d'épuisement en Ma |
| Wright et al. 2014 | Contrepoint : croissance locale limitée et expansion peuvent coexister | Ne prouve pas que toute civilisation s'étend |
| Reylé et al. 2021 / 2023 | Recensement local versionné et distinction objets/systèmes | Ne garantit pas l'exhaustivité dans toute la Voie lactée |
| Roudenko & Pierre-Boyer 2026, prépublication 2024 | Modèle alternatif population/environnement/technologie | Ses coefficients illustratifs ne calibrent pas nos paramètres physiques |
| Sandberg, Drexler & Ord 2018 | Incertitude et limites des estimations ponctuelles | La revue n'adopte pas toutes leurs hypothèses ni leurs conclusions |
| Tsumura 2026 | Distinguer abondance, contact et réseau | Modèle de communication ; ses liens à vitesse de la lumière ne décrivent pas des trajets matériels |
