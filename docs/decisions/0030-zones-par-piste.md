# 0030 — Zones de comptage par piste (zones v2)

- **Date :** 2026-12-03
- **Statut :** Acceptée
- **Décideurs :** Romuald
- **Modifie :** [0028](0028-zones-de-comptage-et-points.md) (zones larges par caméra)

## Contexte
Le premier contrôle de la pré-annotation (ARC-08) a montré deux choses :
- une zone v1 mélangeait plusieurs pistes et lieux ;
- des skieurs lointains sur une traversée n'avaient pas été comptés à la main.

Romuald a donc décidé que toute personne dans la zone compte, même lointaine, et qu'il fallait redessiner les zones **par piste**. Il a choisi des zones fines et complexes, **pour mesurer jusqu'où le comptage peut être précis**.

## Décision (Romuald)
- **33 zones redessinées dans CVAT** (tâche « Zones ») :
  - Arcabulle : 16 zones ;
  - Grizzly : 16 zones ;
  - Mont-Blanc : 1 zone, celle de la v1 légèrement retouchée.
- Ces zones couvrent des pistes, des combes, le hors-piste, une piste de luge, les gares, les terrasses et quelques bâtiments lointains.
- Les zones sont nommées et numérotées (`ARC-Z01` à `ARC-Z16` et `GRZ-Z01` à `GRZ-Z12` de gauche à droite, puis `GRZ-Z13` à `GRZ-Z16` ajoutées ensuite, `MTB-Z1`), dans `configs/zones_lesarcs.json` (version 2) et dans l'attribut `nom` des zones dans CVAT.
- Les noms décrivent ce qu'on voit : ce ne sont pas les noms officiels des pistes. Romuald peut les remplacer.

## Proposé par l'agent (à valider par Romuald)
- **Ordre de priorité :** les zones sont listées de la plus petite à la plus grande, et un point qui tombe dans deux zones va à la première. C'est donc la zone la plus précise qui gagne. Par exemple, la piste de luge (ARC-Z05) est tracée à 57 % sur la piste ARC-Z06 : un lugeur compte en luge. Sur Grizzly, la piste GRZ-Z15 recouvre 55 % du téléski lointain GRZ-Z05 ; même règle. Les autres chevauchements sont des bords qui se touchent (moins de 7 % de la plus petite zone).
- **Une image par photo plutôt qu'une découpe par zone :** l'image entière, grisée hors de toutes les zones (`flowview.zones`, mode par défaut), est pré-annotée puis corrigée. La zone de chaque point est calculée ensuite par le code. Avec 33 zones, des découpes donneraient des centaines de petites images à corriger.
- **Zone n° 109 laissée de côté :** c'est un polygone d'Arcabulle (la piste en lacets) qui s'est retrouvé sur l'image de Mont-Blanc, hors du cadre. Il n'est pas dans la configuration, et il est à supprimer dans CVAT.

## Conséquences
- Les comptes v1 restent valables sur leur surface : les 262 points d'ARC-08 et les 69 cadres d'ARC-03 sont rattachés aux zones v2.
- Une partie des zones est minuscule à l'échelle de l'image (moins de 0,01 Mpx). Le score par zone n'y sera pas mesurable si elles contiennent trop peu de personnes (règle des 10 images, [evaluation.md](../evaluation.md)). On le saura après la correction.
- Les zones v1 sont gardées dans l'historique Git et dans `data/reference/sessions/zones_lesarcs_v1.json`.
