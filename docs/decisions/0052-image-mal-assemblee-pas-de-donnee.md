# 0052 — Une image mal assemblée donne « pas de donnée », pas un chiffre

- **Date :** 2026-12-16
- **Statut :** Appliquée par l'agent sur l'accord de Romuald (« Oui, fais-le »), seuil à valider
- **Décideurs :** Romuald
- **Suite de :** [0051](0051-source-pleine-resolution-du-lecteur.md) (défaut de Mont-Blanc vu en direct), principe « une caméra muette donne pas de donnée, jamais zéro » (palier 2)

## Contexte
Le 16/12, l'image du direct de Mont-Blanc montre la scène deux fois : une seconde copie, transparente, environ 34 % de la hauteur plus bas. Les pylônes, les panneaux et les sapins y apparaissent en double ✅ (vu à l'œil). Le service y comptait 0 personne toutes les 5 minutes, et ce 0 ne veut rien dire.

L'agent a proposé de faire passer ce type d'image en « pas de donnée ». Romuald a répondu « Oui, fais-le ».

En cherchant, on trouve **le même défaut dans le jeu de référence** : MTB-40 (16/02/2026, 14 h 55), vu à l'œil ✅. Sa vérité terrain est de 0 personne dans les deux zones, donc il ne change pas les résultats S1 à S5.

## Proposé par l'agent (appliqué)
**Le test.** Une image qui contient une copie d'elle-même, décalée de d pixels vers le bas, ressemble à elle-même décalée de d. On compare donc les contours verticaux de l'image (pylônes, arbres, panneaux) avec ces mêmes contours décalés vers le bas. On cherche le plus haut pic de ressemblance au-delà de 15 % de la hauteur, et on mesure de combien il dépasse le creux qui le précède.
- Une vraie vue ne remonte jamais : la ressemblance décroît avec le décalage.
- Une vue dédoublée remonte au décalage de la copie.

Le code est dans `flowview/integrity.py`, et la calibration dans `scripts/integrity_calibration.py`, qui se rejoue.

**Mesuré, sans réglage séparé (un seul paramètre) :**

| Images | Nombre | Score |
|---|---|---|
| Propres : 269 du jeu de référence et du jeu de contrôle, et 30 du direct d'Arcabulle et de Grizzly | 299 | **0,105 au plus** (ARP-06) |
| Dédoublées réelles : MTB-40 et le direct de Mont-Blanc | 2 | **0,147** et **0,202** |

**Le seuil est fixé à 0,12**, entre les deux groupes. Avec ce seuil, **aucune image propre n'est rejetée** (0 sur 299).

**Sensibilité, sur des doublages artificiels.** On ajoute à chacune des 269 images propres une copie d'elle-même, décalée de 20 à 50 % de la hauteur :

| Force de la copie | Images détectées |
|---|---|
| 50 % | 268 / 269 |
| 35 % | 262 / 269 |
| 20 %, presque invisible | 147 / 269 |

**Dans le service** (`app/service.py`) :
- Une image rejetée est enregistrée en « pas de donnée », avec une raison en clair et le score.
- L'image est gardée 24 h, comme preuve ; la fiche 0046 s'applique.
- Le tableau de bord affiche « ? », la raison, et « non comptée » sous l'image.

Le test coûte environ 0,2 s par image. Il est couvert par un test automatique.

**Vérifié en direct le 16/12 à 17 h 06 :** l'image de Mont-Blanc est rejetée (score 0,20, copie 34 % plus bas). Arcabulle et Grizzly sont toujours comptés.

## Options écartées
- **Retirer Mont-Blanc du service :** la caméra peut redevenir bonne, et ce test protège aussi les deux autres.
- **Un seuil réglé caméra par caméra :** il n'y a que 2 exemples réels du défaut, trop peu pour régler plus d'un paramètre.

## Limites et suite
- **Deux exemples réels seulement.** Le seuil repose surtout sur les 299 images propres et les doublages artificiels. Un doublage très pâle (copie à 20 %) passe une fois sur deux.
- **Seul ce défaut est détecté.** Une image figée, coupée ou noire n'est pas reconnue.
- **Image figée, vue en route :** l'image du direct de Mont-Blanc est identique sur 24 mesures, environ 2 heures. Grizzly renvoie la même image jusqu'à 8 fois de suite, et le service la recompte à chaque fois. Ces points répétés pèsent plus que les autres dans la normale. À traiter : ne compter une image qu'une fois, comme pour la source du lecteur (fiche 0051).

## Correction du 16/12 : la hauteur de travail est bornée
La revue de sécurité automatique a signalé un risque : une image très haute et très étroite (par exemple 10 × 100 000 px), une fois mise à 1 200 px de large, ferait des millions de lignes. Le test tournerait alors des minutes, ou épuiserait la mémoire, et bloquerait les mesures.

L'image est maintenant réduite pour tenir dans 1 200 × 400 px. Les panoramas, qui sont larges, ne changent presque pas. Seules les images d'Arpette, moins larges, sont un peu plus réduites.

Mesures refaites :
- image propre la plus haute : 0,105 au lieu de 0,104 ;
- doublages artificiels à 20 % : 147/269 détectés au lieu de 149 ;
- le reste est identique.

Un test vérifie qu'une image de 10 × 100 000 px est traitée en moins de 2 s. Les 88 tests passent.

## Correction du 17/12 : la copie est cherchée entre 15 et 55 % de la hauteur (application par l'agent)
**Constat.** La reprise de l'historique (fiche 0058) a écarté 10 des 99 images d'Arpette comme « mal assemblées », toutes avec un score de 0,12 à 0,14, juste au-dessus du seuil de 0,12. Une image a été regardée à l'œil : celle du 15/12 à 11 h 35, en pleine résolution. Elle est propre ✅ : c'est un panorama à 360° avec le soleil, sans aucune copie. Le pic du test y est à 66 % de la hauteur : la vue d'Arpette répète ses propres lignes de crête plus bas.

**Correction.** Le pic n'est plus cherché qu'entre 15 % et 55 % de la hauteur. Ce plafond ne touche pas aux mesures de cette fiche :
- les vrais dédoublements sont à 34 % (Mont-Blanc en direct) et 36 % (MTB-40) ; MTB-40 reste écartée, avec le même score de 0,147 ✅ ;
- la sensibilité a été mesurée sur des copies placées entre 20 et 50 % ;
- un plafond ne peut que baisser le score d'une image propre : le maximum de 0,105 sur les images propres reste valable.

L'image d'Arpette du 15/12 passe de 0,129 à 0,000 ✅. Un test vérifie qu'une copie à 36 % est écartée et qu'une répétition à 66 % ne l'est pas. Les 111 tests passent.

**Limite.** Une vraie copie décalée de plus de 55 % ne serait plus vue. Aucune n'a été observée.
