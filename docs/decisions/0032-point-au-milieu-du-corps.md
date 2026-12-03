# 0032 — Le point se pose au milieu du corps ; la zone se décide aux pieds

- **Date :** 2026-12-03
- **Statut :** Acceptée
- **Décideurs :** Romuald, sur recommandation de l'agent
- **Précise :** [0028](0028-zones-de-comptage-et-points.md) (comptage par points)

## Contexte
La pré-annotation posait chaque point **aux pieds** (bas du cadre détecté), pour décider de la zone d'après l'endroit où se tient la personne. Ce choix était de l'agent. Sur un skieur, ce point tombe sur les skis. En corrigeant ARC-08, Romuald a eu l'impression que le modèle « pointait les skis ».

La mesure dit autre chose. Romuald a supprimé 52 points du modèle sur 192. Parmi eux, **50 étaient des personnes qu'il avait déjà pointées sur le corps**, entre 13 et 130 px plus haut, et que l'appariement automatique n'avait pas reconnues. Seuls 2 points étaient de fausses détections.

## Décision (Romuald : « au corps »)
- **Le point d'une personne se pose au milieu du corps**, à l'endroit où un annotateur clique naturellement. Cela vaut pour les points du modèle (centre du cadre) comme pour ceux ajoutés à la main.
- **Les 22 images non corrigées sont pré-annotées à nouveau** avec ce placement, et ARC-03 aussi : ses 69 cadres à la main sont ramenés au centre. ARC-08, déjà corrigée, ne change pas.

## Proposé par l'agent (accepté avec la recommandation)
- **La zone se décide toujours aux pieds.** Pour un point du modèle, les pieds viennent du cadre, gardé dans `A_pistes_preannotation_v2.json` (`foot_x`, `foot_y`, `box`). Pour un point ajouté à la main, sans cadre, les pieds sont estimés : le point du corps, plus la moitié de la hauteur médiane des cadres voisins. Sans cela, une personne debout sur une piste fine pourrait tomber hors de la zone.
- **Appariement entre comptage à la main et modèle** (ARC-03) : un point à la main absorbe au plus un point du modèle situé à moins de 60 % de la hauteur de son cadre (et au moins 20 px).

## Conséquences
- `flowview.preannotate` produit le point au corps, les pieds et le cadre (fonction `body_and_feet`, testée).
- La vérité terrain devra porter les deux points, corps et pieds, ou savoir recalculer les pieds. C'est à prévoir dans `ground_truth.csv`.
- La pré-annotation précédente, aux pieds, est gardée pour mémoire (`A_pistes_preannotation_pieds.json`, hors Git).
