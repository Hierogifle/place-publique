# 0042 — Zones v3 gardées, une marge d'une personne et un statut mesuré par zone

- **Date :** 2026-12-15
- **Statut :** Acceptée (décisions de Romuald) ; mesures et règles proposées par l'agent
- **Décideurs :** Romuald
- **Suite de :** [0034](0034-zones-v3-une-zone-une-decision.md) (zones v3), [0039](0039-zones-en-plusieurs-morceaux-grisees-par-erreur.md) (parties annotées), [0041](0041-tuiles-agrandies-et-seuils-par-camera.md) (seuils)

## Contexte
Les cartes de qualité montrent que le modèle ne compte pas aussi bien partout. Exemples : à Arcabulle, la ligne du télésiège est faible ; à Grizzly, la pente au-dessus de la gare l'est aussi. L'agent a proposé de redessiner les zones selon ce que le modèle sait compter, d'abord en rectangles, puis en formes suivant les skieurs (« v4 »).

## Décisions (Romuald)
- **Pas de v4.** « Les zones v3 (à la main) étaient beaucoup mieux, repars dessus. » Les formes v3 restent telles que Romuald les a dessinées.
- **Une marge.** « Il faut mettre des marges de manœuvre aussi, parce que les humains dépassent un petit peu de la piste. »
- **« Oui, applique » :** la marge et les statuts mesurés passent dans le service.
- **« Oui, passe à 0,25 » :** sans G3, le seuil de jour de Grizzly passe de 0,35 à 0,25, le choix de la règle de la fiche 0041.

## Proposé par l'agent (appliqué avec l'accord ci-dessus)
- **Taille de la marge :** la hauteur d'une personne, prise au 75e centile des personnes vérifiées de chaque caméra :

  | Caméra | Marge (px du panorama) |
  |---|---|
  | Arcabulle | 77 |
  | Grizzly | 140 |
  | Mont-Blanc | 180 |

  Des pieds hors de toute zone, mais à moins d'une marge, comptent dans la zone la plus proche (`margin_px` dans `configs/zones_lesarcs.json`).
- **Statut de chaque zone, mesuré :** sur toutes les images de jour de la séance B, avec les réglages du service, et sur les seules parties annotées. On mesure l'erreur médiane par image (images à au moins 5 personnes) et le biais.
  - **comptée :** erreur ≤ 20 % et biais ≤ 15 % ;
  - **tendance :** erreur ≤ 35 % ;
  - **retirée :** au-delà, le modèle ne sait pas compter là.
  - Avec moins de 10 images à au moins 5 personnes, on juge sur le biais et la part de skieurs retrouvés.
- **Conséquences dans le service :** une zone retirée n'entre ni dans le total ni dans les tuiles traitées. Le tableau de bord affiche chaque zone avec son statut : un badge « tendance » qui donne le biais au survol, ou « non comptée ».
- **Évaluation :** G3 est retirée de la vérité comme des prédictions. La marge n'est pas évaluée, car rien n'a été annoté au-delà des contours.

## Résultat
| Zone | Statut | Erreur médiane | Biais | Skieurs vérifiés |
|---|---|---|---|---|
| A1 Plateau du sommet | comptée | 14 % | +13 % | 8 120 |
| A3 Pistes proches | comptée | 12 % | −7 % | 1 275 |
| A2 Télésiège Arcabulle | **tendance** | 26 % | −23 % | 883 |
| A4 Pistes moyennes | comptée | 14 % | +1 % | 1 774 |
| G1 Télésiège Grizzly | comptée | 8 % | −5 % | 472 |
| G2 Front de neige | comptée | 8 % | +5 % | 286 |
| G3 Pente au-dessus de la gare | **retirée** | 25 % (une seule image ≥ 5) | +298 % | 43 (33 % retrouvés) |
| M1 Replat devant la gare | comptée | 8 % | −4 % | 1 248 |
| M2 Pistes | comptée | 17 % | +3 % | 1 418 |

Grizzly est mesuré au seuil 0,25. À 0,35, G1 et G2 étaient aussi comptées (erreur 10 % et 11 %, biais −9 % et −5 %), et G3 était retirée (biais +84 %, 21 % retrouvés).

**Moitié test de la fiche 0041, sans G3 :**

| Seuil de Grizzly | S1 ≤ 20 % | S2 ≤ 1,5 | S3 ±10 % | S4 ≤ 25 % | S5 ≤ 0,5 |
|---|---|---|---|---|---|
| 0,35 | 9,3 % | 0,67 | −0,3 % | 11,8 % | 0,22 |
| **0,25 (en service)** | **8,1 %** | **1,13** | **+0,8 %** | **9,4 %** | **0,22** |

À Grizzly seul, S1 passe de 10,9 % à 4,7 %, mais S2 passe de 0,7 à 1,4, près de la limite.

## Vérifié par l'agent
- **Petit morceau de G1 sous le télésiège, jamais annoté :** 309 détections revues, 97 % sont de vraies personnes. Sur 4 images, il manque environ 18 % des gens, surtout ceux assis sur les sièges au loin.
- **Ce que la marge ajoute :** mesuré sur 11 images de jour par caméra, avec le chemin du service.

  | Caméra | Ajout | Vraies personnes |
  |---|---|---|
  | Arcabulle | +7,5 % | environ 90 % |
  | Grizzly | +23 % (au seuil 0,25) | environ 89 % |
  | Mont-Blanc | +6,6 % | environ 70 % |

  À Grizzly, ce sont surtout des skieurs juste hors du trait et des gens assis sur les sièges. Les détections ajoutées par le seuil à 0,25 sont justes à environ 82 % ; les erreurs sont des sièges garés, des poteaux et un sac. À Mont-Blanc, les fausses détections sont des conifères près de la gare, à faible confiance.
- **Tableau de bord :** vérifié dans le navigateur sur une copie des données. On y voit A2 en tendance et G3 non comptée, avec un tiret au lieu d'un chiffre.

## Reste ouvert
- **S2 à Grizzly :** à 0,25, l'erreur sur les images presque vides est de 1,4 sur la moitié test, pour une limite de 1,5. À surveiller ; le vrai remède reste le réentraînement du palier 3.
- **Nom de A4 :** « en tendance seulement » vient de la fiche 0034. La mesure la donne comptée. Le nom n'a pas été changé.
- **Mesure optimiste :** les statuts viennent de toutes les images de jour de la séance B, sans moitié test à part.

## Options écartées
- **Zones v4** (rectangles, puis formes suivant les skieurs) : refusées par Romuald.
- **Marge carrée :** elle fait des coins, alors qu'une personne déborde de la même distance dans toutes les directions.

## Sources
- `configs/zones_lesarcs.json` (v3.1), `flowview/zones.py`, `app/inference.py`, `flowview/evaluate.py`, `notebooks/01_baseline.ipynb`.
- Cartes `data/reference/quality/zones_v3m_*.png` (hors Git : vues réelles).
