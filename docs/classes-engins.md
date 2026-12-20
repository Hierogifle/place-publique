# Modèle à 3 classes : personne, dameuse, motoneige

*19/12/2026. Notes clés : ce qu'on a trouvé dans l'archive des webcams (saison 2025-2026), et ce que ces images ne permettent pas. ✅ = vérifié à l'œil, 🔎 = supposé.*

## Pourquoi ces classes
- **Dameuse et motoneige ne sont pas dans COCO**, le jeu de données sur lequel notre modèle a été entraîné. C'est la classe manquante que l'énoncé demande pour justifier un réentraînement.
- **Elles ont un sens pour la station** : un engin sur une piste ouverte est un risque pour les skieurs.

## Ce qu'on a trouvé dans l'archive ✅
| Classe | Vues | Jours | Caméras |
|---|---|---|---|
| Dameuse | 80 | 39 | 5 : SnowPark 61, Arpette 7, Arcabulle 5, Grizzly 4, Aiguille Rouge 3 |
| Motoneige (19/12 à midi) | 94 | 46 | 3 : SnowPark 85, Grizzly 7, Arpette 2 |

La recherche s'est terminée le 19/12 sur les 1 758 images. Ses dernières pistes montrent surtout la même motoneige garée au pied de SnowPark : elles ne sont pas ajoutées au tableau.

Non gardés : le traîneau de secours (une dizaine de jours), la mini-pelle et la fraise à neige (toujours les mêmes machines).

## Ce qu'on garde pour le modèle ✅
- **Dameuse : 76 rectangles.** Écartées : celles où l'on ne voit que l'éblouissement des phares. Ajoutées : 6 repérées pendant les contrôles.
- **Motoneige : 25 rectangles** (23 des 94 vues du tableau, et 2 trouvées à la fin) (décision de Romuald, 19/12 : enlever les vues trop coupées et ne pas laisser un seul endroit dominer). 16 sont prises ailleurs qu'au pied de SnowPark, 9 à cet endroit (machine presque entière, une par jour, sauf le 23/04 : deux positions différentes).
- **Photos publiques : 344 motoneiges dans 200 photos** d'Open Images (Google), rectangles fournis par le jeu et revus à l'œil. Photos sous licence CC BY 2.0, auteurs dans `data/discovery/openimages/credits.json` (hors Git). **Entraînement seulement.**
- **Personnes** : toutes celles qui sont visibles autour des engins (62), conducteurs compris. Une zone que personne ne peut trancher est peinte en gris : elle n'apprend rien au modèle.
- **60 vues sans engin aux mêmes endroits** (54 gardées), pour que le modèle n'apprenne pas le lieu.

| Partie | Jours | Dameuses | Motoneiges (ailleurs + pied de SnowPark) |
|---|---|---|---|
| Entraînement | 37 | 39 | 8 + 5, plus les 344 publiques |
| Validation | 13 | 14 | 3 + 1 |
| Test | 24 | 23 | 5 + 3 |

Un même jour n'est jamais dans deux parties, pour les images d'engins. Avec les images du jeu « personnes », une seule exception : Arcabulle, le 04/04/2026, est en validation d'un côté et en test de l'autre. Aucune image d'entraînement ne partage sa caméra et son jour avec le test. Validation et test ne contiennent que **nos** webcams.

**Images du jeu « personnes » vérifiées ✅ :** une machine sans rectangle apprendrait au modèle à l'ignorer. Les 131 images d'entraînement et de validation ont donc été passées à la recherche, puis triées à l'œil : une motoneige s'y trouvait (Grizzly, 06/01/2026 à 9 h 20), elle est maintenant étiquetée. Les 109 images de test ont été passées à la même recherche avant le jugement : deux motoneiges, dont une déjà dans le jeu d'engins (même photo, Grizzly, 12/03/2026) et une presque hors cadre (Grizzly, 25/12/2025), non comptée.

