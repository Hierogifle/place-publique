# 0033 — Les 22 images restantes de la séance A sont corrigées par l'agent ; les zones trop lointaines deviennent une limite

- **Date :** 2026-12-03
- **Statut :** Acceptée (la méthode et les règles marquées « proposé par l'agent » restent à valider)
- **Décideurs :** Romuald
- **Complète :** [0029](0029-seance-a-pre-annotee.md) (séance A pré-annotée puis corrigée), [0030](0030-zones-par-piste.md) (zones par piste)

## Contexte
Romuald a corrigé lui-même ARC-08 et ARC-33 dans CVAT (tâche 4). Corriger les 22 autres images à la main, point par point, sur des panoramas de 12 000 à 18 500 px, prend trop de temps.

Pendant la correction, une deuxième question est apparue : sur Grizzly surtout, une partie des zones est si loin de la caméra qu'une personne n'y mesure que 5 à 10 px de haut. À cette taille, on ne distingue plus avec certitude un skieur d'un piquet, d'un arbuste ou d'une ombre.

## Décision (Romuald)
- **L'agent corrige les 22 images restantes** : il supprime les fausses détections, ajoute les personnes oubliées et marque les doutes (attribut `incertain`). ARC-08 et ARC-33 ne sont pas touchées.
- **Les zones où les personnes sont trop petites pour être comptées sont une limite du projet**, à dire comme telle. L'agent signale ces zones.
- **Les zones seront redécoupées** pour ne pas couper les gens en deux et pour que chaque zone ait un intérêt propre pour la station. L'agent propose un découpage, Romuald décide.

## Proposé par l'agent (méthode appliquée, à valider)
- **Méthode :**
  1. Revue à l'œil des points peu sûrs du modèle : gardés, supprimés ou passés en `incertain`.
  2. Deuxième passe du modèle à seuil bas (confiance 0,10) pour trouver des oubliés ; chaque candidat est vérifié sur une vignette zoomée.
  3. Balayage visuel de chaque image par tuiles (zoom 1,4× à 6× selon la taille des personnes) pour ajouter ce que le modèle n'a pas vu.
  4. Dédoublonnage automatique (8 px, ou 70 % de la hauteur du cadre) avant l'envoi dans CVAT.
- **Règle de taille :** une personne de moins de 10 px de haut est créée `incertain`, même si elle semble sûre.
- **Silhouettes écartées :** 266 silhouettes de 3 à 6 px (GRZ-04, GRZ-07, GRZ-26), probablement des personnes, ne sont pas ajoutées. Elles sont gardées hors de CVAT (`sweep_tiny.json`, dans le dossier de travail de l'agent) et comptées dans le tableau des zones ci-dessous.
- **Non comptés :**
  - les sièges de télésiège dont on ne voit pas l'occupation ;
  - les points de 2 à 4 px sur les pentes lointaines d'Arcabulle (impossibles à trancher).
- **Objets fixes :** 4 « silhouettes » de Mont-Blanc reviennent au même pixel sur plusieurs jours. Ce sont des objets fixes ; elles sont rejetées partout.
- **Contrôle conseillé :** Romuald vérifie un échantillon (par exemple 2 images au hasard) avant de figer la vérité terrain.

## Résultat (vérifié dans CVAT, 03/12/2026)
- **Bilan sur 22 images :**
  - 1 446 points avant, 1 886 après ;
  - 29 suppressions (dont 4 « véhicules » qui étaient des cabines, un siège et une poulie) ;
  - 28 points passés en `incertain` ;
  - 469 ajouts : 237 sûrs et 232 incertains ;
  - 74 doublons écartés avant l'envoi.
- **Point « animal » d'ARC-53 :** c'était un enfant accroupi, déjà pointé comme personne. Le point « animal » est supprimé.
- **Tâche 4 :** 2 516 points, tous `personne`, dont 260 `incertain`. Frames 1 et 2 identiques avant et après (vérifié forme par forme).

| Image | Avant | Supprimés | → incertain | + sûrs | + incertains | Après |
|---|---:|---:|---:|---:|---:|---:|
| ARC-03 | 110 | 0 | 2 | 18 | 18 | 146 |
| ARC-39 | 2 | 1 | 1 | 0 | 0 | 1 |
| ARC-53 | 384 | 5 | 7 | 112 | 62 | 553 |
| ARC-63 | 4 | 3 | 2 | 0 | 3 | 4 |
| ARC-68 | 34 | 2 | 6 | 7 | 8 | 47 |
| ARC-75 | 123 | 1 | 0 | 20 | 13 | 155 |
| GRZ-04 | 36 | 0 | 1 | 4 | 6 | 46 |
| GRZ-07 | 7 | 6 | 1 | 0 | 2 | 3 |
| GRZ-26 | 78 | 0 | 1 | 22 | 23 | 123 |
| GRZ-40 | 128 | 3 | 0 | 12 | 40 | 177 |
| GRZ-41 | 0 | 0 | 0 | 0 | 0 | 0 |
| GRZ-47 | 80 | 0 | 2 | 5 | 21 | 106 |
| GRZ-71 | 34 | 1 | 1 | 4 | 14 | 51 |
| GRZ-74 | 46 | 2 | 0 | 2 | 5 | 51 |
| MTB-03 | 39 | 0 | 0 | 5 | 1 | 45 |
| MTB-06 | 58 | 1 | 1 | 9 | 5 | 71 |
| MTB-11 | 54 | 0 | 0 | 1 | 4 | 59 |
| MTB-35 | 38 | 1 | 0 | 1 | 1 | 39 |
| MTB-36 | 88 | 1 | 2 | 4 | 1 | 92 |
| MTB-37 | 0 | 0 | 0 | 0 | 0 | 0 |
| MTB-38 | 53 | 0 | 0 | 3 | 1 | 57 |
| MTB-46 | 50 | 2 | 1 | 8 | 4 | 60 |

GRZ-41 et MTB-37 (tempête, pistes désertes) sont vérifiées vides : 0 personne, ce qui n'est pas une image inexploitable.

## Zones trop lointaines (mesuré sur les 24 images)
Hauteur médiane d'une personne, estimée à partir des cadres du modèle les plus proches. « Écartées » = silhouettes de 3 à 6 px non ajoutées.

| Zone | Points | Hauteur médiane | < 10 px | Incertains | Écartées | Verdict de l'agent |
|---|---:|---:|---:|---:|---:|---|
| GRZ-Z13 Plateau lointain au pied du téléski | 57 | 8,6 px | 70 % | 35 % | 104 | Non analysable |
| GRZ-Z16 Piste le long de la ligne du télésiège | 52 | 8,5 px | 73 % | 37 % | 69 | Non analysable |
| GRZ-Z05 Téléski lointain | 23 | 8,4 px | 96 % | 30 % | 22 | Non analysable |
| GRZ-Z14 Piste lointaine en lisière de forêt | 7 | 7,4 px | 71 % | 71 % | 22 | Non analysable |
| GRZ-Z08 Piste derrière la gare | 17 | 7,4 px | 100 % | 88 % | 11 | Non analysable |
| GRZ-Z10 Lisière boisée du versant droit | 2 | 6,9 px | 100 % | 100 % | 0 | Non analysable |
| GRZ-Z09 Traversée du versant droit | 35 | 10,4 px | 49 % | 60 % | 2 | Non analysable |
| GRZ-Z04 Bâtiment lointain | 0 | – | – | – | 14 | Non analysable |
| GRZ-Z15 Piste devant le départ du télésiège | 74 | 9,7 px | 51 % | 5 % | 1 | Partie lointaine seulement |
| GRZ-Z03 Piste derrière la barrière | 16 | 23,8 px | 31 % | 38 % | 12 | Limite |
| ARC-Z03 Chemin lointain sur la crête | 71 | 14,1 px | 41 % | 31 % | 0 | Limite |
| ARC-Z12 Piste en lacets avec embranchement | 5 | 8,9 px | 80 % | 0 % | 0 | Non analysable |

Zones sans aucune personne sur les 24 images : ARC-Z08, ARC-Z09, ARC-Z10, GRZ-Z06, GRZ-Z11 ; ARC-Z14, ARC-Z16 et GRZ-Z01 n'en ont qu'une à trois. Leur score ne sera pas mesurable.

Seuil proposé : **une zone est analysable si la personne médiane y mesure au moins 15 px** et si moins d'un quart des points y sont incertains. En dessous de 10 px, le comptage n'est plus une mesure, c'est une estimation.

## Conséquences
- **Risque de circularité :** la vérité terrain de 22 images est corrigée par une IA (l'agent), à partir des propositions d'un modèle. Elle peut hériter de ses angles morts. Il faut le dire dans le rapport, et le contrôle d'un échantillon par Romuald le réduit.
- **Mesure biaisée vers le bas dans les zones lointaines :** les silhouettes écartées y manquent. Les scores par zone n'y ont pas de sens ; seules les zones analysables entrent dans S1 à S5.
- **Redécoupage des zones à venir :** proposition de l'agent dans le [journal du palier 1](../palier-1.md), décision de Romuald à prendre.
- **Fichiers hors Git :** journal de correction par image `data/reference/sessions/A_pistes_correction_agent_log.json`, export CVAT après correction `data/reference/sessions/A_pistes_job4_apres_correction.json`.
