# 0034 — Zones v3 : une zone = une décision de l'exploitant

- **Date :** 2026-12-03
- **Statut :** Acceptée ; zones enregistrées dans CVAT et dans `configs/zones_lesarcs.json` v3 (14/12/2026)
- **Décideurs :** Romuald
- **Modifie :** [0030](0030-zones-par-piste.md) (zones v2 par piste). **Suite de :** [0033](0033-correction-de-la-seance-a-par-l-agent.md) (zones trop lointaines = limite)

## Contexte
Les 33 zones v2 ont été dessinées fines, pour mesurer jusqu'où le comptage peut être précis. La correction de la séance A a donné la réponse ([0033](0033-correction-de-la-seance-a-par-l-agent.md)) :
- 9 zones ont des personnes de moins de 10 px de haut, donc non analysables ;
- 5 zones sont vides sur les 24 images ;
- certaines zones ne correspondent à aucune question qu'une station se pose.

Romuald a demandé un découpage qui ne coupe pas les gens en deux et où chaque zone a un intérêt propre pour la station. L'agent l'a proposé ([palier 1](../palier-1.md), 03/12) et l'a tracé sur une image par caméra.

## Décision (Romuald)
- **Les zones v3 proposées par l'agent sont adoptées**, telles que tracées sur les 3 images :

| Caméra | Zone | Reprend (v2) | Décision servie |
|---|---|---|---|
| Arcabulle | A1 Plateau du sommet : sortie du Transarc, chalets | Z02 | accueil et personnel au sommet |
| Arcabulle | A2 Télésiège Arcabulle : arrivée et ligne | Z07 | charge du télésiège |
| Arcabulle | A3 Pistes proches (luge, devant la terrasse, sous la ligne) | Z05, Z06, Z13 | prévenir les pisteurs |
| Arcabulle | A4 Pistes moyennes, en tendance seulement | Z04, Z15 | tendance, sans chiffre précis |
| Grizzly | G1 Télésiège Grizzly : abords de la gare et sièges | Z02 à droite de la gare + Z07 | ouvrir ou renforcer la remontée |
| Grizzly | G2 Front de neige, espace luge, piste devant la gare | Z02 à gauche de la gare + partie proche de Z15 | accueil, école de ski |
| Grizzly | G3 Pente au-dessus de la gare | Z12 | skieurs qui arrivent vers la gare |
| Mont-Blanc | M1 Replat devant la gare : sortie du télésiège, groupes | Z1 entre la barrière et la gare, sous la rupture de pente | sécurité et fluidité à la sortie |
| Mont-Blanc | M2 Pistes : descente le long des filets et pente au-dessus | reste de Z1 | prévenir les pisteurs |

- **La gare de Mont-Blanc est une arrivée** (confirmé par Romuald) : pas de file d'attente visible sur cette caméra.
- **Romuald dessine les zones v3 dans CVAT.**

## Proposé par l'agent (à valider)
- **Principes du découpage :**
  - une zone répond à une question de l'exploitant ;
  - la personne médiane y mesure au moins 15 px ;
  - les bords suivent des limites physiques (barrière, gare, rupture de pente) ;
  - des personnes sur au moins la moitié des images ;
  - 3 ou 4 zones par caméra.
- **Les zones v3 restent à l'intérieur des zones v2.** La séance A n'a été corrigée que dans les zones v2 (le reste de l'image était grisé). Une zone v3 qui en sortirait contiendrait des personnes jamais pointées : son comptage serait faux. À l'intérieur, la correction reste valable sans rien refaire, car le code recalcule la zone de chaque point.
- **Une zone peut avoir plusieurs morceaux** (A4, G1, G2) : plusieurs polygones portent alors le même nom.

## Résultat (14/12/2026)
- **Zones dans CVAT :** l'agent a pré-tracé les 12 polygones (tâche « Zones », étiquette `zone_v3`), calculés à partir des zones v2. Romuald les a enregistrés sans modification.
- **Configuration :** `configs/zones_lesarcs.json` passe en **version 3**. Chaque zone porte sa décision (`decision`) et le numéro de sa forme CVAT. La v2 est copiée dans `data/reference/sessions/zones_lesarcs_v2.json` (hors Git) et reste dans l'historique Git.
- **Séance A recomptée par zone v3** (2 516 points ; zone décidée aux pieds, déduits du cadre du modèle le plus proche ; 60 points changent de zone entre corps et pieds) :

| Zone | Points | Images | Hauteur médiane | Incertains |
|---|---:|---:|---:|---:|
| ARC-A1 | 943 | 8 / 8 | 67 px | 5 % |
| ARC-A2 | 106 | 5 / 8 | 43 px | 5 % |
| ARC-A3 | 129 | 5 / 8 | 24 px | 9 % |
| ARC-A4 | 253 | 6 / 8 | 15 px | 11 % |
| GRZ-G1 | 180 | 6 / 8 | 88 px | 5 % |
| GRZ-G2 | 78 | 6 / 8 | 105 px | 4 % |
| GRZ-G3 | 33 | 5 / 8 | 29 px | 33 % |
| MTB-M1 | 210 | 7 / 8 | 181 px | 1 % |
| MTB-M2 | 210 | 7 / 8 | 46 px | 8 % |
| hors v3 | 374 | | 11 px sur Grizzly | 35 % sur Grizzly |

- **Lecture :** toutes les zones v3 passent le seuil de lisibilité (≥ 15 px ; A4 juste à la limite, d'où « tendance seulement »). Les 374 points hors v3 (15 %) sont ceux des zones abandonnées, surtout les pentes lointaines de Grizzly (hauteur médiane 11 px). **GRZ-G3 a 33 % de points incertains**, au-dessus du critère proposé (25 %) : à surveiller, peu de personnes sur cette pente.
- **Zone 109 :** toujours présente dans CVAT (étiquette `zone`), à supprimer par Romuald. Elle n'est dans aucune configuration.

## Conséquences
- **Abandonnées et citées comme limite :** Arcabulle Z01, Z03, Z08 à Z12, Z14, Z16 ; Grizzly Z01, Z03 à Z06, Z08 à Z11, Z13, Z14, Z16 et la partie lointaine de Z15. Elles restent dans la v2, gardée pour l'historique.
- **Seule Grizzly (G1) voit une file devant un départ de télésiège.** La question « faut-il ouvrir ou renforcer la remontée ? » ne peut être mesurée que là.
- **A1 regroupe 62 % des personnes d'Arcabulle.** Si le score y est bon et le reste faible, la moyenne de la caméra le cachera : il faut lire les scores par zone.
- La pré-annotation des 270 images ne garde que les zones v3 : moins de surface à corriger qu'avec les 33 zones v2.