## Limites à connaître
1. **Motoneige : 8 exemples seulement pour le test.** Classe gardée en connaissance de cause (décision de Romuald, 20/12 : aucune fausse alerte, et elle n'apparaît que lorsqu'elle est vue). Une de plus ou de moins change le score de 12 points : on donne le compte (« 3 sur 8 »), pas un pourcentage seul.
2. **Les photos publiques ne ressemblent pas à nos webcams** : engins proches, vus de côté. On les réduit pour s'en rapprocher, mais l'écart reste.
3. **Une vue n'est pas un engin.** Ce sont souvent les mêmes machines, et le panorama peut montrer la même plusieurs fois (la dameuse rouge d'Arpette, 3 fois le 22/04/2026).
4. **SnowPark domine** pour les deux classes : le résultat se mesure aussi caméra par caméra.
5. **Dameuse : beaucoup d'images à l'aube**, à contre-jour ou phares allumés.
6. **Une seule saison**, dans une seule station.
7. **Rectangles tracés et contrôlés par l'agent**, pas encore relus par une deuxième personne.

## Ce qui motive aussi ces classes ✅
Le modèle « personnes » actuel prend des sièges de motoneige, des cabines de dameuse et un poteau pour des gens (vu sur ces images). Lui apprendre ces engins doit aussi enlever de fausses personnes ; à mesurer.

## Règles pour la mesure
- **Mesurer chaque classe séparément**, et vérifier que le comptage des personnes ne se dégrade pas.
- **Un seul jugement sur le test**, à la fin, pour les 3 classes ensemble (décision de Romuald, 19/12 : pas de jugement séparé du modèle « personnes », qui serait à refaire).

## Entraînement ✅
15 passages sur les images, mêmes réglages que le modèle « personnes » (trouvés par Optuna), 1 h 10 sur la carte graphique. Sur les tuiles de validation « personnes », même calcul pour les trois :

| Modèle | mAP50-95 des personnes |
|---|---|
| YOLO26s d'origine (COCO) | 0,676 |
| Réentraîné, personnes seules | 0,745 |
| **Réentraîné, 3 classes** | **0,740** |

Ajouter les engins ne coûte presque rien sur les personnes.

## Jugement des engins sur le test ✅
Protocole fixé avant d'ouvrir le test (`flowview/engine_eval.py`) : panoramas entiers, un engin est trouvé si le rectangle le recouvre à 50 % (IoU), seuils choisis sur la validation seulement.

| Classe | Seuil | Validation : trouvés, fausses alertes (56 images) | **Test : trouvés, fausses alertes (152 images)** |
|---|---|---|---|
| Dameuse | 0,75 | 10 sur 14, 0 | **11 sur 23, 1** |
| Motoneige | 0,94 | 2 sur 4, 0 | **3 sur 8, 0** |

- **Quand le modèle annonce un engin, il a presque toujours raison. Mais il en rate la moitié.** C'est une information pour la station, pas un système de sécurité.
- **Le compte brut du test donnait 9 fausses alertes de dameuse.** Regardées une par une : 8 sont de vraies dameuses que l'annotation avait oubliées, 1 est une motoneige prise pour une dameuse. Les 8 ne comptent pas comme trouvées (on ne sait pas combien d'autres manquent), elles sont listées dans `data/reference/engines/ignored.json`.
- **Dameuses ratées (12)** : 4 éblouies par leurs phares ou de nuit, 2 cachées par un toit, 1 à moitié effacée par la neige, 5 bien visibles mais sous le seuil (dont 3 vues proches de la même dameuse rouge d'Arpette).
- **Motoneiges ratées (5)** : 4 repérées mais sous le seuil ou prises pour une dameuse. Le seuil de 0,94 vient de 4 exemples de validation : il est fragile, et on ne le change pas après avoir vu le test.
- **Les engins les plus proches sont les plus ratés** : au-delà de 500 px de large, 1 sur 8 trouvé, contre 13 sur 23 en dessous. Constat fait après le jugement, sur peu d'endroits : une piste pour la suite 🔎, pas une preuve.
- **Deuxième passe utile** : des tuiles de 1 600 px en plus de celles de 640, sans quoi un engin proche est toujours coupé (validation : 10 dameuses au lieu de 8).

## Jugement des personnes sur le test ✅
Les mêmes 109 images pour les deux modèles, seuils du nouveau choisis sur les 33 images de validation (`flowview/final_eval.py`).

| | Modèle d'origine (service) | **3 classes** |
|---|---|---|
| Personnes trouvées (rappel) | 82,7 % | **88,2 %** |
| Rectangles justes (précision) | 83,9 % | 81,7 % |
| F1 (intervalle à 95 %) | 0,833 (0,825 à 0,843) | **0,849** (0,841 à 0,859) |
| mAP50-95 | 0,698 | **0,729** |
| Seuils de comptage S1 à S5 tenus | 5 sur 5 | 5 sur 5 |
| Erreur moyenne par image de jour | 8,1 personnes | 11,0 personnes |
| Même erreur, vérité complétée | 8,7 | 7,9 |

- **La détection des personnes s'améliore, le comptage ne change pas de façon démontrable** (test de Wilcoxon image par image : p = 0,48).
- **La moitié du gain en rappel vient des seuils, l'autre moitié de l'entraînement** : le modèle d'origine, avec des seuils cherchés sur les mêmes 33 images, trouve 85,4 % des personnes. Le mAP50-95, qui ne dépend pas du seuil, passe de 0,692 à 0,729 par l'entraînement seul.
- L'erreur moyenne monte avec l'annotation officielle et baisse avec l'annotation complétée des personnes oubliées. Le nouveau modèle compte un peu trop (+6,8 par image) là où l'ancien comptait un peu trop peu (−2,5).

## Dans le service ✅
- **Réglages :** bloc `trained` de `configs/detector.json`, utilisé seulement si `models/yolo26s-flowview.pt` est sur la machine (hors Git). Sans ce fichier, le service tourne avec le modèle d'origine, comme avant. Dans Docker, le dossier `models/` de la machine est lu en lecture seule (`docker-compose.yml`) : même règle, et le fichier n'entre pas dans l'image.
- **Les engins sont cherchés dans toute l'image**, pas seulement dans les zones de comptage, et montrés sur la maquette 3D, dans « À regarder maintenant », sur les vignettes et la fiche de la caméra.
- **Le nouveau modèle a oublié les autres classes de COCO** (vérifié sur une photo de bus). Voitures, bus et animaux restent demandés au modèle d'origine, pour les seules caméras qui les comptent.
- **Livecams : toujours le modèle d'origine**, le nouveau n'a pas été mesuré sur la vidéo.
- **Temps d'une mesure :** sur la carte graphique, 2,2 à 10,4 s avant, 2,9 à 12,5 s maintenant ; sur le processeur, Arcabulle passe de 77 à 122 s et SnowPark de 30 à 35 s.
- **Caméras sans zones :** règle recalée sur la validation (0,50, et 0,65 pour les petits rectangles), précision 95 % au lieu de 96 %, rappel 78 % au lieu de 70 %.

## Comment on les a trouvés
- **Par leur nom** (YOLOE, YOLO-World) : ne marche pas ici, 3 à 8 % de confiance sur une dameuse pourtant proche. `scripts/find_classes.py`
- **Par l'exemple** (YOLOE) : bon pour les motoneiges proches, rate les dameuses lointaines. `scripts/find_like.py`
- **Par comparaison avec les images voisines** (caméra fixe : ce qui est nouveau ressort) : trouve les dameuses lointaines. `scripts/find_new.py`
- Chaque engin gardé a été vérifié à l'œil. Le catalogue est dans `data/discovery/machines.csv` (hors Git, comme les images).

## Refaire le jeu
Tous les résultats, avec figures : `notebooks/05_reglages_et_entrainement.ipynb`. Pour refaire : `python -m flowview.engine_set split`, puis `build` ; entraînement : `python -m flowview.finetune engines` ; mesure : `python -m flowview.engine_eval val`, puis `test`. Annotations : `data/reference/engines/` (sans image).
